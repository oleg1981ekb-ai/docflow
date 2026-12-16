"""Recalculate node dates and audit an atomic application of the result."""

import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

from docflow.core.date_engine import (
    NodeDateState,
    compute_effective_end,
    compute_new_dates,
    compute_start,
    format_date_iso,
)
from docflow.core.graph import find_cycle
from docflow.db.backup import create_backup

from .audit import atomic, utc_now, validate_actor, write_audit
from .errors import OperationError
from .graph_loader import load_graph


@dataclass(frozen=True, slots=True)
class Change:
    node_id: str
    old_start: str | None
    old_end: str | None
    new_start: str | None
    new_end: str | None


@dataclass(frozen=True, slots=True)
class RecalcResult:
    dry_run: bool
    changes: list[Change]
    backup_path: Path | None
    audit_id: int | None
    warnings: list[str]


def _has_leaf_descendants(
    state: NodeDateState,
    states: dict[str, NodeDateState],
) -> bool:
    pending = list(state.children_ids)
    visited: set[str] = set()
    while pending:
        node_id = pending.pop()
        if node_id in visited:
            continue
        visited.add(node_id)
        child = states[node_id]
        if child.is_group:
            pending.extend(child.children_ids)
        else:
            return True
    return False


def _warnings(states: dict[str, NodeDateState]) -> list[str]:
    result: list[str] = []
    for node_id in sorted(states):
        state = states[node_id]
        if state.done_date is not None or not state.manual_override or state.start_date is None:
            continue
        calculated_start = compute_start(node_id, states)
        if calculated_start is not None and calculated_start > state.start_date:
            result.append(
                f"fixed node {node_id} conflicts with calculated start "
                f"{calculated_start.isoformat()}"
            )

    for successor_id in sorted(states):
        successor = states[successor_id]
        for predecessor_id, _ in successor.lag_in:
            predecessor = states[predecessor_id]
            if not predecessor.is_group or compute_effective_end(predecessor, states) is not None:
                continue
            if not _has_leaf_descendants(predecessor, states):
                result.append(
                    f"pred group {predecessor_id} has no leaf descendants "
                    f"(active or excluded) — succ {successor_id} skipped"
                )
            elif compute_start(successor_id, states) is None:
                result.append(
                    f"pred group {predecessor_id} has no effective end — "
                    f"succ {successor_id} skipped"
                )
            else:
                result.append(
                    f"pred group {predecessor_id} has no effective end — "
                    f"its edge to succ {successor_id} is ignored"
                )
    return result


def _cycle_error(
    conn: sqlite3.Connection,
    cycle: tuple[int, ...],
    node_ids: tuple[str, ...],
) -> OperationError:
    rows = conn.execute("SELECT id, name FROM nodes").fetchall()
    names = {str(node_id): str(name) for node_id, name in rows}
    cycle_names = [names[node_ids[node_id]] for node_id in cycle]
    return OperationError(
        "CYCLE_DETECTED",
        f"Цикл зависимостей: {' → '.join(cycle_names)}.",
    )


def recalc(
    conn: sqlite3.Connection,
    *,
    actor: str = "user",
    dry_run: bool = False,
) -> RecalcResult:
    validate_actor(actor)
    graph, states = load_graph(conn)
    cycle = find_cycle(graph)
    if cycle is not None:
        raise _cycle_error(conn, cycle, tuple(states))

    calculated = compute_new_dates(states)
    updated_states = dict(states)
    changes: list[Change] = []
    for node_id, (new_start, new_end) in calculated.items():
        old = states[node_id]
        changes.append(
            Change(
                node_id=node_id,
                old_start=format_date_iso(old.start_date) if old.start_date is not None else None,
                old_end=format_date_iso(old.end_date) if old.end_date is not None else None,
                new_start=format_date_iso(new_start),
                new_end=format_date_iso(new_end),
            )
        )
        updated_states[node_id] = replace(old, start_date=new_start, end_date=new_end)
    warnings = _warnings(updated_states)

    if dry_run or not changes:
        return RecalcResult(
            dry_run=dry_run,
            changes=changes,
            backup_path=None,
            audit_id=None,
            warnings=warnings,
        )

    if conn.in_transaction:
        raise OperationError(
            "TRANSACTION_ACTIVE",
            "Завершите внешнюю транзакцию перед пересчётом, требующим резервной копии.",
        )
    backup_path = create_backup(conn)
    with atomic(conn):
        for change in changes:
            cursor = conn.execute(
                "UPDATE nodes SET start_date = ?, end_date = ?, updated_at = ? WHERE id = ?",
                (change.new_start, change.new_end, utc_now(), change.node_id),
            )
            if cursor.rowcount != 1:
                raise OperationError("NODE_NOT_FOUND", f"Узел {change.node_id!r} не найден.")
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.recalc",
            entity_type="recalc",
            entity_id=None,
            payload={
                "changes": [
                    {
                        "node_id": change.node_id,
                        "old_start": change.old_start,
                        "old_end": change.old_end,
                        "new_start": change.new_start,
                        "new_end": change.new_end,
                    }
                    for change in changes
                ],
                "warnings": warnings,
            },
        )
    return RecalcResult(
        dry_run=False,
        changes=changes,
        backup_path=backup_path,
        audit_id=audit_id,
        warnings=warnings,
    )
