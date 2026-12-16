"""Проверки append-only undo."""

import json
import sqlite3
from typing import Any

import pytest

from docflow.operations import (
    OperationError,
    link_create,
    link_delete,
    node_create,
    node_delete,
    node_done,
    node_renumber,
    node_update,
    progress_add,
    undo,
)


def _stage(
    conn: sqlite3.Connection,
    name: str,
    *,
    parent_id: str | None = None,
    confirm_group: bool = False,
) -> str:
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
        confirm_group=confirm_group,
    )
    assert result.entity_id is not None
    return result.entity_id


def _rows(
    conn: sqlite3.Connection,
    table: str,
    where: str = "",
    parameters: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    cursor = conn.execute(f"SELECT * FROM {table}{where}", parameters)
    columns = tuple(column[0] for column in cursor.description or ())
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def test_u1_undo_last_node_create_removes_node_and_appends_record(
    db_conn: sqlite3.Connection,
) -> None:
    created = _stage(db_conn, "Created")
    audit_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    result = undo(db_conn)

    assert result.entity_id == created
    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (created,)).fetchone() is None
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audit_before + 1
    assert db_conn.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone() == (
        "op.undone",
    )


def test_u2_undo_without_history_raises_nothing_to_undo(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        undo(db_conn)

    assert error.value.code == "NOTHING_TO_UNDO"


def test_u3_undo_node_done_restores_active_state(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    node_done(db_conn, node_id, "2026-03-05", "act 1")

    undo(db_conn)

    assert db_conn.execute(
        "SELECT done_date, confirmation, manual_override FROM nodes WHERE id = ?",
        (node_id,),
    ).fetchone() == (None, None, 0)
    assert (
        json.loads(
            db_conn.execute("SELECT payload FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[0]
        )["action"]
        == "node.done"
    )


def test_u4_undo_never_deletes_audit_rows(db_conn: sqlite3.Connection) -> None:
    _stage(db_conn, "Stage")
    original_rows = db_conn.execute("SELECT id, action FROM audit_log ORDER BY id").fetchall()

    undo(db_conn)

    assert db_conn.execute("SELECT id, action FROM audit_log ORDER BY id").fetchall()[
        : len(original_rows)
    ] == (original_rows)
    with pytest.raises(sqlite3.IntegrityError):
        db_conn.execute("DELETE FROM audit_log WHERE id = ?", (original_rows[0][0],))


def test_u5_consecutive_undo_calls_undo_distinct_logical_actions(
    db_conn: sqlite3.Connection,
) -> None:
    first = _stage(db_conn, "First")
    second = _stage(db_conn, "Second")

    undo(db_conn)
    undo(db_conn)

    assert db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == (0,)
    undone_ids = [
        json.loads(row[0])["undone_audit_id"]
        for row in db_conn.execute(
            "SELECT payload FROM audit_log WHERE action = 'op.undone' ORDER BY id"
        )
    ]
    assert len(set(undone_ids)) == 2
    assert first != second


def test_u6_undo_group_form_restores_parent_and_links(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    parent = _stage(db_conn, "Parent")
    successor = _stage(db_conn, "Successor")
    incoming = link_create(db_conn, predecessor, parent)
    outgoing = link_create(db_conn, parent, successor)
    assert incoming.entity_id is not None
    assert outgoing.entity_id is not None

    child = _stage(db_conn, "Child", parent_id=parent, confirm_group=True)
    assert db_conn.execute("SELECT start_date FROM nodes WHERE id = ?", (parent,)).fetchone() == (
        None,
    )

    undo(db_conn)

    assert db_conn.execute(
        "SELECT start_date, baseline_start FROM nodes WHERE id = ?", (parent,)
    ).fetchone() == (
        "2026-03-01",
        "2026-03-01",
    )
    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (child,)).fetchone() is None
    assert db_conn.execute(
        "SELECT succ_id FROM dependencies WHERE id = ?", (incoming.entity_id,)
    ).fetchone() == (parent,)
    assert db_conn.execute(
        "SELECT pred_id FROM dependencies WHERE id = ?", (outgoing.entity_id,)
    ).fetchone() == (parent,)


def test_u7_undo_renumber_restores_number(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    original = db_conn.execute("SELECT number FROM nodes WHERE id = ?", (node_id,)).fetchone()[0]
    node_renumber(db_conn, node_id, "7")

    undo(db_conn)

    assert db_conn.execute("SELECT number FROM nodes WHERE id = ?", (node_id,)).fetchone() == (
        original,
    )


def test_u8_undo_delete_restores_simple_node_and_links_audit(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    node_update(db_conn, node_id, executor="Engineer", internal_note="Private")
    original = _rows(db_conn, "nodes", " WHERE id = ?", (node_id,))
    node_delete(db_conn, node_id)
    delete_audit_id = db_conn.execute(
        "SELECT id FROM audit_log WHERE action = 'node.delete' ORDER BY id DESC LIMIT 1"
    ).fetchone()[0]

    undo(db_conn)

    assert _rows(db_conn, "nodes", " WHERE id = ?", (node_id,)) == original
    action, payload_text = db_conn.execute(
        "SELECT action, payload FROM audit_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert action == "op.undone"
    assert json.loads(payload_text)["undone_audit_id"] == delete_audit_id


def test_u9_undo_delete_restores_subtree_and_all_related_rows(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    parent = _stage(db_conn, "Parent")
    successor = _stage(db_conn, "Successor")
    incoming = link_create(db_conn, predecessor, parent)
    first = _stage(db_conn, "First child", parent_id=parent, confirm_group=True)
    second = _stage(db_conn, "Second child", parent_id=parent)
    grandchild = _stage(db_conn, "Grandchild", parent_id=first, confirm_group=True)
    link_create(db_conn, second, grandchild)
    link_create(db_conn, grandchild, successor)
    progress_add(db_conn, second, "Started")
    progress_add(db_conn, grandchild, "Reviewed")
    db_conn.execute(
        "INSERT INTO custom_fields (id, node_id, field_name, field_type, value) "
        "VALUES ('custom-second', ?, 'reference', 'text', 'A-2')",
        (second,),
    )
    db_conn.execute(
        "INSERT INTO custom_fields (id, node_id, field_name, field_type, value) "
        "VALUES ('custom-grandchild', ?, 'verified', 'bool', 'true')",
        (grandchild,),
    )
    subtree_ids = {parent, first, second, grandchild}
    placeholders = ",".join("?" for _ in subtree_ids)
    original_nodes = _rows(
        db_conn,
        "nodes",
        f" WHERE id IN ({placeholders}) ORDER BY id",
        tuple(sorted(subtree_ids)),
    )
    original_dependencies = _rows(db_conn, "dependencies", " ORDER BY id")
    original_progress = _rows(
        db_conn,
        "progress_log",
        f" WHERE node_id IN ({placeholders}) ORDER BY id",
        tuple(sorted(subtree_ids)),
    )
    original_fields = _rows(
        db_conn,
        "custom_fields",
        f" WHERE node_id IN ({placeholders}) ORDER BY id",
        tuple(sorted(subtree_ids)),
    )

    node_delete(db_conn, parent)
    delete_audit_id = db_conn.execute(
        "SELECT id FROM audit_log WHERE action = 'node.delete' ORDER BY id DESC LIMIT 1"
    ).fetchone()[0]
    deleted_payload = json.loads(
        db_conn.execute(
            "SELECT payload FROM audit_log WHERE id = ?", (delete_audit_id,)
        ).fetchone()[0]
    )
    assert deleted_payload["subtree_ids"] == [
        row["id"] for row in deleted_payload["snapshot"]["nodes"]
    ]
    assert incoming.entity_id is not None
    assert db_conn.execute("SELECT COUNT(*) FROM dependencies").fetchone() == (0,)

    undo(db_conn)

    assert (
        _rows(
            db_conn,
            "nodes",
            f" WHERE id IN ({placeholders}) ORDER BY id",
            tuple(sorted(subtree_ids)),
        )
        == original_nodes
    )
    assert _rows(db_conn, "dependencies", " ORDER BY id") == original_dependencies
    assert (
        _rows(
            db_conn,
            "progress_log",
            f" WHERE node_id IN ({placeholders}) ORDER BY id",
            tuple(sorted(subtree_ids)),
        )
        == original_progress
    )
    assert (
        _rows(
            db_conn,
            "custom_fields",
            f" WHERE node_id IN ({placeholders}) ORDER BY id",
            tuple(sorted(subtree_ids)),
        )
        == original_fields
    )
    assert db_conn.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone() == (
        "op.undone",
    )


def test_u10_undo_delete_then_undo_again_has_nothing_to_undo(
    db_conn: sqlite3.Connection,
) -> None:
    db_conn.execute(
        "INSERT INTO nodes (id, node_type, number, name, created_at, updated_at) "
        "VALUES ('seed-node', 'stage', '42', 'Seed', '2026-03-01T00:00:00Z', "
        "'2026-03-01T00:00:00Z')"
    )
    node_delete(db_conn, "seed-node")

    undo(db_conn)

    with pytest.raises(OperationError) as error:
        undo(db_conn)

    assert error.value.code == "NOTHING_TO_UNDO"
    assert db_conn.execute("SELECT action FROM audit_log ORDER BY id DESC LIMIT 1").fetchone() == (
        "op.undone",
    )


def test_undo_delete_restore_is_atomic_on_identifier_collision(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _stage(db_conn, "Parent")
    child = _stage(db_conn, "Child", parent_id=parent, confirm_group=True)
    node_delete(db_conn, parent)
    audits_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()
    db_conn.execute(
        "INSERT INTO nodes (id, node_type, number, name, created_at, updated_at) "
        "VALUES (?, 'stage', '99', 'Replacement', '2026-03-01T00:00:00Z', "
        "'2026-03-01T00:00:00Z')",
        (child,),
    )

    with pytest.raises(sqlite3.IntegrityError):
        undo(db_conn)

    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (parent,)).fetchone() is None
    assert db_conn.execute("SELECT name FROM nodes WHERE id = ?", (child,)).fetchone() == (
        "Replacement",
    )
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == audits_before


def test_undo_link_delete_restores_original_link(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "Predecessor")
    successor = _stage(db_conn, "Successor")
    link = link_create(db_conn, predecessor, successor)
    assert link.entity_id is not None
    link_delete(db_conn, link.entity_id)

    undo(db_conn)

    assert db_conn.execute(
        "SELECT pred_id, succ_id FROM dependencies WHERE id = ?", (link.entity_id,)
    ).fetchone() == (predecessor, successor)


def test_undo_progress_add_removes_progress_row(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    progress = progress_add(db_conn, node_id, "Update")
    assert progress.entity_id is not None

    undo(db_conn)

    assert (
        db_conn.execute("SELECT 1 FROM progress_log WHERE id = ?", (progress.entity_id,)).fetchone()
        is None
    )


def test_undo_node_update_restores_old_fields(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Before")
    original_updated_at = db_conn.execute(
        "SELECT updated_at FROM nodes WHERE id = ?", (node_id,)
    ).fetchone()[0]
    node_update(db_conn, node_id, name="After", executor="Agent")

    undo(db_conn)

    assert db_conn.execute(
        "SELECT name, executor, updated_at FROM nodes WHERE id = ?", (node_id,)
    ).fetchone() == ("Before", None, original_updated_at)


def test_u12_undo_delete_also_undoes_group_unform(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _stage(db_conn, "Parent")
    child = _stage(db_conn, "Child", parent_id=parent, confirm_group=True)

    node_delete(db_conn, child)
    delete_audit_id, delete_payload_text = db_conn.execute(
        "SELECT id, payload FROM audit_log WHERE action = 'node.delete' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    delete_payload = json.loads(delete_payload_text)
    group_unform_audit_id = delete_payload["post_delete"]["group_unform_audit_id"]
    assert group_unform_audit_id is not None
    assert db_conn.execute("SELECT start_date FROM nodes WHERE id = ?", (parent,)).fetchone() == (
        "2026-03-01",
    )

    undo(db_conn)

    assert db_conn.execute("SELECT parent_id FROM nodes WHERE id = ?", (child,)).fetchone() == (
        parent,
    )
    assert db_conn.execute(
        "SELECT start_date, end_date, baseline_start, baseline_end FROM nodes WHERE id = ?",
        (parent,),
    ).fetchone() == (None, None, None, None)
    undone = {
        row[0]: json.loads(row[1])
        for row in db_conn.execute(
            "SELECT id, payload FROM audit_log WHERE action = 'op.undone' ORDER BY id"
        )
    }
    undo_payloads = [payload for payload in undone.values()]
    assert {(payload["undone_audit_id"], payload["action"]) for payload in undo_payloads} >= {
        (group_unform_audit_id, "node.group_unform"),
        (delete_audit_id, "node.delete"),
    }


def test_u13_undo_group_unform_is_not_supported(db_conn: sqlite3.Connection) -> None:
    db_conn.execute(
        "INSERT INTO audit_log (created_at, actor, action, entity_type, entity_id, payload) "
        "VALUES ('2026-03-01T00:00:00Z', 'user', 'node.group_unform', 'node', "
        "'parent', '{}')"
    )

    with pytest.raises(OperationError) as error:
        undo(db_conn)

    assert error.value.code == "UNDO_NOT_SUPPORTED"
