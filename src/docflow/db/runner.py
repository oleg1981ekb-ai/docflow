"""Загрузка и атомарное применение прямых миграций SQLite."""

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from docflow.db.backup import create_backup as make_backup

_MIGRATION_NAME = re.compile(r"(?P<version>\d{3})_(?P<name>[a-z0-9]+(?:_[a-z0-9]+)*)\.sql\Z")
_SQL_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_TRANSACTION_STATEMENT = re.compile(r"^(?:BEGIN|COMMIT|ROLLBACK)\b", re.IGNORECASE)
_USER_VERSION_STATEMENT = re.compile(r"^PRAGMA\s+user_version\b", re.IGNORECASE)


class MigrationError(RuntimeError):
    """Ошибка обнаружения или применения миграции."""


class MigrationFormatError(MigrationError):
    """Нарушен формат файла миграции."""


class SchemaVersionTooNew(MigrationError):
    """Версия базы новее доступных миграций."""


@dataclass(frozen=True)
class Migration:
    """Описание SQL-миграции."""

    version: int
    path: Path
    name: str


@dataclass(frozen=True)
class MigrationResult:
    """Результат применения миграций."""

    applied: list[Migration]
    skipped: int
    backup_path: Path | None


def migrations_dir() -> Path:
    """Вернуть каталог миграций пакета."""
    return Path(__file__).parent / "migrations"


def load_migrations(dir_: Path | None = None) -> list[Migration]:
    """Загрузить и проверить упорядоченные миграции из каталога."""
    directory = dir_ if dir_ is not None else migrations_dir()
    if not directory.is_dir():
        raise FileNotFoundError(f"Каталог миграций не найден: {directory}")

    migrations: list[Migration] = []
    seen_versions: set[int] = set()
    for path in sorted(directory.glob("*.sql")):
        match = _MIGRATION_NAME.fullmatch(path.name)
        if match is None:
            raise MigrationFormatError(f"Недопустимое имя файла миграции: {path.name}")
        version = int(match.group("version"))
        if version in seen_versions:
            raise MigrationFormatError(f"Повторяется версия миграции: {version}")
        seen_versions.add(version)
        migrations.append(Migration(version=version, path=path, name=match.group("name")))

    expected_versions = list(range(1, len(migrations) + 1))
    actual_versions = [migration.version for migration in migrations]
    if actual_versions != expected_versions:
        raise MigrationFormatError(f"Версии миграций должны идти подряд с 001: {actual_versions}")
    return migrations


def current_version(conn: sqlite3.Connection) -> int:
    """Прочитать версию схемы из PRAGMA user_version."""
    row = conn.execute("PRAGMA user_version").fetchone()
    if row is None:
        raise MigrationError("SQLite не вернул PRAGMA user_version")
    return int(row[0])


def _without_comments(statement: str) -> str:
    return _SQL_COMMENTS.sub("", statement).strip()


def _split_statements(script: str, path: Path) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    for char in script:
        buffer.append(char)
        if char == ";":
            candidate = "".join(buffer)
            if sqlite3.complete_statement(candidate):
                if _without_comments(candidate):
                    statements.append(candidate.strip())
                buffer.clear()

    remainder = "".join(buffer)
    if _without_comments(remainder):
        if not sqlite3.complete_statement(remainder):
            raise MigrationFormatError(f"Незавершённый SQL-оператор: {path.name}")
        statements.append(remainder.strip())

    for statement in statements:
        normalized = _without_comments(statement)
        if _TRANSACTION_STATEMENT.match(normalized):
            raise MigrationFormatError(f"Транзакции должны управляться runner, файл: {path.name}")
        if _USER_VERSION_STATEMENT.match(normalized):
            raise MigrationFormatError(
                f"PRAGMA user_version должен управляться runner, файл: {path.name}"
            )
    return statements


def apply_migrations(
    conn: sqlite3.Connection,
    *,
    backup: bool = True,
    dir_: Path | None = None,
) -> MigrationResult:
    """Атомарно применить все ожидающие forward-only миграции."""
    if conn.in_transaction:
        raise MigrationError("Нельзя применять миграции внутри открытой транзакции")

    migrations = load_migrations(dir_)
    version = current_version(conn)
    max_version = migrations[-1].version if migrations else 0
    if version > max_version:
        raise SchemaVersionTooNew(
            f"Версия схемы {version} новее доступных миграций ({max_version})"
        )

    pending = [migration for migration in migrations if migration.version > version]
    skipped = len(migrations) - len(pending)
    if not pending:
        return MigrationResult(applied=[], skipped=skipped, backup_path=None)

    backup_path = make_backup(conn) if backup else None
    applied: list[Migration] = []
    for migration in pending:
        if migration.version != version + 1:
            raise MigrationError(
                f"Ожидалась миграция {version + 1:03d}, получена {migration.version:03d}"
            )
        script = migration.path.read_text(encoding="utf-8")
        statements = _split_statements(script, migration.path)
        if not statements:
            raise MigrationFormatError(f"Пустая миграция: {migration.path.name}")

        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {migration.version}")
            conn.commit()
        finally:
            if conn.in_transaction:
                conn.rollback()

        applied.append(migration)
        version = migration.version

    return MigrationResult(
        applied=applied,
        skipped=skipped,
        backup_path=backup_path,
    )
