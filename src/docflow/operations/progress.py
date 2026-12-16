"""Операции над журналом хода выполнения."""

import sqlite3

from .audit import atomic, get_node, new_id, utc_now, validate_actor, write_audit
from .errors import OperationError, OperationResult
from .node import _is_group


def progress_add(
    conn: sqlite3.Connection,
    node_id: str,
    text: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    if not text.strip():
        raise OperationError("EMPTY_TEXT", "Текст записи о ходе выполнения не может быть пустым.")
    with atomic(conn):
        node = get_node(conn, node_id)
        if node["node_type"] != "stage" or _is_group(conn, node):
            raise OperationError(
                "INVALID_NODE_TYPE", "Ход выполнения можно записать только для этапа без детей."
            )
        progress_id = new_id()
        created_at = utc_now()
        conn.execute(
            "INSERT INTO progress_log (id, node_id, created_at, actor, text) "
            "VALUES (?, ?, ?, ?, ?)",
            (progress_id, node_id, created_at, actor, text),
        )
        audit_id = write_audit(
            conn,
            actor=actor,
            action="progress.added",
            entity_type="progress",
            entity_id=progress_id,
            payload={
                "id": progress_id,
                "node_id": node_id,
                "created_at": created_at,
                "actor": actor,
                "text": text,
            },
        )
        return OperationResult(entity_id=progress_id, audit_id=audit_id)
