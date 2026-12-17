"""Операции над узлами и преобразование этапов в группы."""

import json
import re
import sqlite3
from datetime import date, datetime
from typing import Any

from .audit import atomic, get_node, new_id, utc_now, validate_actor, write_audit
from .errors import GroupPreview, OperationError, OperationResult

NODE_TYPES = frozenset({"stage", "document", "sheet", "decision"})
GROUP_DATE_FIELDS = ("start_date", "end_date", "baseline_start", "baseline_end")
GROUP_CLEAR_FIELDS = (
    *GROUP_DATE_FIELDS,
    "done_date",
    "confirmation",
    "manual_override",
)


def _is_group(conn: sqlite3.Connection, node: dict[str, Any]) -> bool:
    if node["node_type"] != "stage":
        return False
    return (
        conn.execute("SELECT 1 FROM nodes WHERE parent_id = ? LIMIT 1", (node["id"],)).fetchone()
        is not None
    )


def is_group(conn: sqlite3.Connection, node_id: str) -> bool:
    """Вернуть, является ли stage узлом с дочерними строками."""
    return _is_group(conn, get_node(conn, node_id))


def _date_value(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise OperationError(
                "INVALID_DATE",
                f"Поле {field} должно содержать дату в формате ДД.ММ.ГГГГ или ГГГГ-ММ-ДД.",
            ) from exc
    elif re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", value):
        try:
            parsed = datetime.strptime(value, "%d.%m.%Y").date()
        except ValueError as exc:
            raise OperationError(
                "INVALID_DATE",
                f"Поле {field} должно содержать дату в формате ДД.ММ.ГГГГ или ГГГГ-ММ-ДД.",
            ) from exc
    else:
        raise OperationError(
            "INVALID_DATE",
            f"Поле {field} должно содержать дату в формате ДД.ММ.ГГГГ или ГГГГ-ММ-ДД.",
        )
    return parsed.isoformat()


def _validated_dates(start_date: str | None, end_date: str | None) -> tuple[str | None, str | None]:
    start = _date_value(start_date, "start_date")
    end = _date_value(end_date, "end_date")
    if (start is None) != (end is None):
        raise OperationError("DATES_REQUIRED", "Начальную и конечную даты нужно указать вместе.")
    if (
        start is not None
        and end is not None
        and date.fromisoformat(end) < date.fromisoformat(start)
    ):
        raise OperationError(
            "INVALID_DATE_RANGE", "Дата окончания не может быть раньше даты начала."
        )
    return start, end


def _compute_baseline(
    node_type: str,
    has_children: bool,
    start: str | None,
    end: str | None,
    baseline_start: str | None,
    baseline_end: str | None,
) -> tuple[str | None, str | None]:
    if node_type != "stage":
        return baseline_start, baseline_end
    if has_children:
        return None, None
    return (
        baseline_start if baseline_start is not None else start,
        baseline_end if baseline_end is not None else end,
    )


def _audit_history(conn: sqlite3.Connection) -> list[tuple[int, str, dict[str, Any]]]:
    history: list[tuple[int, str, dict[str, Any]]] = []
    for audit_id, action, payload_text in conn.execute(
        "SELECT id, action, payload FROM audit_log ORDER BY id"
    ):
        if not payload_text:
            payload: Any = {}
        else:
            try:
                payload = json.loads(payload_text)
            except json.JSONDecodeError as exc:
                raise OperationError(
                    "INVALID_AUDIT_PAYLOAD", "Запись журнала содержит некорректный JSON."
                ) from exc
        if not isinstance(payload, dict):
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", "Данные аудита должны быть JSON-объектом."
            )
        history.append((int(audit_id), str(action), payload))
    return history


def _historical_sort_orders(
    conn: sqlite3.Connection,
    parent_id: str | None,
) -> list[int]:
    orders: list[int] = []
    cursor = conn.execute(
        "SELECT parent_id, sort_order FROM nodes WHERE parent_id IS ?",
        (parent_id,),
    )
    for row in cursor.fetchall():
        if row[1] is not None:
            orders.append(int(row[1]))

    for _, action, payload in _audit_history(conn):
        allocations: list[dict[str, Any]] = []
        if action == "node.create":
            allocations.append(payload)
        elif action == "node.group_form":
            allocations.append(
                {
                    "parent_id": payload.get("new_child_parent_id"),
                    "number": payload.get("new_child_number"),
                    "sort_order": payload.get("new_child_sort_order"),
                }
            )
        elif action == "node.renumber":
            allocations.append(
                {
                    "parent_id": payload.get("parent_id"),
                    "number": payload.get("new_number"),
                    "sort_order": None,
                }
            )
        elif action == "node.delete":
            snapshot = payload.get("snapshot", {})
            if isinstance(snapshot, dict):
                snapshot_nodes = snapshot.get("nodes", [])
                if isinstance(snapshot_nodes, list):
                    allocations.extend(snapshot_nodes)
        for allocation in allocations:
            if not isinstance(allocation, dict):
                raise OperationError(
                    "INVALID_AUDIT_PAYLOAD",
                    f"Запись {action!r} в журнале содержит некорректные данные нумерации.",
                )
            if allocation.get("parent_id") != parent_id:
                continue
            order = allocation.get("sort_order")
            if isinstance(order, int):
                orders.append(order)
    return orders


def _next_child_index(conn: sqlite3.Connection, parent_id: str) -> int:
    suffixes: list[int] = []
    for _, action, payload in _audit_history(conn):
        allocations: list[tuple[Any, Any]] = []
        if action == "node.create":
            allocations.append((payload.get("parent_id"), payload.get("number")))
        elif action == "node.group_form":
            allocations.append(
                (payload.get("new_child_parent_id"), payload.get("new_child_number"))
            )
        elif action == "node.renumber":
            allocations.append((payload.get("parent_id"), payload.get("new_number")))
        elif action == "node.delete":
            snapshot = payload.get("snapshot", {})
            if isinstance(snapshot, dict) and isinstance(snapshot.get("nodes"), list):
                allocations.extend(
                    (node.get("parent_id"), node.get("number"))
                    for node in snapshot["nodes"]
                    if isinstance(node, dict)
                )
        for allocated_parent_id, number in allocations:
            if (
                allocated_parent_id == parent_id
                and isinstance(number, str)
                and (match := re.search(r"#(\d+)$", number))
            ):
                suffixes.append(int(match.group(1)))
    return max(suffixes, default=0) + 1


def _group_form_to_restore(
    conn: sqlite3.Connection,
    parent_id: str,
) -> tuple[int, dict[str, Any]] | None:
    history = _audit_history(conn)
    undone_ids = {
        payload["undone_audit_id"]
        for _, action, payload in history
        if action == "op.undone" and isinstance(payload.get("undone_audit_id"), int)
    }
    group_forms: list[tuple[int, dict[str, Any]]] = []
    group_unforms: list[int] = []
    for audit_id, action, payload in history:
        if payload.get("parent_id") != parent_id:
            continue
        if action == "node.group_form" and audit_id not in undone_ids:
            cleared = payload.get("cleared")
            if not isinstance(cleared, dict) or any(
                field not in cleared for field in GROUP_DATE_FIELDS
            ):
                raise OperationError(
                    "INVALID_AUDIT_PAYLOAD", "У node.group_form отсутствуют исходные поля."
                )
            group_forms.append((audit_id, cleared))
        elif action == "node.group_unform" and audit_id not in undone_ids:
            group_unforms.append(audit_id)

    active_forms = [
        (audit_id, cleared)
        for audit_id, cleared in group_forms
        if not any(unform_id > audit_id for unform_id in group_unforms)
    ]
    return max(active_forms, key=lambda item: item[0]) if active_forms else None


def _allocate_position(
    conn: sqlite3.Connection,
    parent_id: str | None,
) -> int:
    orders = _historical_sort_orders(conn, parent_id)
    return max(orders, default=-1) + 1


def _link_rows(conn: sqlite3.Connection, query: str, node_id: str) -> list[dict[str, Any]]:
    cursor = conn.execute(query, (node_id,))
    return [
        dict(zip((column[0] for column in cursor.description or ()), row, strict=True))
        for row in cursor
    ]


def node_group_preview(
    conn: sqlite3.Connection,
    parent_id: str,
    *,
    transfer_incoming: str = "move",
) -> GroupPreview:
    """Показать без записи, как leaf-stage станет группой."""
    if transfer_incoming not in {"move", "delete"}:
        raise OperationError(
            "INVALID_TRANSFER_MODE", "transfer_incoming должен быть 'move' или 'delete'."
        )
    parent = get_node(conn, parent_id)
    if parent["node_type"] != "stage" or _is_group(conn, parent):
        raise OperationError(
            "NOT_LEAF_STAGE", "В группу можно преобразовать только этап без детей."
        )
    if parent["done_date"] is not None:
        raise OperationError(
            "DONE_PARENT_CANNOT_BE_GROUP",
            "Исполненный этап нельзя преобразовать в группу.",
        )
    if parent["is_excluded"]:
        raise OperationError(
            "EXCLUDED_PARENT_CANNOT_BE_GROUP",
            "Перед преобразованием исключённый этап нужно вернуть.",
        )

    will_clear = {field: parent[field] for field in GROUP_CLEAR_FIELDS}
    incoming = _link_rows(
        conn,
        "SELECT id, pred_id, succ_id, lag_days FROM dependencies WHERE succ_id = ? ORDER BY id",
        parent_id,
    )
    outgoing = _link_rows(
        conn,
        "SELECT id, pred_id, succ_id, lag_days FROM dependencies WHERE pred_id = ? ORDER BY id",
        parent_id,
    )
    return GroupPreview(
        parent_id=parent_id,
        will_clear=will_clear,
        incoming_links=incoming,
        outgoing_links=outgoing,
        transfer_incoming=transfer_incoming,
    )


def node_create(
    conn: sqlite3.Connection,
    *,
    name: str,
    node_type: str,
    parent_id: str | None = None,
    number: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    executor: str | None = None,
    internal_note: str | None = None,
    actor: str = "user",
    confirm_group: bool = False,
    transfer_incoming: str = "move",
) -> OperationResult:
    validate_actor(actor)
    if node_type not in NODE_TYPES:
        raise OperationError("INVALID_NODE_TYPE", f"Тип узла {node_type!r} не поддерживается.")
    if parent_id is None and number is None:
        raise OperationError("NUMBER_REQUIRED", "Для узла верхнего уровня укажите номер.")
    if parent_id is not None and number is not None:
        raise OperationError(
            "NUMBER_AUTO_FOR_CHILD", "Номер вложенного узла назначается автоматически."
        )
    if not name.strip():
        raise OperationError("EMPTY_NAME", "Название узла не может быть пустым.")
    start, end = _validated_dates(start_date, end_date)
    if node_type == "stage" and (start is None or end is None):
        raise OperationError("DATES_REQUIRED", "Для этапа без детей нужны даты начала и окончания.")

    with atomic(conn):
        parent: dict[str, Any] | None = None
        group_form = False
        if parent_id is not None:
            parent = get_node(conn, parent_id)
            if parent["node_type"] != "stage":
                raise OperationError(
                    "INVALID_PARENT_TYPE",
                    "Дочерние узлы могут быть только у этапа или группы.",
                )
            group_form = not _is_group(conn, parent)
            if group_form:
                if parent["done_date"] is not None:
                    raise OperationError(
                        "DONE_PARENT_CANNOT_BE_GROUP",
                        "Исполненный этап нельзя преобразовать в группу.",
                    )
                if parent["is_excluded"]:
                    raise OperationError(
                        "EXCLUDED_PARENT_CANNOT_BE_GROUP",
                        "Перед преобразованием исключённый этап нужно вернуть.",
                    )
                if not confirm_group:
                    raise OperationError(
                        "GROUP_PREVIEW_REQUIRED",
                        "Перед созданием узла сначала просмотрите преобразование этапа в группу.",
                    )
                if transfer_incoming not in {"move", "delete"}:
                    raise OperationError(
                        "INVALID_TRANSFER_MODE",
                        "transfer_incoming должен быть 'move' или 'delete'.",
                    )

        parent_number = parent["number"] if parent is not None else None
        sort_order = _allocate_position(conn, parent_id)
        if parent_id is None:
            allocated_number = number
        else:
            if not isinstance(parent_number, str):
                raise OperationError(
                    "INVALID_PARENT_NUMBER", "У родителя отсутствует номер для подпункта."
                )
            allocated_number = f"{parent_number}#{_next_child_index(conn, parent_id)}"
        node_id = new_id()
        created_at = utc_now()
        baseline_start, baseline_end = _compute_baseline(
            node_type,
            has_children=False,
            start=start,
            end=end,
            baseline_start=None,
            baseline_end=None,
        )
        node = {
            "id": node_id,
            "parent_id": parent_id,
            "node_type": node_type,
            "number": allocated_number,
            "name": name,
            "sort_order": sort_order,
            "is_excluded": 0,
            "manual_override": 0,
            "executor": executor,
            "internal_note": internal_note,
            "start_date": start,
            "end_date": end,
            "baseline_start": baseline_start,
            "baseline_end": baseline_end,
            "done_date": None,
            "confirmation": None,
            "created_at": created_at,
            "updated_at": created_at,
        }
        conn.execute(
            "INSERT INTO nodes (id, parent_id, node_type, number, name, sort_order, is_excluded, "
            "manual_override, executor, internal_note, start_date, end_date, baseline_start, "
            "baseline_end, done_date, confirmation, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)",
            (
                node_id,
                parent_id,
                node_type,
                allocated_number,
                name,
                sort_order,
                executor,
                internal_note,
                start,
                end,
                node["baseline_start"],
                node["baseline_end"],
                created_at,
                created_at,
            ),
        )

        if not group_form:
            audit_id = write_audit(
                conn,
                actor=actor,
                action="node.create",
                entity_type="node",
                entity_id=node_id,
                payload=node,
            )
            return OperationResult(entity_id=node_id, audit_id=audit_id)

        assert parent is not None
        assert parent_id is not None
        incoming = _link_rows(
            conn,
            "SELECT id, pred_id, succ_id, lag_days, created_at "
            "FROM dependencies WHERE succ_id = ? ORDER BY id",
            parent_id,
        )
        outgoing = _link_rows(
            conn,
            "SELECT id, pred_id, succ_id, lag_days, created_at "
            "FROM dependencies WHERE pred_id = ? ORDER BY id",
            parent_id,
        )
        cleared = {field: parent[field] for field in GROUP_CLEAR_FIELDS}
        conn.execute(
            "UPDATE nodes SET start_date = NULL, end_date = NULL, baseline_start = NULL, "
            "baseline_end = NULL, done_date = NULL, confirmation = NULL, manual_override = 0, "
            "updated_at = ? WHERE id = ?",
            (utc_now(), parent_id),
        )
        moved: list[dict[str, Any]] = []
        deleted: list[dict[str, Any]] = []
        for link in incoming:
            if transfer_incoming == "move":
                conn.execute(
                    "UPDATE dependencies SET succ_id = ? WHERE id = ?",
                    (node_id, link["id"]),
                )
                moved.append(link)
            else:
                conn.execute("DELETE FROM dependencies WHERE id = ?", (link["id"],))
                deleted.append(link)
        payload = {
            "parent_id": parent_id,
            "parent_updated_at": parent["updated_at"],
            "new_child_id": node_id,
            "new_child_parent_id": parent_id,
            "new_child_number": allocated_number,
            "new_child_sort_order": sort_order,
            "new_child": node,
            "cleared": cleared,
            "links_moved": moved,
            "links_deleted": deleted,
            "outgoing_links": outgoing,
            "transfer_incoming": transfer_incoming,
        }
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.group_form",
            entity_type="node",
            entity_id=parent_id,
            payload=payload,
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_update(
    conn: sqlite3.Connection,
    node_id: str,
    *,
    name: str | None = None,
    executor: str | None = None,
    internal_note: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    manual_override: bool | None = None,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    requested = {
        "name": name,
        "executor": executor,
        "internal_note": internal_note,
        "start_date": start_date,
        "end_date": end_date,
    }
    changes: dict[str, Any] = {
        field: value for field, value in requested.items() if value is not None
    }
    if manual_override is not None:
        changes["manual_override"] = int(manual_override)
    if not changes:
        raise OperationError("NO_CHANGES", "Укажите хотя бы одно поле для изменения.")
    if "name" in changes and not str(changes["name"]).strip():
        raise OperationError("EMPTY_NAME", "Название узла не может быть пустым.")

    with atomic(conn):
        node = get_node(conn, node_id)
        if _is_group(conn, node) and {"start_date", "end_date"} & changes.keys():
            raise OperationError("GROUP_HAS_NO_DATES", "У группы не может быть собственных дат.")
        if _is_group(conn, node) and "manual_override" in changes:
            raise OperationError(
                "GROUP_HAS_NO_MANUAL_OVERRIDE", "У группы не может быть фиксации даты."
            )
        old = {field: node[field] for field in changes}
        old["updated_at"] = node["updated_at"]
        updates: dict[str, Any] = dict(changes)
        if "start_date" in changes or "end_date" in changes:
            start = _date_value(changes.get("start_date", node["start_date"]), "start_date")
            end = _date_value(changes.get("end_date", node["end_date"]), "end_date")
            if node["node_type"] == "stage" and (start is None or end is None):
                raise OperationError(
                    "DATES_REQUIRED",
                    "Для этапа без детей нужны даты начала и окончания.",
                )
            if (
                start is not None
                and end is not None
                and date.fromisoformat(end) < date.fromisoformat(start)
            ):
                raise OperationError(
                    "INVALID_DATE_RANGE",
                    "Дата окончания не может быть раньше даты начала.",
                )
            if "start_date" in changes:
                updates["start_date"] = start
            if "end_date" in changes:
                updates["end_date"] = end
        assignments = ", ".join(f"{field} = ?" for field in updates)
        conn.execute(
            f"UPDATE nodes SET {assignments}, updated_at = ? WHERE id = ?",
            (*updates.values(), utc_now(), node_id),
        )
        new_values = {field: updates[field] for field in changes}
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.update",
            entity_type="node",
            entity_id=node_id,
            payload={"old": old, "new": new_values},
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_baseline_revise(
    conn: sqlite3.Connection,
    node_id: str,
    new_start: str,
    new_end: str,
    reason: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    if not reason.strip():
        raise OperationError("REASON_REQUIRED", "Для пересмотра базовых дат укажите причину.")
    start, end = _validated_dates(new_start, new_end)
    if start is None or end is None:
        raise OperationError("DATES_REQUIRED", "Нужны обе базовые даты.")
    with atomic(conn):
        node = get_node(conn, node_id)
        if node["node_type"] != "stage" or _is_group(conn, node):
            raise OperationError(
                "INVALID_NODE_TYPE", "Базовые даты можно пересматривать только у этапа без детей."
            )
        old = {
            "baseline_start": node["baseline_start"],
            "baseline_end": node["baseline_end"],
            "updated_at": node["updated_at"],
        }
        conn.execute(
            "UPDATE nodes SET baseline_start = ?, baseline_end = ?, updated_at = ? WHERE id = ?",
            (start, end, utc_now(), node_id),
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.baseline_revise",
            entity_type="node",
            entity_id=node_id,
            payload={
                "old": old,
                "new": {"baseline_start": start, "baseline_end": end},
                "reason": reason,
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_done(
    conn: sqlite3.Connection,
    node_id: str,
    done_date: str,
    confirmation: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    parsed_done_date = _date_value(done_date, "done_date")
    if parsed_done_date is None or not confirmation.strip():
        raise OperationError(
            "CONFIRMATION_REQUIRED", "Для исполнения укажите дату и подтверждение."
        )
    with atomic(conn):
        node = get_node(conn, node_id)
        if node["node_type"] != "stage" or _is_group(conn, node):
            raise OperationError(
                "INVALID_NODE_TYPE", "Исполненным можно отметить только этап без детей."
            )
        if node["done_date"] is not None:
            raise OperationError("ALREADY_DONE", f"Узел {node_id!r} уже исполнен.")
        if node["is_excluded"]:
            raise OperationError("EXCLUDED_NODE", "Исключённый узел нельзя отметить исполненным.")
        conn.execute(
            "UPDATE nodes SET done_date = ?, confirmation = ?, updated_at = ? WHERE id = ?",
            (parsed_done_date, confirmation, utc_now(), node_id),
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.done",
            entity_type="node",
            entity_id=node_id,
            payload={
                "old": {
                    "done_date": node["done_date"],
                    "confirmation": node["confirmation"],
                    "manual_override": node["manual_override"],
                    "updated_at": node["updated_at"],
                },
                "new": {"done_date": parsed_done_date, "confirmation": confirmation},
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_undone(
    conn: sqlite3.Connection,
    node_id: str,
    reason: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    if not reason.strip():
        raise OperationError("REASON_REQUIRED", "Для разблокировки укажите причину.")
    with atomic(conn):
        node = get_node(conn, node_id)
        if node["done_date"] is None:
            raise OperationError("NOT_DONE", f"Узел {node_id!r} не исполнен.")
        old = {
            "done_date": node["done_date"],
            "confirmation": node["confirmation"],
            "manual_override": node["manual_override"],
            "updated_at": node["updated_at"],
        }
        conn.execute(
            "UPDATE nodes SET done_date = NULL, confirmation = NULL, updated_at = ? WHERE id = ?",
            (utc_now(), node_id),
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.undone",
            entity_type="node",
            entity_id=node_id,
            payload={
                "old": old,
                "new": {"done_date": None, "confirmation": None},
                "reason": reason,
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_exclude(
    conn: sqlite3.Connection,
    node_id: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    with atomic(conn):
        node = get_node(conn, node_id)
        if node["node_type"] != "stage" or _is_group(conn, node):
            raise OperationError("INVALID_NODE_TYPE", "Исключить можно только этап без детей.")
        if node["done_date"] is not None:
            raise OperationError("ALREADY_DONE", "Исполненный этап нельзя исключить.")
        if node["is_excluded"]:
            raise OperationError("ALREADY_EXCLUDED", f"Узел {node_id!r} уже исключён.")
        conn.execute(
            "UPDATE nodes SET is_excluded = 1, updated_at = ? WHERE id = ?", (utc_now(), node_id)
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.exclude",
            entity_type="node",
            entity_id=node_id,
            payload={
                "old": {"is_excluded": 0, "updated_at": node["updated_at"]},
                "new": {"is_excluded": 1},
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_include(
    conn: sqlite3.Connection,
    node_id: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    with atomic(conn):
        node = get_node(conn, node_id)
        if not node["is_excluded"]:
            raise OperationError("NOT_EXCLUDED", f"Узел {node_id!r} не исключён.")
        conn.execute(
            "UPDATE nodes SET is_excluded = 0, updated_at = ? WHERE id = ?", (utc_now(), node_id)
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.include",
            entity_type="node",
            entity_id=node_id,
            payload={
                "old": {"is_excluded": 1, "updated_at": node["updated_at"]},
                "new": {"is_excluded": 0},
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_delete(
    conn: sqlite3.Connection,
    node_id: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    with atomic(conn):
        deleted_root = get_node(conn, node_id)
        cursor = conn.execute(
            "WITH RECURSIVE subtree(id, depth) AS ("
            "SELECT id, 0 FROM nodes WHERE id = ? "
            "UNION ALL SELECT child.id, subtree.depth + 1 FROM nodes AS child "
            "JOIN subtree ON child.parent_id = subtree.id"
            ") SELECT nodes.* FROM nodes JOIN subtree USING (id) "
            "ORDER BY subtree.depth, nodes.sort_order, nodes.id",
            (node_id,),
        )
        nodes = [
            dict(zip((column[0] for column in cursor.description or ()), row, strict=True))
            for row in cursor.fetchall()
        ]
        node_ids = [node["id"] for node in nodes]
        done_ids = [node["id"] for node in nodes if node["done_date"] is not None]
        if done_ids:
            raise OperationError(
                "HAS_DONE_CHILDREN",
                f"Нельзя удалить поддерево с исполненными узлами: {', '.join(done_ids)}.",
            )
        placeholders = ",".join("?" for _ in node_ids)
        links_cursor = conn.execute(
            f"SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies "
            f"WHERE pred_id IN ({placeholders}) OR succ_id IN ({placeholders}) ORDER BY id",
            (*node_ids, *node_ids),
        )
        dependencies = [
            dict(zip((column[0] for column in links_cursor.description or ()), row, strict=True))
            for row in links_cursor.fetchall()
        ]
        progress_cursor = conn.execute(
            f"SELECT id, node_id, created_at, actor, text FROM progress_log "
            f"WHERE node_id IN ({placeholders}) ORDER BY id",
            tuple(node_ids),
        )
        progress_log = [
            dict(zip((column[0] for column in progress_cursor.description or ()), row, strict=True))
            for row in progress_cursor.fetchall()
        ]
        fields_cursor = conn.execute(
            f"SELECT id, node_id, field_name, field_type, value FROM custom_fields "
            f"WHERE node_id IN ({placeholders}) ORDER BY id",
            tuple(node_ids),
        )
        custom_fields = [
            dict(zip((column[0] for column in fields_cursor.description or ()), row, strict=True))
            for row in fields_cursor.fetchall()
        ]
        conn.execute(f"DELETE FROM progress_log WHERE node_id IN ({placeholders})", tuple(node_ids))
        conn.execute(
            f"DELETE FROM custom_fields WHERE node_id IN ({placeholders})", tuple(node_ids)
        )
        conn.execute(
            f"DELETE FROM dependencies WHERE pred_id IN ({placeholders}) "
            f"OR succ_id IN ({placeholders})",
            (*node_ids, *node_ids),
        )

        children: dict[str, list[str]] = {}
        for item in nodes:
            if item["parent_id"] is not None:
                children.setdefault(item["parent_id"], []).append(item["id"])
        postorder: list[str] = []
        stack: list[tuple[str, bool]] = [(node_id, False)]
        visited: set[str] = set()
        while stack:
            current, expanded = stack.pop()
            if expanded:
                postorder.append(current)
                continue
            if current in visited:
                continue
            visited.add(current)
            stack.append((current, True))
            stack.extend((child_id, False) for child_id in children.get(current, []))
        for current in postorder:
            conn.execute("DELETE FROM nodes WHERE id = ?", (current,))

        parent_id = deleted_root["parent_id"]
        group_unform_audit_id: int | None = None
        if (
            parent_id is not None
            and conn.execute(
                "SELECT 1 FROM nodes WHERE parent_id = ? LIMIT 1", (parent_id,)
            ).fetchone()
            is None
        ):
            source = _group_form_to_restore(conn, parent_id)
            if source is None:
                restored = None
                source_group_form_audit_id = None
                restored_values = {field: None for field in GROUP_DATE_FIELDS}
            else:
                source_group_form_audit_id, cleared = source
                restored_values = {field: cleared[field] for field in GROUP_DATE_FIELDS}
                restored = restored_values
            assignments = ", ".join(f"{field} = ?" for field in restored_values)
            conn.execute(
                f"UPDATE nodes SET {assignments}, updated_at = ? WHERE id = ?",
                (*restored_values.values(), utc_now(), parent_id),
            )
            group_unform_audit_id = write_audit(
                conn,
                actor=actor,
                action="node.group_unform",
                entity_type="node",
                entity_id=parent_id,
                payload={
                    "parent_id": parent_id,
                    "restored": restored,
                    "source_group_form_audit_id": source_group_form_audit_id,
                },
            )

        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.delete",
            entity_type="node",
            entity_id=node_id,
            payload={
                "subtree_ids": node_ids,
                "snapshot": {
                    "nodes": nodes,
                    "dependencies": dependencies,
                    "progress_log": progress_log,
                    "custom_fields": custom_fields,
                },
                "post_delete": {
                    "parent_id": parent_id,
                    "group_unform_audit_id": group_unform_audit_id,
                },
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)


def node_renumber(
    conn: sqlite3.Connection,
    node_id: str,
    new_number: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    if not re.fullmatch(r"\d+(?:\.\d+)*(?:#\d+)?", new_number):
        raise OperationError("INVALID_NUMBER", "Номер должен использовать точечную запись или #N.")
    with atomic(conn):
        node = get_node(conn, node_id)
        old_number = node["number"]
        if old_number is None:
            raise OperationError("INVALID_NUMBER", "У узла отсутствует номер для перенумерации.")
        if old_number == new_number:
            raise OperationError("NO_CHANGES", "Узел уже имеет указанный номер.")
        collision = conn.execute(
            "SELECT id FROM nodes WHERE number = ? AND id <> ?",
            (new_number, node_id),
        ).fetchone()
        if collision is not None:
            raise OperationError("NUMBER_IN_USE", f"Номер {new_number!r} уже занят.")

        conn.execute(
            "UPDATE nodes SET number = ?, updated_at = ? WHERE id = ?",
            (new_number, utc_now(), node_id),
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="node.renumber",
            entity_type="node",
            entity_id=node_id,
            payload={
                "parent_id": node["parent_id"],
                "old_number": old_number,
                "new_number": new_number,
                "old": {node_id: old_number},
                "new": {node_id: new_number},
            },
        )
        return OperationResult(entity_id=node_id, audit_id=audit_id)
