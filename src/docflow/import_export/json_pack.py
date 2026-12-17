"""Atomic import and deterministic export of versioned JSON packs."""

import sqlite3
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docflow.core.date_engine import parse_date
from docflow.db.backup import create_backup
from docflow.operations.audit import atomic, new_id, write_audit

from .errors import pack_error
from .validation import ValidatedNode, validate_pack


@dataclass(frozen=True)
class ImportResult:
    applied: bool
    counts: dict[str, int]
    created_ids: dict[str, dict[str, str]]
    warnings: list[str]
    backup_path: Path | None
    audit_id: int | None


def _row_dicts(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    columns = tuple(column[0] for column in cursor.description or ())
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _parse_export_date(value: str | None, field: str, node_id: str) -> str | None:
    if value is None:
        return None
    try:
        return parse_date(value).isoformat()
    except ValueError as exc:
        raise pack_error(
            "INVALID_DATE_FORMAT",
            f"Узел {node_id!r}: некорректная дата в поле {field!r}.",
            node=node_id,
            field=field,
        ) from exc


def _export_order(
    nodes: list[dict[str, Any]],
    object_id: str | None,
) -> list[dict[str, Any]]:
    nodes_by_id = {str(node["id"]): node for node in nodes}
    children: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        parent_id = node["parent_id"]
        if parent_id is not None:
            children.setdefault(str(parent_id), []).append(node)

    def sort_key(node: dict[str, Any]) -> tuple[int, str]:
        return int(node["sort_order"]), str(node["id"])

    for child_nodes in children.values():
        child_nodes.sort(key=sort_key)

    if object_id is not None:
        if object_id not in nodes_by_id:
            raise pack_error(
                "NODE_NOT_FOUND",
                f"Объект {object_id!r} не найден.",
                node=object_id,
            )
        roots = [nodes_by_id[object_id]]
    else:
        roots = [
            node
            for node in nodes
            if node["parent_id"] is None or str(node["parent_id"]) not in nodes_by_id
        ]
        roots.sort(key=sort_key)

    ordered: list[dict[str, Any]] = []
    seen: set[str] = set()
    pending = deque(roots)
    while pending:
        node = pending.popleft()
        node_id = str(node["id"])
        if node_id in seen:
            continue
        seen.add(node_id)
        ordered.append(node)
        pending.extend(children.get(node_id, ()))

    if object_id is None and len(ordered) != len(nodes):
        remainder = sorted(
            (node for node in nodes if str(node["id"]) not in seen),
            key=sort_key,
        )
        for node in remainder:
            node_id = str(node["id"])
            if node_id not in seen:
                pending = deque([node])
                while pending:
                    current = pending.popleft()
                    current_id = str(current["id"])
                    if current_id in seen:
                        continue
                    seen.add(current_id)
                    ordered.append(current)
                    pending.extend(children.get(current_id, ()))
    return ordered


def export_pack(conn: sqlite3.Connection, object_id: str | None = None) -> dict[str, Any]:
    node_rows = _row_dicts(
        conn.execute(
            "SELECT id, parent_id, node_type, number, name, sort_order, is_excluded, "
            "manual_override, executor, internal_note, start_date, end_date, baseline_start, "
            "baseline_end, done_date, confirmation, created_at, updated_at FROM nodes"
        )
    )
    ordered = _export_order(node_rows, object_id)
    selected_ids = {str(node["id"]) for node in ordered}
    key_by_id = {str(node["id"]): f"n{index}" for index, node in enumerate(ordered, start=1)}

    parent_numbers: dict[str, str | None] = {}
    external_parent_ids = {
        str(node["parent_id"])
        for node in ordered
        if node["parent_id"] is not None and str(node["parent_id"]) not in selected_ids
    }
    if external_parent_ids:
        placeholders = ",".join("?" for _ in external_parent_ids)
        rows = conn.execute(
            f"SELECT id, number FROM nodes WHERE id IN ({placeholders})",
            tuple(sorted(external_parent_ids)),
        ).fetchall()
        parent_numbers = {str(row[0]): row[1] for row in rows}

    exported_nodes: list[dict[str, Any]] = []
    for node in ordered:
        node_id = str(node["id"])
        parent_id = str(node["parent_id"]) if node["parent_id"] is not None else None
        if parent_id is None:
            parent: str | None = None
        elif parent_id in key_by_id:
            parent = key_by_id[parent_id]
        else:
            parent = parent_numbers.get(parent_id)
        exported: dict[str, Any] = {
            "key": key_by_id[node_id],
            "parent": parent,
            "node_type": node["node_type"],
            "name": node["name"],
            "sort_order": node["sort_order"],
            "is_excluded": node["is_excluded"],
            "manual_override": node["manual_override"],
            "created_at": node["created_at"],
            "updated_at": node["updated_at"],
        }
        if node["number"] is not None:
            exported["number"] = node["number"]
        for source, target in (
            ("start_date", "start"),
            ("end_date", "end"),
            ("baseline_start", "baseline_start"),
            ("baseline_end", "baseline_end"),
            ("done_date", "done_date"),
        ):
            parsed = _parse_export_date(node[source], source, node_id)
            if parsed is not None:
                exported[target] = parsed
        for field in ("executor", "internal_note", "confirmation"):
            if node[field] is not None:
                exported[field] = node[field]
        exported_nodes.append(exported)

    dependency_rows = conn.execute(
        "SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies ORDER BY id"
    ).fetchall()
    exported_links = [
        {
            "from": key_by_id[str(pred_id)],
            "to": key_by_id[str(succ_id)],
            "lag": lag_days,
            "created_at": created_at,
        }
        for _, pred_id, succ_id, lag_days, created_at in dependency_rows
        if str(pred_id) in selected_ids and str(succ_id) in selected_ids
    ]

    progress_rows = conn.execute(
        "SELECT node_id, created_at, actor, text FROM progress_log ORDER BY created_at, id"
    ).fetchall()
    exported_progress = [
        {
            "node": key_by_id[str(node_id)],
            "created_at": created_at,
            "actor": actor,
            "text": text,
        }
        for node_id, created_at, actor, text in progress_rows
        if str(node_id) in selected_ids
    ]

    field_rows = conn.execute(
        "SELECT node_id, field_name, field_type, value FROM custom_fields "
        "ORDER BY node_id, field_name"
    ).fetchall()
    exported_fields = [
        {
            "node": key_by_id[str(node_id)],
            "field_name": field_name,
            "field_type": field_type,
            "value": value,
        }
        for node_id, field_name, field_type, value in field_rows
        if str(node_id) in selected_ids
    ]
    return {
        "version": 1,
        "nodes": exported_nodes,
        "links": exported_links,
        "progress_log": exported_progress,
        "custom_fields": exported_fields,
    }


def _insert_node(
    conn: sqlite3.Connection,
    node: ValidatedNode,
    node_id: str,
    parent_id: str | None,
    actor: str,
) -> None:
    conn.execute(
        "INSERT INTO nodes (id, parent_id, node_type, number, name, sort_order, is_excluded, "
        "manual_override, executor, internal_note, start_date, end_date, baseline_start, "
        "baseline_end, done_date, confirmation, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            node_id,
            parent_id,
            node.node_type,
            node.number,
            node.name,
            node.sort_order,
            node.is_excluded,
            node.manual_override,
            node.executor,
            node.internal_note,
            node.start_date,
            node.end_date,
            node.baseline_start,
            node.baseline_end,
            node.done_date,
            node.confirmation,
            node.created_at,
            node.updated_at,
        ),
    )
    write_audit(
        conn,
        actor=actor,
        action="node.imported",
        entity_type="node",
        entity_id=node_id,
        payload={"key": node.key, "id": node_id},
    )


def import_pack(
    conn: sqlite3.Connection,
    pack: dict[str, Any],
    *,
    dry_run: bool = False,
    actor: str = "user",
) -> ImportResult:
    if not isinstance(actor, str) or not actor.strip():
        raise pack_error(
            "MISSING_REQUIRED_FIELD",
            "Укажите непустое имя исполнителя.",
            field="actor",
        )
    validated = validate_pack(conn, pack)
    counts = validated.counts
    proposed_ids = {node.key: new_id() for node in validated.nodes}
    if dry_run:
        return ImportResult(
            applied=False,
            counts=counts,
            created_ids={"nodes": proposed_ids},
            warnings=[],
            backup_path=None,
            audit_id=None,
        )
    if not any(counts.values()):
        return ImportResult(
            applied=True,
            counts=counts,
            created_ids={"nodes": {}},
            warnings=[],
            backup_path=None,
            audit_id=None,
        )
    if conn.in_transaction:
        raise pack_error(
            "TRANSACTION_ACTIVE",
            "Завершите внешнюю транзакцию перед импортом с резервным копированием.",
        )

    backup_path = create_backup(conn)
    audit_id: int | None = None
    try:
        with atomic(conn):
            for node in validated.node_order():
                node_id = proposed_ids[node.key]
                if node.parent is None:
                    parent_id = None
                elif node.parent in proposed_ids:
                    parent_id = proposed_ids[node.parent]
                else:
                    parent_id = node.existing_parent_id
                _insert_node(conn, node, node_id, parent_id, actor)

            for link in validated.links:
                link_id = new_id()
                pred_id = proposed_ids[link.from_key]
                succ_id = proposed_ids[link.to_key]
                conn.execute(
                    "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (link_id, pred_id, succ_id, link.lag, link.created_at),
                )
                write_audit(
                    conn,
                    actor=actor,
                    action="link.imported",
                    entity_type="link",
                    entity_id=link_id,
                    payload={
                        "id": link_id,
                        "pred_id": pred_id,
                        "succ_id": succ_id,
                        "lag_days": link.lag,
                        "created_at": link.created_at,
                    },
                )

            for progress_entry in validated.progress_log:
                progress_id = new_id()
                node_id = (
                    progress_entry.existing_node_id
                    if progress_entry.existing_node_id is not None
                    else proposed_ids[progress_entry.node_ref]
                )
                conn.execute(
                    "INSERT INTO progress_log (id, node_id, created_at, actor, text) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (progress_id, node_id, progress_entry.created_at, actor, progress_entry.text),
                )
                write_audit(
                    conn,
                    actor=actor,
                    action="progress.imported",
                    entity_type="progress",
                    entity_id=progress_id,
                    payload={
                        "id": progress_id,
                        "node_id": node_id,
                        "created_at": progress_entry.created_at,
                        "actor": actor,
                        "text": progress_entry.text,
                    },
                )

            for field_entry in validated.custom_fields:
                field_id = new_id()
                node_id = (
                    field_entry.existing_node_id
                    if field_entry.existing_node_id is not None
                    else proposed_ids[field_entry.node_ref]
                )
                conn.execute(
                    "INSERT INTO custom_fields (id, node_id, field_name, field_type, value) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        field_id,
                        node_id,
                        field_entry.field_name,
                        field_entry.field_type,
                        field_entry.value,
                    ),
                )
                write_audit(
                    conn,
                    actor=actor,
                    action="custom_field.imported",
                    entity_type="custom_field",
                    entity_id=field_id,
                    payload={
                        "id": field_id,
                        "node_id": node_id,
                        "field_name": field_entry.field_name,
                        "field_type": field_entry.field_type,
                        "value": field_entry.value,
                    },
                )

            audit_id = write_audit(
                conn,
                actor=actor,
                action="pack.imported",
                entity_type="pack",
                entity_id=None,
                payload={"version": 1, "counts": counts},
            )
    except sqlite3.IntegrityError as exc:
        raise pack_error(
            "OPERATION_ERROR",
            f"Импорт пакета отменён из-за ограничения базы данных: {exc}",
        ) from exc
    if audit_id is None:
        raise pack_error("UNEXPECTED", "Импорт завершился без записи pack.imported.")
    return ImportResult(
        applied=True,
        counts=counts,
        created_ids={"nodes": proposed_ids},
        warnings=[],
        backup_path=backup_path,
        audit_id=audit_id,
    )
