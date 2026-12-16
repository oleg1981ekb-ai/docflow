"""Проверки записей хода выполнения."""

import sqlite3

import pytest

from docflow.operations import OperationError, node_create, progress_add


def _stage(conn: sqlite3.Connection) -> str:
    result = node_create(
        conn,
        name="Stage",
        node_type="stage",
        number="1",
        start_date="2026-03-01",
        end_date="2026-03-05",
    )
    assert result.entity_id is not None
    return result.entity_id


def test_p1_progress_add_writes_log_and_audit(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn)

    result = progress_add(db_conn, node_id, "Materials delivered", actor="agent")

    assert result.entity_id is not None
    assert db_conn.execute(
        "SELECT node_id, actor, text FROM progress_log WHERE id = ?", (result.entity_id,)
    ).fetchone() == (node_id, "agent", "Materials delivered")
    assert db_conn.execute(
        "SELECT action, actor FROM audit_log ORDER BY id DESC LIMIT 1"
    ).fetchone() == ("progress.added", "agent")


def test_p2_progress_add_rejects_empty_text(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn)

    with pytest.raises(OperationError) as error:
        progress_add(db_conn, node_id, "  ")

    assert error.value.code == "EMPTY_TEXT"


def test_progress_add_rejects_missing_node(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        progress_add(db_conn, "missing", "Update")

    assert error.value.code == "NODE_NOT_FOUND"
