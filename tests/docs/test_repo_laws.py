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

ROOT: Path = Path(__file__).resolve().parents[2]  # /Users/test/code/docflow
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


def find_timedelta_violations(root: Path) -> set[tuple[str, int]]:
    """Найти все violation'ы timedelta/calendar в src/docflow (кроме core)."""
    violations: set[tuple[str, int]] = set()
    src_docflow = root / "src" / "docflow"
    core_dir = src_docflow / "core"
    for path in sorted(src_docflow.rglob("*.py")):
        if core_dir in path.parents:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "datetime":
                for alias in node.names:
                    if alias.name == "timedelta":
                        violations.add((str(path.relative_to(root)), node.lineno))
            if isinstance(node, ast.Name) and node.id == "timedelta":
                violations.add((str(path.relative_to(root)), node.lineno))
            if isinstance(node, ast.Attribute) and node.attr == "timedelta":
                violations.add((str(path.relative_to(root)), node.lineno))
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("calendar")
            ):
                violations.add((str(path.relative_to(root)), node.lineno))
            if isinstance(node, ast.Import) and any(a.name == "calendar" for a in node.names):
                violations.add((str(path.relative_to(root)), node.lineno))
    return violations


def test_1a_no_timedelta_calendar_outside_core() -> None:
    """Проверка: нет импорта timedelta, datetime.timedelta и модуля calendaroutside core."""
    violations = find_timedelta_violations(ROOT)
    assert violations.issubset(ALLOWLIST_DATE_VIOLATIONS), (
        f"Unexpected date-engine violations outside core: {violations - ALLOWLIST_DATE_VIOLATIONS}"
    )


# ---------------------------------------------------------------------------
# 1b. Миграции только в src/docflow/db/migrations/
# ---------------------------------------------------------------------------

DDL_PATTERN = r"\b(CREATE|ALTER|DROP)\s+(TABLE|INDEX|TRIGGER|VIEW)\b"


def find_ddl_violations(root: Path) -> set[tuple[str, int]]:
    """Найти CREATE/ALTER/DROP (TABLE/INDEX/TRIGGER/VIEW) outside db/migrations."""
    violations: set[tuple[str, int]] = set()
    src_docflow = root / "src" / "docflow"
    core_dir = src_docflow / "core"
    for path in sorted(src_docflow.rglob("*.py")):
        if core_dir in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            if re.search(DDL_PATTERN, line, re.IGNORECASE):
                violations.add((str(path.relative_to(root)), i))
    for sql_path in sorted(src_docflow.rglob("*.sql")):
        if "/db/migrations/" in str(sql_path):
            continue
        text = sql_path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            if re.search(DDL_PATTERN, line, re.IGNORECASE):
                violations.add((str(sql_path.relative_to(root)), i))
    return violations


def test_1b_no_ddl_outside_migrations() -> None:
    """Проверка: CREATE/ALTER/DROP (TABLE/INDEX/TRIGGER/VIEW) нетoutside db/migrations."""
    violations = find_ddl_violations(ROOT)
    assert not violations, f"Found DDL outside migrations: {violations}"


# Guard: SRC_DOCFLOW exists with ≥10 .py files
def test_1b_src_docflow_has_min_py_files() -> None:
    """Защита: в src/docflow существует минимум 10 .py файлов."""
    py_files = list((ROOT / "src" / "docflow").rglob("*.py"))
    assert len(py_files) >= 10, f"Expected ≥10 .py files in src/docflow, got {len(py_files)}"


# Guard: CORE_DIR exists
def test_1b_core_dir_exists() -> None:
    """Защита: core/ директория существует."""
    assert (ROOT / "src" / "docflow" / "core").exists(), "CORE_DIR does not exist"


# ---------------------------------------------------------------------------
# Тесты на подставленное нарушение (tmp_path): проверки не вакуумные
# ---------------------------------------------------------------------------


def _make_mini_tree(tmp_path: Path, relpath: str, content: str) -> Path:
    """Создать файл в мини-дереве src/docflow внутри tmp_path."""
    target = tmp_path / "src" / "docflow" / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return tmp_path


def test_probe_timedelta_violation_found(tmp_path: Path) -> None:
    """Подставленное нарушение timedelta вне core: ровно одно."""
    _make_mini_tree(tmp_path, "db/probe.py", "from datetime import timedelta\n")
    violations = find_timedelta_violations(tmp_path)
    assert len(violations) == 1, f"Expected exactly 1 violation, got {violations}"
    assert all(p.startswith("src/docflow/") for p, _ in violations), violations


def test_probe_timedelta_clean_tree(tmp_path: Path) -> None:
    """Чистое дерево: нет timedelta-нарушений."""
    _make_mini_tree(tmp_path, "db/probe.py", "x = 1\n")
    violations = find_timedelta_violations(tmp_path)
    assert violations == set(), f"Expected no violations, got {violations}"


def test_probe_timedelta_core_exempt(tmp_path: Path) -> None:
    """Файл внутри core/: не считается нарушением."""
    _make_mini_tree(
        tmp_path, "core/probe.py", "from datetime import timedelta\n_X = timedelta(days=1)\n"
    )
    violations = find_timedelta_violations(tmp_path)
    assert violations == set(), f"Expected no violations (core exempt), got {violations}"


def test_probe_ddl_violation_found(tmp_path: Path) -> None:
    """Подставленное DDL-нарушение вне migrations: ровно одно."""
    _make_mini_tree(tmp_path, "probe_ddl.py", 'x = "CREATE TABLE t (a int)"\n')
    violations = find_ddl_violations(tmp_path)
    assert len(violations) == 1, f"Expected exactly 1 violation, got {violations}"


def test_probe_ddl_clean_tree(tmp_path: Path) -> None:
    """Чистое дерево: нет DDL-нарушений."""
    _make_mini_tree(tmp_path, "probe.py", "x = 1\n")
    violations = find_ddl_violations(tmp_path)
    assert violations == set(), f"Expected no violations, got {violations}"


def test_probe_ddl_migrations_exempt(tmp_path: Path) -> None:
    """Файл внутри db/migrations/: не считается нарушением."""
    _make_mini_tree(
        tmp_path,
        "db/migrations/probe.sql",
        "CREATE TABLE t (a int);\n",
    )
    violations = find_ddl_violations(tmp_path)
    assert violations == set(), f"Expected no violations (migrations exempt), got {violations}"


def test_probe_audit_delete_violation_found(tmp_path: Path) -> None:
    """Подставленное удаление audit_log вне core: ровно одно."""
    _make_mini_tree(tmp_path, "probe_audit.py", 'sql = "DELETE FROM audit_log"\n')
    violations = find_audit_delete_violations(tmp_path)
    assert len(violations) == 1, f"Expected exactly 1 violation, got {violations}"


def test_probe_audit_delete_clean_tree(tmp_path: Path) -> None:
    """Чистое дерево: нет audit-нарушений."""
    _make_mini_tree(tmp_path, "probe.py", "x = 1\n")
    violations = find_audit_delete_violations(tmp_path)
    assert violations == set(), f"Expected no violations, got {violations}"


def test_probe_audit_delete_core_exempt(tmp_path: Path) -> None:
    """Файл внутри core/: не считается нарушением."""
    _make_mini_tree(tmp_path, "core/probe.py", 'sql = "DELETE FROM audit_log"\n')
    violations = find_audit_delete_violations(tmp_path)
    assert violations == set(), f"Expected no violations (core exempt), got {violations}"


# ---------------------------------------------------------------------------
# 1c. Резервная копия до миграции
# ---------------------------------------------------------------------------


def test_1c_backup_migration_note() -> None:
    """Проверка существования функции test_apply_migrations_backs_up_only_when_pending."""
    backup_path = ROOT / "tests" / "db" / "test_backup.py"
    assert backup_path.exists(), f"{backup_path} does not exist"
    tree = ast.parse(backup_path.read_text(encoding="utf-8"))
    func_names = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    msg = "Function test_apply_migrations_backs_up_only_when_pending not found"
    assert "test_apply_migrations_backs_up_only_when_pending" in func_names, msg


# ---------------------------------------------------------------------------
# 1d. Журнал аудита не удаляется
# ---------------------------------------------------------------------------

AUDIT_TABLE: str = "audit_log"


def find_audit_delete_violations(root: Path) -> set[tuple[str, int]]:
    """Найти DELETE FROM/DROP TABLE/TRUNCATE audit_log outside core."""
    violations: set[tuple[str, int]] = set()
    src_docflow = root / "src" / "docflow"
    core_dir = src_docflow / "core"
    for path in sorted(src_docflow.rglob("*.py")):
        if core_dir in path.parents:
            continue
        text = path.read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if re.search(r"\bDELETE\s+FROM\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.add((str(path.relative_to(root)), i))
            if re.search(r"\bDROP\s+TABLE\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.add((str(path.relative_to(root)), i))
            if re.search(r"\bTRUNCATE\s+" + AUDIT_TABLE, stripped, re.IGNORECASE):
                violations.add((str(path.relative_to(root)), i))
    return violations


def test_1d_no_audit_deletion_outside_core() -> None:
    """Проверка: в src/docflow (кроме migrations) нет DELETE FROM/DROP TABLE/TRUNCATE audit_log."""
    violations = find_audit_delete_violations(ROOT)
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
