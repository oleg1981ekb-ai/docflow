"""Операции над зависимостями между узлами."""

import sqlite3
from typing import Any

from .audit import atomic, get_node, new_id, utc_now, validate_actor, write_audit
from .errors import OperationError, OperationResult
from .node import _is_group


def _would_create_cycle(
    conn: sqlite3.Connection,
    predecessor_id: str,
    successor_id: str,
) -> bool:
    row = conn.execute(
        "WITH RECURSIVE tree(root_id, node_id) AS ("
        "SELECT id, id FROM nodes WHERE node_type = 'stage' "
        "UNION "
        "SELECT tree.root_id, child.id FROM tree "
        "JOIN nodes AS child ON child.parent_id = tree.node_id"
        "), effective_edges(source_id, target_id) AS ("
        "SELECT tree.node_id, dependency.succ_id "
        "FROM dependencies AS dependency "
        "JOIN tree ON tree.root_id = dependency.pred_id "
        "JOIN nodes AS source ON source.id = tree.node_id "
        "WHERE source.node_type = 'stage' "
        "AND NOT EXISTS (SELECT 1 FROM nodes AS child WHERE child.parent_id = source.id)"
        "), reachable(node_id) AS ("
        "SELECT ? "
        "UNION "
        "SELECT edge.target_id FROM effective_edges AS edge "
        "JOIN reachable ON edge.source_id = reachable.node_id"
        ") "
        "SELECT EXISTS ("
        "SELECT 1 FROM reachable "
        "JOIN tree ON tree.node_id = reachable.node_id AND tree.root_id = ? "
        "JOIN nodes AS target ON target.id = reachable.node_id "
        "WHERE target.node_type = 'stage' "
        "AND NOT EXISTS (SELECT 1 FROM nodes AS child WHERE child.parent_id = target.id)"
        ")",
        (successor_id, predecessor_id),
    ).fetchone()
    return bool(row and row[0])


def link_create(
    conn: sqlite3.Connection,
    pred_id: str,
    succ_id: str,
    lag_days: int = 0,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    if not isinstance(lag_days, int):
        raise OperationError("INVALID_LAG", "Лаг должен быть целым числом дней.")
    if pred_id == succ_id:
        raise OperationError("SELF_LINK", "Узел не может зависеть от самого себя.")
    with atomic(conn):
        predecessor = get_node(conn, pred_id)
        successor = get_node(conn, succ_id)
        if predecessor["node_type"] != "stage":
            raise OperationError(
                "INVALID_PREDECESSOR", "Предшественником может быть этап или группа."
            )
        if successor["node_type"] != "stage":
            raise OperationError(
                "INVALID_SUCCESSOR", "Последователем может быть только этап без детей."
            )
        if _is_group(conn, successor):
            raise OperationError("SUCC_MUST_BE_STAGE", "Группа не может быть последователем связи.")
        exists = conn.execute(
            "SELECT 1 FROM dependencies WHERE pred_id = ? AND succ_id = ?",
            (pred_id, succ_id),
        ).fetchone()
        if exists is not None:
            raise OperationError("LINK_EXISTS", "Связь между этими узлами уже существует.")
        if _would_create_cycle(conn, pred_id, succ_id):
            raise OperationError("CYCLE_DETECTED", "Связь создаст цикл.")

        link_id = new_id()
        created_at = utc_now()
        conn.execute(
            "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (link_id, pred_id, succ_id, lag_days, created_at),
        )
        link: dict[str, Any] = {
            "id": link_id,
            "pred_id": pred_id,
            "succ_id": succ_id,
            "lag_days": lag_days,
            "created_at": created_at,
        }
        audit_id = write_audit(
            conn,
            actor=actor,
            action="link.create",
            entity_type="link",
            entity_id=link_id,
            payload=link,
        )
        return OperationResult(entity_id=link_id, audit_id=audit_id)


def link_delete(
    conn: sqlite3.Connection,
    link_id: str,
    *,
    actor: str = "user",
) -> OperationResult:
    validate_actor(actor)
    with atomic(conn):
        cursor = conn.execute(
            "SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies WHERE id = ?",
            (link_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise OperationError("LINK_NOT_FOUND", f"Связь {link_id!r} не найдена.")
        link = dict(zip((column[0] for column in cursor.description or ()), row, strict=True))
        conn.execute("DELETE FROM dependencies WHERE id = ?", (link_id,))
        audit_id = write_audit(
            conn,
            actor=actor,
            action="link.delete",
            entity_type="link",
            entity_id=link_id,
            payload={"old": link},
        )
        return OperationResult(entity_id=link_id, audit_id=audit_id)
