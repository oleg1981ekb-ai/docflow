"""Отмена последнего поддерживаемого логического действия."""

import json
import sqlite3
from typing import Any

from .audit import atomic, validate_actor, write_audit
from .errors import OperationError, OperationResult

NODE_COLUMNS = (
    "id",
    "parent_id",
    "node_type",
    "number",
    "name",
    "sort_order",
    "is_excluded",
    "manual_override",
    "executor",
    "internal_note",
    "start_date",
    "end_date",
    "baseline_start",
    "baseline_end",
    "done_date",
    "confirmation",
    "created_at",
    "updated_at",
)
DEPENDENCY_COLUMNS = ("id", "pred_id", "succ_id", "lag_days", "created_at")
PROGRESS_COLUMNS = ("id", "node_id", "created_at", "actor", "text")
CUSTOM_FIELD_COLUMNS = ("id", "node_id", "field_name", "field_type", "value")


def _payload(text: str | None) -> dict[str, Any]:
    if not text:
        return {}
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OperationError(
            "INVALID_AUDIT_PAYLOAD", "Запись журнала содержит некорректный JSON."
        ) from exc
    if not isinstance(value, dict):
        raise OperationError("INVALID_AUDIT_PAYLOAD", "Данные аудита должны быть JSON-объектом.")
    return value


def _audit_target(conn: sqlite3.Connection) -> tuple[int, str, str | None, dict[str, Any]]:
    entries = conn.execute(
        "SELECT id, action, entity_type, entity_id, payload FROM audit_log ORDER BY id DESC"
    ).fetchall()
    undone: set[int] = set()
    decoded = [(row, _payload(row[4])) for row in entries]
    for row, payload in decoded:
        if row[1] == "op.undone":
            target_id = payload.get("undone_audit_id")
            if isinstance(target_id, int):
                undone.add(target_id)
    for row, payload in decoded:
        audit_id, action, _, entity_id, _ = row
        if action != "op.undone" and audit_id not in undone:
            return int(audit_id), str(action), entity_id, payload
    raise OperationError("NOTHING_TO_UNDO", "Нет операции для отмены.")


def _update_node_fields(
    conn: sqlite3.Connection,
    node_id: str,
    values: dict[str, Any],
) -> None:
    allowed = {
        "updated_at",
        "name",
        "executor",
        "internal_note",
        "start_date",
        "end_date",
        "baseline_start",
        "baseline_end",
        "done_date",
        "confirmation",
        "is_excluded",
        "manual_override",
        "number",
    }
    updates = {key: value for key, value in values.items() if key in allowed}
    if not updates:
        return
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(
        f"UPDATE nodes SET {assignments} WHERE id = ?",
        (*updates.values(), node_id),
    )


def _insert_link(conn: sqlite3.Connection, link: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (link["id"], link["pred_id"], link["succ_id"], link["lag_days"], link["created_at"]),
    )


def _insert_snapshot_row(
    conn: sqlite3.Connection,
    table: str,
    columns: tuple[str, ...],
    row: dict[str, Any],
) -> None:
    if set(row) != set(columns):
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", f"Снимок {table} имеет некорректную структуру."
        )
    names = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({placeholders})",
        tuple(row[column] for column in columns),
    )


def _restore_deleted_subtree(conn: sqlite3.Connection, payload: dict[str, Any]) -> None:
    snapshot = payload.get("snapshot")
    if not isinstance(snapshot, dict):
        raise OperationError("INVALID_AUDIT_SNAPSHOT", "В node.delete отсутствует snapshot.")
    if set(snapshot) != {"nodes", "dependencies", "progress_log", "custom_fields"}:
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "Snapshot node.delete имеет некорректную структуру."
        )
    nodes = snapshot.get("nodes")
    dependencies = snapshot.get("dependencies")
    progress_log = snapshot.get("progress_log")
    custom_fields = snapshot.get("custom_fields")
    subtree_ids = payload.get("subtree_ids")
    if (
        not isinstance(nodes, list)
        or not isinstance(dependencies, list)
        or not isinstance(progress_log, list)
        or not isinstance(custom_fields, list)
    ):
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "Коллекции snapshot node.delete должны быть списками."
        )
    if not isinstance(subtree_ids, list) or not nodes:
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "В node.delete отсутствуют идентификаторы поддерева."
        )
    if not all(isinstance(node, dict) for node in nodes):
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "Строка узла в snapshot должна быть объектом."
        )
    if subtree_ids != [node.get("id") for node in nodes]:
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "subtree_ids не совпадает с упорядоченным snapshot узлов."
        )

    pending = list(nodes)
    pending_ids = {
        row.get("id") for row in pending if isinstance(row, dict) and isinstance(row.get("id"), str)
    }
    if len(pending_ids) != len(pending):
        raise OperationError(
            "INVALID_AUDIT_SNAPSHOT", "Snapshot узлов содержит некорректные идентификаторы."
        )
    while pending:
        ready = [
            row
            for row in pending
            if row.get("parent_id") is None or row.get("parent_id") not in pending_ids
        ]
        if not ready:
            raise OperationError(
                "INVALID_AUDIT_SNAPSHOT", "Snapshot узлов содержит цикл parent_id."
            )
        for row in ready:
            if not isinstance(row, dict):
                raise OperationError(
                    "INVALID_AUDIT_SNAPSHOT", "Строка узла в snapshot должна быть объектом."
                )
            _insert_snapshot_row(conn, "nodes", NODE_COLUMNS, row)
            pending.remove(row)
            pending_ids.remove(row["id"])

    for row in dependencies:
        if not isinstance(row, dict):
            raise OperationError(
                "INVALID_AUDIT_SNAPSHOT", "Строка связи в snapshot должна быть объектом."
            )
        _insert_snapshot_row(conn, "dependencies", DEPENDENCY_COLUMNS, row)
    for row in progress_log:
        if not isinstance(row, dict):
            raise OperationError(
                "INVALID_AUDIT_SNAPSHOT", "Строка progress_log в snapshot должна быть объектом."
            )
        _insert_snapshot_row(conn, "progress_log", PROGRESS_COLUMNS, row)
    for row in custom_fields:
        if not isinstance(row, dict):
            raise OperationError(
                "INVALID_AUDIT_SNAPSHOT", "Строка custom_fields в snapshot должна быть объектом."
            )
        _insert_snapshot_row(conn, "custom_fields", CUSTOM_FIELD_COLUMNS, row)


def _apply_inverse(
    conn: sqlite3.Connection,
    action: str,
    entity_id: str | None,
    payload: dict[str, Any],
) -> None:
    if action == "node.create":
        if entity_id is None:
            raise OperationError("INVALID_AUDIT_PAYLOAD", "У node.create отсутствует entity_id.")
        if conn.execute("SELECT 1 FROM nodes WHERE parent_id = ? LIMIT 1", (entity_id,)).fetchone():
            raise OperationError(
                "CANNOT_UNDO_HAS_CHILDREN", "У созданного узла остались дочерние узлы."
            )
        if conn.execute(
            "SELECT 1 FROM dependencies WHERE pred_id = ? OR succ_id = ? LIMIT 1",
            (entity_id, entity_id),
        ).fetchone():
            raise OperationError(
                "CANNOT_UNDO_HAS_DEPENDENCIES",
                "Созданный узел всё ещё участвует в связях.",
            )
        conn.execute("DELETE FROM nodes WHERE id = ?", (entity_id,))
        return

    if action in {"node.update", "node.baseline_revise", "node.done", "node.undone"}:
        if entity_id is None:
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", f"У действия {action} отсутствует entity_id."
            )
        old_values = payload.get("old")
        if not isinstance(old_values, dict):
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", f"У действия {action} отсутствуют старые значения."
            )
        _update_node_fields(conn, entity_id, old_values)
        return

    if action in {"node.exclude", "node.include"}:
        if entity_id is None:
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", f"У действия {action} отсутствует entity_id."
            )
        old_values = payload.get("old")
        if not isinstance(old_values, dict):
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", f"У действия {action} отсутствуют старые значения."
            )
        _update_node_fields(conn, entity_id, old_values)
        return

    if action == "node.group_form":
        parent_id = payload.get("parent_id")
        child_id = payload.get("new_child_id")
        cleared = payload.get("cleared")
        if (
            not isinstance(parent_id, str)
            or not isinstance(child_id, str)
            or not isinstance(cleared, dict)
        ):
            raise OperationError("INVALID_AUDIT_PAYLOAD", "Payload node.group_form неполон.")
        if conn.execute("SELECT 1 FROM nodes WHERE parent_id = ? LIMIT 1", (child_id,)).fetchone():
            raise OperationError(
                "CANNOT_UNDO_HAS_CHILDREN", "У преобразованного дочернего узла остались дети."
            )
        parent_values = dict(cleared)
        parent_values["updated_at"] = payload.get("parent_updated_at")
        assignments = ", ".join(f"{field} = ?" for field in parent_values)
        conn.execute(
            f"UPDATE nodes SET {assignments} WHERE id = ?",
            (*parent_values.values(), parent_id),
        )
        for link in payload.get("links_moved", []):
            conn.execute(
                "UPDATE dependencies SET succ_id = ? WHERE id = ?",
                (parent_id, link["id"]),
            )
        for link in payload.get("links_deleted", []):
            _insert_link(conn, link)
        conn.execute("DELETE FROM nodes WHERE id = ?", (child_id,))
        return

    if action == "node.renumber":
        old_numbers = payload.get("old")
        if not isinstance(old_numbers, dict) or not old_numbers:
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", "У node.renumber отсутствует карта номеров."
            )
        for target_id, number in old_numbers.items():
            _update_node_fields(conn, target_id, {"number": number})
        return

    if action == "link.create":
        link_id = payload.get("id", entity_id)
        if not isinstance(link_id, str):
            raise OperationError("INVALID_AUDIT_PAYLOAD", "У link.create отсутствует entity_id.")
        conn.execute("DELETE FROM dependencies WHERE id = ?", (link_id,))
        return

    if action == "link.delete":
        link = payload.get("old")
        if not isinstance(link, dict):
            link = payload.get("link")
        if not isinstance(link, dict):
            raise OperationError("INVALID_AUDIT_PAYLOAD", "У link.delete отсутствует снимок связи.")
        _insert_link(conn, link)
        return

    if action == "progress.added":
        progress_id = payload.get("id", entity_id)
        if not isinstance(progress_id, str):
            raise OperationError("INVALID_AUDIT_PAYLOAD", "У progress.added отсутствует entity_id.")
        conn.execute("DELETE FROM progress_log WHERE id = ?", (progress_id,))
        return

    if action == "node.delete":
        _restore_deleted_subtree(conn, payload)
        post_delete = payload.get("post_delete")
        if post_delete is not None:
            if not isinstance(post_delete, dict):
                raise OperationError(
                    "INVALID_AUDIT_PAYLOAD", "post_delete node.delete должен быть объектом."
                )
            group_unform_audit_id = post_delete.get("group_unform_audit_id")
            parent_id = post_delete.get("parent_id")
            if group_unform_audit_id is not None:
                if not isinstance(group_unform_audit_id, int) or not isinstance(parent_id, str):
                    raise OperationError(
                        "INVALID_AUDIT_PAYLOAD", "post_delete node.delete имеет неверные ссылки."
                    )
                group_unform = conn.execute(
                    "SELECT action, entity_id FROM audit_log WHERE id = ?",
                    (group_unform_audit_id,),
                ).fetchone()
                if group_unform != ("node.group_unform", parent_id):
                    raise OperationError(
                        "INVALID_AUDIT_PAYLOAD", "Связанная запись node.group_unform не найдена."
                    )
                cursor = conn.execute(
                    "UPDATE nodes SET start_date = NULL, end_date = NULL, "
                    "baseline_start = NULL, baseline_end = NULL WHERE id = ?",
                    (parent_id,),
                )
                if cursor.rowcount != 1:
                    raise OperationError(
                        "INVALID_AUDIT_PAYLOAD", "Родитель node.delete отсутствует при undo."
                    )
        return

    if action == "node.recalc":
        changes = payload.get("changes")
        if not isinstance(changes, list):
            raise OperationError(
                "INVALID_AUDIT_PAYLOAD", "У node.recalc отсутствует список changes."
            )
        for change in changes:
            if (
                not isinstance(change, dict)
                or not isinstance(change.get("node_id"), str)
                or "old_start" not in change
                or "old_end" not in change
            ):
                raise OperationError(
                    "INVALID_AUDIT_PAYLOAD",
                    "Запись node.recalc содержит некорректное изменение.",
                )
            cursor = conn.execute(
                "UPDATE nodes SET start_date = ?, end_date = ? WHERE id = ?",
                (change["old_start"], change["old_end"], change["node_id"]),
            )
            if cursor.rowcount != 1:
                raise OperationError(
                    "NODE_NOT_FOUND", f"Узел {change['node_id']!r} не найден при undo."
                )
        return

    raise OperationError("UNDO_NOT_SUPPORTED", f"Отмена действия {action!r} не поддерживается.")


def undo(conn: sqlite3.Connection, *, actor: str = "user") -> OperationResult:
    validate_actor(actor)
    with atomic(conn):
        target_id, action, entity_id, payload = _audit_target(conn)
        _apply_inverse(conn, action, entity_id, payload)
        post_delete = payload.get("post_delete")
        if action == "node.delete" and isinstance(post_delete, dict):
            group_unform_audit_id = post_delete.get("group_unform_audit_id")
            parent_id = post_delete.get("parent_id")
            if group_unform_audit_id is not None:
                write_audit(
                    conn,
                    actor=actor,
                    action="op.undone",
                    entity_type="audit",
                    entity_id=parent_id,
                    payload={
                        "undone_audit_id": group_unform_audit_id,
                        "action": "node.group_unform",
                    },
                )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="op.undone",
            entity_type="audit",
            entity_id=entity_id,
            payload={"undone_audit_id": target_id, "action": action},
        )
        return OperationResult(entity_id=entity_id, audit_id=audit_id)
