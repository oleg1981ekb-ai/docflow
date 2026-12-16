"""Запись аудита и общие примитивы операций."""

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from .errors import OperationError


@contextmanager
def atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """Выполнить операцию атомарно, используя savepoint при внешней транзакции."""
    savepoint = f"docflow_{uuid.uuid4().hex}"
    nested = conn.in_transaction
    if nested:
        conn.execute(f"SAVEPOINT {savepoint}")
    else:
        conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        if nested:
            conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
            conn.execute(f"RELEASE SAVEPOINT {savepoint}")
        else:
            conn.rollback()
        raise
    else:
        if nested:
            conn.execute(f"RELEASE SAVEPOINT {savepoint}")
        else:
            conn.commit()


def new_id() -> str:
    """Сгенерировать идентификатор сущности."""
    return str(uuid.uuid4())


def utc_now() -> str:
    """Вернуть UTC-время в формате ISO 8601."""
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def validate_actor(actor: str) -> None:
    if not isinstance(actor, str) or not actor.strip():
        raise OperationError("INVALID_ACTOR", "Укажите непустое имя исполнителя.")


def write_audit(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    payload: dict[str, Any],
) -> int:
    """Добавить append-only запись аудита внутри текущей транзакции."""
    cursor = conn.execute(
        "INSERT INTO audit_log (created_at, actor, action, entity_type, entity_id, payload) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            utc_now(),
            actor,
            action,
            entity_type,
            entity_id,
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
        ),
    )
    if cursor.lastrowid is None:
        raise RuntimeError("SQLite did not return an audit row ID.")
    return cursor.lastrowid


def row_dict(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    return dict(zip((column[0] for column in cursor.description or ()), row, strict=True))


def get_node(conn: sqlite3.Connection, node_id: str) -> dict[str, Any]:
    cursor = conn.execute("SELECT * FROM nodes WHERE id = ?", (node_id,))
    row = cursor.fetchone()
    if row is None:
        raise OperationError("NODE_NOT_FOUND", f"Узел {node_id!r} не найден.")
    return row_dict(cursor, row)
