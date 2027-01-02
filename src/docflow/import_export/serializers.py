"""Read-only JSON serializers for database-backed commands."""

import json
import sqlite3
from datetime import date
from typing import Any

from docflow.core.date_engine import NodeDateState, add_days, compute_effective_end, days_until
from docflow.core.ordering import sibling_sort_key
from docflow.operations.errors import OperationError
from docflow.operations.graph_loader import load_graph

from .errors import pack_error


def _row_dicts(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    columns = tuple(column[0] for column in cursor.description or ())
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _context(
    conn: sqlite3.Connection,
) -> tuple[dict[str, dict[str, Any]], dict[str, NodeDateState]]:
    try:
        _, states = load_graph(conn)
    except OperationError as exc:
        raise pack_error(
            "INVALID_NODE_REFERENCE",
            exc.message,
        ) from exc
    except ValueError as exc:
        raise pack_error("INVALID_DATE_FORMAT", str(exc)) from exc
    rows = _row_dicts(conn.execute("SELECT * FROM nodes"))
    return {str(row["id"]): row for row in rows}, states


def _effective_start(state: NodeDateState, states: dict[str, NodeDateState]) -> date | None:
    if not state.is_group:
        return state.start_date
    leaves: list[NodeDateState] = []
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
            leaves.append(child)
    active = [leaf for leaf in leaves if not leaf.is_excluded]
    selected = active if active else [leaf for leaf in leaves if leaf.is_excluded]
    starts = [leaf.start_date for leaf in selected if leaf.start_date is not None]
    return min(starts) if starts else None


def _node_payload(
    node_id: str,
    rows: dict[str, dict[str, Any]],
    states: dict[str, NodeDateState],
) -> dict[str, Any]:
    row = rows[node_id]
    state = states[node_id]
    effective_end = compute_effective_end(state, states)
    effective_start = _effective_start(state, states)
    payload = dict(row)
    payload.update(
        {
            "is_group": state.is_group,
            "effective_start": (
                effective_start.isoformat() if effective_start is not None else None
            ),
            "effective_end": effective_end.isoformat() if effective_end is not None else None,
        }
    )
    return payload


def _require_node(
    node_id: str,
    rows: dict[str, dict[str, Any]],
    states: dict[str, NodeDateState],
) -> dict[str, Any]:
    if node_id not in rows:
        raise pack_error("NODE_NOT_FOUND", f"Узел {node_id!r} не найден.", node=node_id)
    return _node_payload(node_id, rows, states)


def _number_sort_key(
    node: dict[str, Any],
) -> tuple[int, tuple[int, ...] | tuple[int, str, str]]:
    return sibling_sort_key(
        node.get("number"),
        int(node.get("sort_order") or 0),
        str(node.get("created_at") or ""),
        str(node["id"]),
    )


def _children_payload(
    node_id: str,
    rows: dict[str, dict[str, Any]],
    states: dict[str, NodeDateState],
    depth: int,
) -> list[dict[str, Any]]:
    if depth <= 0:
        return []
    child_ids = [child_id for child_id in states[node_id].children_ids if child_id in rows]
    child_ids.sort(key=lambda child_id: _number_sort_key(rows[child_id]))
    children: list[dict[str, Any]] = []
    for child_id in child_ids:
        child = _require_node(child_id, rows, states)
        child["children"] = _children_payload(child_id, rows, states, depth - 1)
        children.append(child)
    return children


def serialize_node_tree(conn: sqlite3.Connection, node_id: str, depth: int = 1) -> dict[str, Any]:
    """Node payload with canonical ordered children up to depth (SPEC §7.2)."""
    rows, states = _context(conn)
    node = _require_node(node_id, rows, states)
    node["children"] = _children_payload(node_id, rows, states, depth)
    return node


def serialize_node(conn: sqlite3.Connection, node_id: str) -> dict[str, Any]:
    rows, states = _context(conn)
    return _require_node(node_id, rows, states)


def _subtree_ids(
    rows: dict[str, dict[str, Any]],
    root_id: str,
) -> tuple[list[str], dict[str, list[str]]]:
    if root_id not in rows:
        raise pack_error("NODE_NOT_FOUND", f"Объект {root_id!r} не найден.", node=root_id)
    children: dict[str, list[str]] = {}
    for node_id, node in rows.items():
        parent_id = node["parent_id"]
        if parent_id is not None:
            children.setdefault(str(parent_id), []).append(node_id)
    for child_ids in children.values():
        child_ids.sort(key=lambda child_id: _number_sort_key(rows[child_id]))
    ordered: list[str] = []
    pending = [root_id]
    while pending:
        node_id = pending.pop(0)
        if node_id in ordered:
            continue
        ordered.append(node_id)
        pending.extend(children.get(node_id, ()))
    return ordered, children


def serialize_object(conn: sqlite3.Connection, object_id: str) -> dict[str, Any]:
    rows, states = _context(conn)
    node_ids, children = _subtree_ids(rows, object_id)
    selected = set(node_ids)

    def build_tree(node_id: str) -> dict[str, Any]:
        result = _require_node(node_id, rows, states)
        result["children"] = [build_tree(child_id) for child_id in children.get(node_id, ())]
        return result

    placeholders = ",".join("?" for _ in selected)
    params = tuple(sorted(selected))
    dependencies = _row_dicts(
        conn.execute(
            f"SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies "
            f"WHERE pred_id IN ({placeholders}) AND succ_id IN ({placeholders}) ORDER BY id",
            (*params, *params),
        )
    )
    progress_log = _row_dicts(
        conn.execute(
            f"SELECT id, node_id, created_at, actor, text FROM progress_log "
            f"WHERE node_id IN ({placeholders}) ORDER BY created_at, id",
            params,
        )
    )
    custom_fields = _row_dicts(
        conn.execute(
            f"SELECT id, node_id, field_name, field_type, value FROM custom_fields "
            f"WHERE node_id IN ({placeholders}) ORDER BY node_id, field_name",
            params,
        )
    )
    return {
        "root": build_tree(object_id),
        "dependencies": dependencies,
        "progress_log": progress_log,
        "custom_fields": custom_fields,
    }


def _serialize_row(
    conn: sqlite3.Connection,
    table: str,
    row_id: str,
    id_field: str,
    missing_code: str,
    entity: str,
) -> dict[str, Any]:
    cursor = conn.execute(f"SELECT * FROM {table} WHERE {id_field} = ?", (row_id,))
    row = cursor.fetchone()
    if row is None:
        raise pack_error(missing_code, f"{entity} {row_id!r} не найден.", node=row_id)
    return dict(zip((column[0] for column in cursor.description or ()), row, strict=True))


def serialize_link(conn: sqlite3.Connection, link_id: str) -> dict[str, Any]:
    return _serialize_row(
        conn,
        "dependencies",
        link_id,
        "id",
        "LINK_NOT_FOUND",
        "Связь",
    )


def serialize_progress(conn: sqlite3.Connection, log_id: str) -> dict[str, Any]:
    return _serialize_row(
        conn,
        "progress_log",
        log_id,
        "id",
        "PROGRESS_NOT_FOUND",
        "Запись хода выполнения",
    )


def serialize_due(conn: sqlite3.Connection, days: int = 7) -> list[dict[str, Any]]:
    if type(days) is not int or days < 0:
        raise pack_error(
            "MISSING_REQUIRED_FIELD",
            "Количество дней должно быть неотрицательным целым числом.",
            field="days",
        )
    rows, states = _context(conn)
    today = date.today()
    cutoff = add_days(today, days)
    due: list[dict[str, Any]] = []
    for node_id, row in rows.items():
        state = states[node_id]
        if (
            row["node_type"] != "stage"
            or state.is_group
            or state.is_excluded
            or state.done_date is not None
            or state.end_date is None
            or state.end_date > cutoff
        ):
            continue
        item = _node_payload(node_id, rows, states)
        item["days_remaining"] = days_until(today, state.end_date)
        due.append(item)
    due.sort(
        key=lambda item: (
            item["effective_end"] >= today.isoformat(),
            item["effective_end"],
            _number_sort_key(item),
        )
    )
    return due


def serialize_find(conn: sqlite3.Connection, query: str) -> list[dict[str, Any]]:
    if not isinstance(query, str) or not query.strip():
        raise pack_error(
            "MISSING_REQUIRED_FIELD",
            "Укажите текст для поиска.",
            field="query",
        )
    rows, states = _context(conn)
    needle = query.casefold()
    matched = [
        row
        for row in rows.values()
        if any(
            needle in str(row.get(field) or "").casefold()
            for field in ("name", "number", "executor")
        )
    ]
    return [
        _node_payload(str(row["id"]), rows, states) for row in sorted(matched, key=_number_sort_key)
    ]


def serialize_history(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
) -> list[dict[str, Any]]:
    rows = _row_dicts(
        conn.execute(
            "SELECT id, created_at, actor, action, entity_type, entity_id, payload "
            "FROM audit_log WHERE entity_type = ? AND entity_id = ? ORDER BY id",
            (entity_type, entity_id),
        )
    )
    for row in rows:
        payload_text = row["payload"]
        try:
            row["payload"] = json.loads(payload_text) if payload_text is not None else None
        except json.JSONDecodeError as exc:
            raise pack_error(
                "OPERATION_ERROR",
                f"Некорректный JSON в записи аудита {row['id']}.",
            ) from exc
    return rows


def serialize_log(
    conn: sqlite3.Connection,
    node_id: str | None = None,
) -> list[dict[str, Any]]:
    if node_id is not None:
        exists = conn.execute("SELECT 1 FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if exists is None:
            raise pack_error("NODE_NOT_FOUND", f"Узел {node_id!r} не найден.", node=node_id)
        return _row_dicts(
            conn.execute(
                "SELECT id, node_id, created_at, actor, text FROM progress_log "
                "WHERE node_id = ? ORDER BY created_at, id",
                (node_id,),
            )
        )
    return _row_dicts(
        conn.execute(
            "SELECT id, node_id, created_at, actor, text FROM progress_log ORDER BY created_at, id"
        )
    )
