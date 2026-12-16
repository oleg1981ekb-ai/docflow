"""Tests for the recalculate operation."""

import sqlite3
from datetime import date
from importlib import import_module

import pytest

from docflow.core.date_engine import NodeDateState
from docflow.core.model import Graph, Link, Node
from docflow.db.backup import verify_backup
from docflow.operations import (
    OperationError,
    link_create,
    node_create,
    node_done,
    node_exclude,
    node_update,
    recalc,
)


def _stage(
    conn: sqlite3.Connection,
    name: str,
    *,
    start: str = "2026-01-05",
    end: str = "2026-01-10",
    parent_id: str | None = None,
) -> str:
    if parent_id is None:
        count = conn.execute("SELECT COUNT(*) FROM nodes WHERE parent_id IS NULL").fetchone()[0]
        number = str(count + 1)
    else:
        number = None
    result = node_create(
        conn,
        name=name,
        node_type="stage",
        parent_id=parent_id,
        number=number,
        start_date=start,
        end_date=end,
        confirm_group=parent_id is not None
        and conn.execute("SELECT 1 FROM nodes WHERE parent_id = ?", (parent_id,)).fetchone()
        is None,
    )
    assert result.entity_id is not None
    return result.entity_id


def _dates(conn: sqlite3.Connection, node_id: str) -> tuple[str | None, str | None]:
    row = conn.execute("SELECT start_date, end_date FROM nodes WHERE id = ?", (node_id,)).fetchone()
    assert row is not None
    return row[0], row[1]


def test_r1_empty_dry_run_has_no_changes_or_side_effects(
    db_conn: sqlite3.Connection,
) -> None:
    result = recalc(db_conn, dry_run=True)

    assert result.changes == []
    assert result.backup_path is None
    assert result.audit_id is None
    assert result.warnings == []


def test_r2_recalc_pushes_start_by_predecessor_and_lag(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", start="2026-01-05", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn, dry_run=True)

    assert _dates(db_conn, successor) == ("2026-01-05", "2026-01-05")
    assert [(change.new_start, change.new_end) for change in result.changes] == [
        ("2026-01-15", "2026-01-15")
    ]


def test_r3_recalc_preserves_duration(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-10")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn, dry_run=True)

    assert [(change.new_start, change.new_end) for change in result.changes] == [
        ("2026-01-15", "2026-01-20")
    ]


def test_r4_recalc_supports_negative_lag(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor, lag_days=-2)

    result = recalc(db_conn, dry_run=True)

    assert result.changes[0].new_start == "2026-01-08"


def test_r5_excluded_chain_accumulates_lags_and_preserves_duration(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    excluded = _stage(db_conn, "B", start="2026-01-12", end="2026-01-17")
    successor = _stage(db_conn, "C", start="2026-01-11", end="2026-01-16")
    node_exclude(db_conn, excluded)
    link_create(db_conn, predecessor, excluded, lag_days=5)
    link_create(db_conn, excluded, successor, lag_days=3)

    result = recalc(db_conn, dry_run=True)
    changes = {change.node_id: (change.new_start, change.new_end) for change in result.changes}

    assert changes == {
        excluded: ("2026-01-15", "2026-01-20"),
        successor: ("2026-01-18", "2026-01-23"),
    }


def test_r6_group_predecessor_uses_latest_active_leaf(db_conn: sqlite3.Connection) -> None:
    group = _stage(db_conn, "Group")
    _stage(db_conn, "A1", start="2026-01-01", end="2026-01-10", parent_id=group)
    _stage(db_conn, "A2", start="2026-01-01", end="2026-01-15", parent_id=group)
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, group, successor, lag_days=2)

    result = recalc(db_conn, dry_run=True)

    assert result.changes[0].new_start == "2026-01-17"


def test_r7_done_node_is_unchanged_and_successor_uses_done_date(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "Done", start="2026-01-05", end="2026-01-10")
    node_done(db_conn, predecessor, "2026-01-20", "act")
    successor = _stage(db_conn, "Successor", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor)

    result = recalc(db_conn, dry_run=True)

    assert _dates(db_conn, predecessor) == ("2026-01-05", "2026-01-10")
    assert [change.node_id for change in result.changes] == [successor]
    assert result.changes[0].new_start == "2026-01-20"


def test_r8_manual_override_skips_node_but_successor_uses_its_current_end(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    fixed = _stage(db_conn, "B", start="2026-01-05", end="2026-01-10")
    successor = _stage(db_conn, "C", start="2026-01-05", end="2026-01-05")
    node_update(db_conn, fixed, manual_override=True)
    link_create(db_conn, predecessor, fixed, lag_days=5)
    link_create(db_conn, fixed, successor)

    result = recalc(db_conn, dry_run=True)

    changes = {change.node_id: change.new_start for change in result.changes}
    assert fixed not in changes
    assert changes[successor] == "2026-01-10"
    assert result.warnings == [f"fixed node {fixed} conflicts with calculated start 2026-01-15"]


def test_r9_apply_creates_backup_applies_changes_and_audits(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn)

    assert _dates(db_conn, successor) == ("2026-01-15", "2026-01-15")
    assert result.backup_path is not None
    assert verify_backup(result.backup_path)
    assert result.audit_id is not None
    row = db_conn.execute(
        "SELECT action, entity_type, payload FROM audit_log WHERE id = ?", (result.audit_id,)
    ).fetchone()
    assert row is not None
    assert row[0:2] == ("node.recalc", "recalc")
    assert '"old_start":"2026-01-05"' in row[2]


def test_r10_noop_recalc_does_not_backup_or_audit(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-20", end="2026-01-25")
    link_create(db_conn, predecessor, successor, lag_days=5)
    audits_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    result = recalc(db_conn)

    assert result.changes == []
    assert result.backup_path is None
    assert result.audit_id is None
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audits_before


def test_r11_recalc_rejects_cycles_without_side_effects(db_conn: sqlite3.Connection) -> None:
    first = _stage(db_conn, "Alpha")
    second = _stage(db_conn, "Beta")
    link_create(db_conn, first, second)
    db_conn.execute(
        "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
        "VALUES ('cycle-edge', ?, ?, 0, '2026-01-01T00:00:00Z')",
        (second, first),
    )
    audits_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    dates_before = db_conn.execute(
        "SELECT id, start_date, end_date FROM nodes ORDER BY id"
    ).fetchall()

    with pytest.raises(OperationError) as error:
        recalc(db_conn)

    assert error.value.code == "CYCLE_DETECTED"
    assert "Alpha" in error.value.message
    assert "Beta" in error.value.message
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audits_before
    assert (
        db_conn.execute("SELECT id, start_date, end_date FROM nodes ORDER BY id").fetchall()
        == dates_before
    )


def test_r12_excluded_node_with_zero_lag_does_not_break_chain(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    excluded = _stage(db_conn, "B", start="2026-01-05", end="2026-01-10")
    successor = _stage(db_conn, "C", start="2026-01-05", end="2026-01-05")
    node_exclude(db_conn, excluded)
    link_create(db_conn, predecessor, excluded)
    link_create(db_conn, excluded, successor)

    result = recalc(db_conn, dry_run=True)

    changes = {change.node_id: change.new_start for change in result.changes}
    assert changes[excluded] == "2026-01-10"
    assert changes[successor] == "2026-01-10"


def test_r13a_group_uses_excluded_leaves_when_no_active_leaf_exists(
    db_conn: sqlite3.Connection,
) -> None:
    group = _stage(db_conn, "Group")
    first = _stage(db_conn, "Excluded one", start="2026-01-12", end="2026-01-17", parent_id=group)
    second = _stage(db_conn, "Excluded two", start="2026-01-18", end="2026-01-20", parent_id=group)
    node_exclude(db_conn, first)
    node_exclude(db_conn, second)
    successor = _stage(db_conn, "Successor", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, group, successor, lag_days=2)

    result = recalc(db_conn, dry_run=True)

    assert result.warnings == []
    assert result.changes[0].new_start == "2026-01-20"


def test_r13b_fully_empty_group_warns_and_skips_successor(
    db_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    group = NodeDateState(
        node_id="group",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=None,
        end_date=None,
        manual_override=False,
        lag_in=(),
        is_group=True,
        children_ids=(),
    )
    successor = NodeDateState(
        node_id="successor",
        node_type="stage",
        parent_id=None,
        is_excluded=False,
        done_date=None,
        start_date=date(2026, 1, 5),
        end_date=date(2026, 1, 5),
        manual_override=False,
        lag_in=(("group", 2),),
        is_group=False,
        children_ids=(),
    )
    graph = Graph.of([Node(0, None), Node(1, None)], [Link(0, 1, 2)])
    recalc_module = import_module("docflow.operations.recalc")
    monkeypatch.setattr(
        recalc_module,
        "load_graph",
        lambda _conn: (graph, {"group": group, "successor": successor}),
    )
    audits_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    result = recalc(db_conn, dry_run=True)

    assert result.changes == []
    assert result.warnings == [
        "pred group group has no leaf descendants (active or excluded) — succ successor skipped"
    ]
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audits_before


def test_r13c_excluded_group_leaves_without_dates_warn_and_skip(
    db_conn: sqlite3.Connection,
) -> None:
    group = _stage(db_conn, "Group")
    excluded = _stage(db_conn, "Excluded", parent_id=group)
    db_conn.execute(
        "UPDATE nodes SET start_date = NULL, end_date = NULL, is_excluded = 1 WHERE id = ?",
        (excluded,),
    )
    successor = _stage(db_conn, "Successor", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, group, successor, lag_days=2)

    result = recalc(db_conn, dry_run=True)

    assert result.changes == []
    assert len(result.warnings) == 1
    assert "pred group" in result.warnings[0]
    assert "no effective end" in result.warnings[0]


def test_r14_recalc_pushes_later_under_max_rule(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn, dry_run=True)

    assert result.changes[0].new_start == "2026-01-15"


def test_r15_recalc_preserves_existing_reserve(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-20", end="2026-01-25")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn)

    assert result.changes == []
    assert _dates(db_conn, successor) == ("2026-01-20", "2026-01-25")
    assert result.backup_path is None


def test_r16_second_recalc_is_idempotent(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-10")
    link_create(db_conn, predecessor, successor, lag_days=5)

    first = recalc(db_conn)
    second = recalc(db_conn)

    assert len(first.changes) == 1
    assert second.changes == []
    assert second.backup_path is None
    assert db_conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = 'node.recalc'"
    ).fetchone() == (1,)


def test_recalc_with_changes_rejects_an_open_external_transaction(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, predecessor, successor, lag_days=5)
    db_conn.execute("UPDATE nodes SET internal_note = 'pending' WHERE id = ?", (successor,))
    audits_before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    with pytest.raises(OperationError) as error:
        recalc(db_conn)

    assert error.value.code == "TRANSACTION_ACTIVE"
    assert db_conn.in_transaction
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audits_before
    db_conn.rollback()


def test_r17_max_rule_preserves_nonzero_duration(db_conn: sqlite3.Connection) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    successor = _stage(db_conn, "B", start="2026-01-05", end="2026-01-08")
    link_create(db_conn, predecessor, successor, lag_days=5)

    result = recalc(db_conn, dry_run=True)

    assert result.changes[0].new_start == "2026-01-15"
    assert result.changes[0].new_end == "2026-01-18"


def test_r18_excluded_node_pushes_later_but_uses_start_as_effective_end(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    excluded = _stage(db_conn, "B", start="2026-01-05", end="2026-01-10")
    successor = _stage(db_conn, "C", start="2026-01-05", end="2026-01-10")
    node_exclude(db_conn, excluded)
    link_create(db_conn, predecessor, excluded, lag_days=5)
    link_create(db_conn, excluded, successor, lag_days=3)

    result = recalc(db_conn, dry_run=True)

    changes = {change.node_id: (change.new_start, change.new_end) for change in result.changes}
    assert changes[excluded] == ("2026-01-15", "2026-01-20")
    assert changes[successor] == ("2026-01-18", "2026-01-23")


def test_r19_active_group_leaf_takes_priority_over_later_excluded_leaf(
    db_conn: sqlite3.Connection,
) -> None:
    group = _stage(db_conn, "Group")
    _stage(db_conn, "Active", start="2026-01-01", end="2026-01-10", parent_id=group)
    excluded = _stage(db_conn, "Excluded", start="2026-01-20", end="2026-01-25", parent_id=group)
    node_exclude(db_conn, excluded)
    successor = _stage(db_conn, "Successor", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, group, successor, lag_days=2)

    result = recalc(db_conn, dry_run=True)

    assert result.changes[0].new_start == "2026-01-12"


def test_r20_excluded_group_leaf_without_start_date_has_no_effective_end(
    db_conn: sqlite3.Connection,
) -> None:
    group = _stage(db_conn, "Group")
    excluded = _stage(db_conn, "Excluded", parent_id=group)
    node_exclude(db_conn, excluded)
    db_conn.execute("UPDATE nodes SET start_date = NULL, end_date = NULL WHERE id = ?", (excluded,))
    successor = _stage(db_conn, "Successor", start="2026-01-05", end="2026-01-05")
    link_create(db_conn, group, successor, lag_days=2)

    result = recalc(db_conn, dry_run=True)

    assert result.changes == []
    assert any("no effective end" in warning for warning in result.warnings)


def test_r21_group_uses_excluded_child_start_after_chain_recalculation(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor = _stage(db_conn, "A", end="2026-01-10")
    group = _stage(db_conn, "Group")
    excluded = _stage(db_conn, "B", start="2026-01-12", end="2026-01-17", parent_id=group)
    node_exclude(db_conn, excluded)
    successor = _stage(db_conn, "C", start="2026-01-05", end="2026-01-10")
    link_create(db_conn, predecessor, excluded, lag_days=5)
    link_create(db_conn, group, successor, lag_days=3)

    result = recalc(db_conn, dry_run=True)

    changes = {change.node_id: change.new_start for change in result.changes}
    assert changes[excluded] == "2026-01-15"
    assert changes[successor] == "2026-01-18"
