"""Tests for undoing recalculation audit records."""

import json
import sqlite3

import pytest

from docflow.operations import OperationError, node_update, recalc, undo


def _seed_chain(conn: sqlite3.Connection) -> tuple[str, str]:
    created_at = "2026-01-01T00:00:00Z"
    conn.executemany(
        "INSERT INTO nodes (id, node_type, number, name, start_date, end_date, "
        "baseline_start, baseline_end, created_at, updated_at) "
        "VALUES (?, 'stage', ?, ?, '2026-01-05', '2026-01-10', "
        "'2026-01-05', '2026-01-10', ?, ?)",
        (("a", "1", "A", created_at, created_at), ("b", "2", "B", created_at, created_at)),
    )
    conn.execute(
        "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
        "VALUES ('a-to-b', 'a', 'b', 5, ?)",
        (created_at,),
    )
    conn.commit()
    return "a", "b"


def _dates(conn: sqlite3.Connection, node_id: str) -> tuple[str, str]:
    row = conn.execute("SELECT start_date, end_date FROM nodes WHERE id = ?", (node_id,)).fetchone()
    assert row is not None
    return row[0], row[1]


def test_ur1_undo_recalc_restores_dates_and_appends_audit(
    db_conn: sqlite3.Connection,
) -> None:
    _, successor = _seed_chain(db_conn)
    original = _dates(db_conn, successor)
    result = recalc(db_conn)
    assert _dates(db_conn, successor) == ("2026-01-15", "2026-01-20")

    undo_result = undo(db_conn)

    assert _dates(db_conn, successor) == original
    assert undo_result.audit_id is not None
    action, payload_text = db_conn.execute(
        "SELECT action, payload FROM audit_log ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert action == "op.undone"
    payload = json.loads(payload_text)
    assert payload["undone_audit_id"] == result.audit_id
    assert payload["action"] == "node.recalc"


def test_ur2_undo_recalc_twice_has_nothing_to_undo(db_conn: sqlite3.Connection) -> None:
    _seed_chain(db_conn)
    recalc(db_conn)
    undo(db_conn)

    with pytest.raises(OperationError) as error:
        undo(db_conn)

    assert error.value.code == "NOTHING_TO_UNDO"


def test_ur3_undo_stack_cancels_later_operation_before_recalc(
    db_conn: sqlite3.Connection,
) -> None:
    _, successor = _seed_chain(db_conn)
    original_dates = _dates(db_conn, successor)
    recalc(db_conn)
    node_update(db_conn, successor, name="Renamed")

    undo(db_conn)

    assert db_conn.execute("SELECT name FROM nodes WHERE id = ?", (successor,)).fetchone() == ("B",)
    assert _dates(db_conn, successor) == ("2026-01-15", "2026-01-20")

    undo(db_conn)

    assert _dates(db_conn, successor) == original_dates
