"""Проверки операций над зависимостями."""

import sqlite3

import pytest

from docflow.operations import OperationError, link_create, link_delete, node_create


def _stage(conn: sqlite3.Connection, name: str, parent_id: str | None = None) -> str:
    if parent_id is None:
        created = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action IN ('node.create', 'node.group_form')"
        ).fetchone()
        number = str(int(created[0]) + 1)
    else:
        number = None
    result = node_create(
        conn,
        name=name,
        node_type="stage",
        parent_id=parent_id,
        number=number,
        start_date="2026-03-01",
        end_date="2026-03-05",
        confirm_group=parent_id is not None
        and conn.execute("SELECT 1 FROM nodes WHERE parent_id = ?", (parent_id,)).fetchone()
        is None,
    )
    assert result.entity_id is not None
    return result.entity_id


def test_l1_link_create_writes_dependency_and_audit(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    successor = _stage(db_conn, "Successor")

    result = link_create(db_conn, predecessor, successor)

    assert result.entity_id is not None
    assert db_conn.execute(
        "SELECT pred_id, succ_id, lag_days FROM dependencies WHERE id = ?",
        (result.entity_id,),
    ).fetchone() == (predecessor, successor, 0)
    assert db_conn.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone() == (
        "link.create",
    )


def test_l2_link_create_rejects_self_link(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")

    with pytest.raises(OperationError) as error:
        link_create(db_conn, node_id, node_id)

    assert error.value.code == "SELF_LINK"


def test_l3_link_create_rejects_cycle(db_conn: sqlite3.Connection) -> None:
    first = _stage(db_conn, "First")
    second = _stage(db_conn, "Second")
    link_create(db_conn, first, second)

    with pytest.raises(OperationError) as error:
        link_create(db_conn, second, first)

    assert error.value.code == "CYCLE_DETECTED"
    assert db_conn.execute("SELECT COUNT(*) FROM dependencies").fetchone() == (1,)


def test_l4_link_create_allows_negative_lag(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    successor = _stage(db_conn, "Successor")

    link_create(db_conn, predecessor, successor, lag_days=-3)

    assert db_conn.execute("SELECT lag_days FROM dependencies").fetchone() == (-3,)


def test_l5_link_delete_removes_row_and_audits_snapshot(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    successor = _stage(db_conn, "Successor")
    link = link_create(db_conn, predecessor, successor)
    assert link.entity_id is not None

    link_delete(db_conn, link.entity_id)

    assert (
        db_conn.execute("SELECT 1 FROM dependencies WHERE id = ?", (link.entity_id,)).fetchone()
        is None
    )
    assert db_conn.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone() == (
        "link.delete",
    )


def test_link_create_expands_group_predecessor_when_checking_cycles(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _stage(db_conn, "Group parent")
    child = _stage(db_conn, "Child", parent)

    with pytest.raises(OperationError) as error:
        link_create(db_conn, parent, child)

    assert error.value.code == "CYCLE_DETECTED"


def test_link_create_rejects_group_as_successor(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    parent = _stage(db_conn, "Parent")
    _stage(db_conn, "Child", parent)

    with pytest.raises(OperationError) as error:
        link_create(db_conn, predecessor, parent)

    assert error.value.code == "SUCC_MUST_BE_STAGE"


def test_link_create_rejects_duplicate_dependency(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    successor = _stage(db_conn, "Successor")
    link_create(db_conn, predecessor, successor)

    with pytest.raises(OperationError) as error:
        link_create(db_conn, predecessor, successor, lag_days=4)

    assert error.value.code == "LINK_EXISTS"
