"""Tests for group predecessor and successor link rules."""

import sqlite3

import pytest

from docflow.operations import OperationError, link_create, node_create


def _stage(
    conn: sqlite3.Connection,
    name: str,
    *,
    parent_id: str | None = None,
) -> str:
    number = (
        str(conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0] + 1)
        if parent_id is None
        else None
    )
    result = node_create(
        conn,
        name=name,
        node_type="stage",
        parent_id=parent_id,
        number=number,
        start_date="2026-01-01",
        end_date="2026-01-05",
        confirm_group=parent_id is not None
        and conn.execute("SELECT 1 FROM nodes WHERE parent_id = ?", (parent_id,)).fetchone()
        is None,
    )
    assert result.entity_id is not None
    return result.entity_id


def test_lg1_link_create_rejects_group_as_successor(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    group = _stage(db_conn, "Group")
    _stage(db_conn, "Child", parent_id=group)

    with pytest.raises(OperationError) as error:
        link_create(db_conn, predecessor, group)

    assert error.value.code == "SUCC_MUST_BE_STAGE"


def test_lg2_link_create_allows_group_as_predecessor(db_conn: sqlite3.Connection) -> None:
    group = _stage(db_conn, "Group")
    _stage(db_conn, "Child", parent_id=group)
    successor = _stage(db_conn, "Successor")

    result = link_create(db_conn, group, successor, lag_days=2)

    assert result.entity_id is not None
    assert db_conn.execute(
        "SELECT pred_id, succ_id, lag_days FROM dependencies WHERE id = ?",
        (result.entity_id,),
    ).fetchone() == (group, successor, 2)
