"""Tests for explicit manual date fixation."""

import sqlite3

import pytest

from docflow.operations import (
    OperationError,
    link_create,
    node_create,
    node_update,
    recalc,
    undo,
)


def _stage(
    conn: sqlite3.Connection,
    name: str,
    *,
    start: str = "2026-01-05",
    end: str = "2026-01-10",
) -> str:
    number = str(conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0] + 1)
    result = node_create(
        conn,
        name=name,
        node_type="stage",
        number=number,
        start_date=start,
        end_date=end,
    )
    assert result.entity_id is not None
    return result.entity_id


def _manual_override(conn: sqlite3.Connection, node_id: str) -> int:
    return int(
        conn.execute("SELECT manual_override FROM nodes WHERE id = ?", (node_id,)).fetchone()[0]
    )


def test_mo1_manual_date_edit_does_not_set_fixation_automatically(
    db_conn: sqlite3.Connection,
) -> None:
    node_id = _stage(db_conn, "Stage")

    node_update(db_conn, node_id, start_date="2026-01-06")

    assert _manual_override(db_conn, node_id) == 0
    assert db_conn.execute("SELECT start_date FROM nodes WHERE id = ?", (node_id,)).fetchone() == (
        "2026-01-06",
    )


def test_mo2_explicit_false_clears_fixation(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    node_update(db_conn, node_id, manual_override=True)

    node_update(db_conn, node_id, manual_override=False)

    assert _manual_override(db_conn, node_id) == 0


def test_mo3_explicit_true_sets_fixation(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")

    node_update(db_conn, node_id, manual_override=True)

    assert _manual_override(db_conn, node_id) == 1


def test_mo4_non_date_edit_leaves_fixation_unchanged(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    node_update(db_conn, node_id, manual_override=True)

    node_update(db_conn, node_id, name="Renamed")

    assert _manual_override(db_conn, node_id) == 1


def test_mo5_none_does_not_change_fixation_during_date_edit(
    db_conn: sqlite3.Connection,
) -> None:
    node_id = _stage(db_conn, "Stage")

    node_update(db_conn, node_id, end_date="2026-01-12", manual_override=None)

    assert _manual_override(db_conn, node_id) == 0
    payload = db_conn.execute("SELECT payload FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()[
        0
    ]
    assert "manual_override" not in payload


def test_mo6_max_rule_handles_both_later_reserve_and_required_push(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "Predecessor", end="2026-01-10")
    reserve = _stage(db_conn, "Reserve", start="2026-01-16", end="2026-01-20")
    push = _stage(db_conn, "Push", start="2026-01-12", end="2026-01-16")
    link_create(db_conn, predecessor, reserve, lag_days=5)
    link_create(db_conn, predecessor, push, lag_days=5)
    node_update(db_conn, push, start_date="2026-01-12", end_date="2026-01-16")

    result = recalc(db_conn, dry_run=True)

    changes = {change.node_id: change.new_start for change in result.changes}
    assert reserve not in changes
    assert changes[push] == "2026-01-15"
    assert _manual_override(db_conn, reserve) == 0
    assert _manual_override(db_conn, push) == 0


def test_mo7_undo_restores_explicit_fixation_flag(db_conn: sqlite3.Connection) -> None:
    node_id = _stage(db_conn, "Stage")
    node_update(db_conn, node_id, manual_override=True)

    undo(db_conn)

    assert _manual_override(db_conn, node_id) == 0


def test_manual_override_cannot_be_set_on_group(db_conn: sqlite3.Connection) -> None:
    parent = _stage(db_conn, "Parent")
    child = node_create(
        db_conn,
        name="Child",
        node_type="stage",
        parent_id=parent,
        start_date="2026-01-05",
        end_date="2026-01-10",
        confirm_group=True,
    )
    assert child.entity_id is not None

    with pytest.raises(OperationError) as error:
        node_update(db_conn, parent, manual_override=True)

    assert error.value.code == "GROUP_HAS_NO_MANUAL_OVERRIDE"
