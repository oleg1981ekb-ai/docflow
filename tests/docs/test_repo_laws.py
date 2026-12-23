"""Тесты законов AGENTS.md: изоляция, миграции, бэкапы, аудит, CLI."""

from __future__ import annotations

import ast
import inspect as _inspect
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from typer import Typer

from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations

ROOT: Path = Path(__file__).resolve().parent.parent  # /Users/test/code/docflow
SRC_DOCFLOW: Path = ROOT / "src" / "docflow"
CORE_DIR: Path = SRC_DOCFLOW / "core"

# ---------------------------------------------------------------------------
# Local fixture: db_conn (mirror of tests/operations/conftest.py)
# ---------------------------------------------------------------------------


@pytest.fixture
def db_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = open_db(tmp_path / "operations.db")
    apply_migrations(conn, backup=False)
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 1a. Расчёт сроков только в core: запрет timedelta / calendar вне core
# ---------------------------------------------------------------------------

# Разрешенные нарушения на текущем main (src/ не менять).
# Каждая запись — (путь_относительно_root, номер_строки).
# Добавлено при обнаружении violations on main:
# serializers.py:5 (import timedelta) и :215 (использование).
ALLOWLIST_DATE_VIOLATIONS: set[tuple[str, int]] = {
    ("src/docflow/import_export/serializers.py", 5),
    ("src/docflow/import_export/serializers.py", 215),
}


def _find_date_violations() -> set[tuple[str, int]]:
    """Найти все violation'ы timedelta/calendar в src/docflow (кроме core)."""
    violations: set[tuple[str, int]] = set()
    for path in sorted(SRC_DOCFLOW.rglob("*.py")):
        if CORE_DIR in path.parents:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "datetime":
                for alias in node.names:
                    if alias.name == "timedelta":
                        violations.add((str(path.relative_to(ROOT)), node.lineno))
            if isinstance(node, ast.Name) and node.id == "timedelta":
                violations.add((str(path.relative_to(ROOT)), node.lineno))
            if isinstance(node, ast.Attribute) and node.attr == "timedelta":
                violations.add((str(path.relative_to(ROOT)), node.lineno))
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("calendar")
            ):
                violations.add((str(path.relative_to(ROOT)), node.lineno))
            if isinstance(node, ast.Import) and any(a.name == "calendar" for a in node.names):
                violations.add((str(path.relative_to(ROOT)), node.lineno))
    return violations


def test_1a_no_timedelta_calendar_outside_core() -> None:
    """Проверка: нет импорта timedelta, datetime.timedelta и модуля calendaroutside core."""
    violations = _find_date_violations()
    assert violations.issubset(ALLOWLIST_DATE_VIOLATIONS), (
        f"Unexpected date-engine violations outside core: {violations - ALLOWLIST_DATE_VIOLATIONS}"
    )


# ---------------------------------------------------------------------------
# 1b. Миграции только в src/docflow/db/migrations/
# ---------------------------------------------------------------------------

DDL_PATTERN = r"\b(CREATE|ALTER|DROP)\s+(TABLE|INDEX|TRIGGER|VIEW)\b"


def test_1b_no_ddl_outside_migrations() -> None:
    """Проверка: CREATE/ALTER/DROP (TABLE/INDEX/TRIGGER/VIEW) нетoutside db/migrations."""
    violations: list[tuple[str, int, str]] = []
    for path in sorted(SRC_DOCFLOW.rglob("*.py")):
        if CORE_DIR in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            if re.search(DDL_PATTERN, line, re.IGNORECASE):
                violations.append((str(path.relative_to(ROOT)), i, line.strip()))
    for sql_path in sorted(SRC_DOCFLOW.rglob("*.sql")):
        if "/db/migrations/" in str(sql_path):
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            if re.search(DDL_PATTERN, line, re.IGNORECASE):
                violations.append((str(path.relative_to(ROOT)), i, line.strip()))
    assert not violations, f"Found DDL outside migrations: {violations}"


# ---------------------------------------------------------------------------
# 1c. Резервная копия до миграции
# ---------------------------------------------------------------------------


def test_1c_backup_before_migration_note() -> None:
    """Примечание: существующий тест test_apply_migrations_backs_up_only_when_pending в
    tests/db/test_backup.py проверяет создание бэкапа перед применением миграции.
    Дублировать не нужно — см. dev-нотку."""


# ---------------------------------------------------------------------------
# 1d. Журнал аудита не удаляется
# ---------------------------------------------------------------------------

AUDIT_TABLE: str = "audit_log"


def test_1d_no_audit_deletion_outside_core() -> None:
    """Проверка: в src/docflow (кроме migrations) нет DELETE FROM/DROP TABLE/TRUNCATE audit_log."""
    violations: list[tuple[str, int, str]] = []
    for path in sorted(SRC_DOCFLOW.rglob("*.py")):
        if CORE_DIR in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if re.search(r"\bDELETE\s+FROM\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.append((str(path.relative_to(ROOT)), i, stripped))
            if re.search(r"\bDROP\s+TABLE\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.append((str(path.relative_to(ROOT)), i, stripped))
            if re.search(r"\bTRUNCATE\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.append((str(path.relative_to(ROOT)), i, stripped))
    assert not violations, f"Found audit deletion outside core: {violations}"


def test_1d_audit_count_never_decreases_after_cycle(
    db_conn: sqlite3.Connection,
) -> None:
    """Поведенческий тест: после create → edit → undo число записей аудита не уменьшается.
    Использует локальную фикстуру db_conn (аналог tests/operations/conftest.py)."""
    from docflow.operations import node_create, node_update, undo

    result1 = node_create(
        db_conn,
        name="TestNode",
        node_type="stage",
        number="1",
        start_date="2026-03-01",
        end_date="2026-03-05",
    )
    assert result1.entity_id is not None
    after_create = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    result2 = node_update(db_conn, result1.entity_id, executor="Agent")
    assert result2 is not None

    result3 = undo(db_conn)
    assert result3 is not None
    after_undo = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    assert after_undo >= after_create, (
        f"Audit log decreased: {after_create} → {after_undo} after create/edit/undo"
    )


# ---------------------------------------------------------------------------
# 1e. Чтение команд поддерживают --json
# ---------------------------------------------------------------------------


def _has_json_param(c: object) -> bool:
    """Проверить, что у команды есть параметр --json (через json_mode)."""
    cb = getattr(c, "callback", None)
    if cb is None:
        return False
    sig = _inspect.signature(cb)
    return "json_mode" in sig.parameters


def _gather_all_command_names(app: Typer) -> set[str]:
    """Собрать имена всех зарегистрированных команд из Typer-приложения."""
    names: set[str] = set()

    for c in app.registered_commands:
        if c.callback:
            names.add(c.callback.__name__)

    for grp in app.registered_groups:
        typer_app = getattr(grp, "typer_instance", None)
        if typer_app is None:
            continue
        for c in typer_app.registered_commands:
            if c.callback:
                names.add(f"{grp.name}.{c.callback.__name__}")

    return names


# имена в формате <группа>.<имя функции-обработчика> (не имя команды в CLI,
# где подчёркивание заменено дефисом); команда чтения = выводит данные
# и ничего не меняет в базе
READ_COMMANDS: set[str] = {
    "show",
    "find",
    "due",
    "history",
    "object.list_objects",
    "object.show",
    "link.list",
    "field.list",
}
WRITE_COMMANDS: set[str] = {
    "undo",
    "object.copy",
    "object.add",
    "node.add",
    "node.edit",
    "node.done",
    "node.undone",
    "node.exclude",
    "node.include",
    "node.delete",
    "node.renumber",
    "node.baseline_revise",
    "link.add",
    "link.delete",
    "field.set",
    "field.delete",
    "import.import_json",
    "export.export_json",
    "log.add",
}


def _command_has_json_param(app: Typer, cmd_name: str) -> bool:
    """Найти команду по имени и проверить, что у неё есть параметр --json."""
    grp_name, sep, base_name = cmd_name.partition(".")
    if not sep:
        for c in app.registered_commands:
            if c.callback and c.callback.__name__ == cmd_name:
                return _has_json_param(c)
        return False
    for grp in app.registered_groups:
        if grp.name != grp_name:
            continue
        typer_app = getattr(grp, "typer_instance", None)
        if typer_app is None:
            continue
        for c in typer_app.registered_commands:
            if c.callback and c.callback.__name__ == base_name:
                return _has_json_param(c)
    return False


def test_1e_command_sets_consistency() -> None:
    """Проверка: READ ∪ WRITE == ALL registered commands, каждый READ — с --json."""
    from docflow.cli.main import app as cli_app

    all_cmds = _gather_all_command_names(cli_app)
    assert all_cmds == READ_COMMANDS | WRITE_COMMANDS, (
        f"Command set mismatch: READ|WRITE={READ_COMMANDS | WRITE_COMMANDS}, ALL={all_cmds}"
    )
    assert set() == READ_COMMANDS & WRITE_COMMANDS, "READ and WRITE must be disjoint"

    for cmd_name in READ_COMMANDS:
        assert _command_has_json_param(cli_app, cmd_name), (
            f"READ command '{cmd_name}' missing --json parameter"
        )
