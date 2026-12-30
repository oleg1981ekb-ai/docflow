"""Тесты export и export-json (TASK 6.1a)."""

import json
from pathlib import Path

from openpyxl import load_workbook  # type: ignore[import-untyped]
from typer.testing import CliRunner, Result

import docflow.db.connection as dbc
from docflow.cli.main import app
from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations
from docflow.operations.node import node_create


def _setup_db(tmp_path: Path) -> Path:
    """Создать базу с двумя объектами и вложенным этапом."""
    db_path = tmp_path / "test.db"
    conn = open_db(db_path)
    apply_migrations(conn, backup=False)

    root5 = node_create(
        conn,
        name="Объект 5",
        node_type="stage",
        number="5",
        start_date="2026-01-01",
        end_date="2026-01-10",
        actor="user",
    )
    assert root5.entity_id is not None
    node_create(
        conn,
        name="Этап 5.1",
        node_type="stage",
        parent_id=root5.entity_id,
        executor="Alice",
        start_date="2026-01-02",
        end_date="2026-01-05",
        actor="user",
        confirm_group=True,
    )
    node_create(
        conn,
        name="Объект 6",
        node_type="stage",
        number="6",
        start_date="2026-02-01",
        end_date="2026-02-10",
        actor="user",
    )
    conn.close()
    return db_path


def _child_number(db_path: Path) -> str:
    """Возвращённый auto-номер вложенного узла."""
    conn = open_db(db_path)
    row = conn.execute("SELECT number FROM nodes WHERE parent_id IS NOT NULL").fetchone()
    conn.close()
    assert row is not None
    return str(row[0])


def _invoke(args: list[str], db_path: Path) -> Result:
    """Запустить CLI с подменённым default_db_path."""
    original = dbc.default_db_path
    dbc.default_db_path = lambda: db_path
    try:
        runner = CliRunner()
        return runner.invoke(app, args)
    finally:
        dbc.default_db_path = original


def test_export_object_creates_xlsx(tmp_path: Path) -> None:
    """1) --object по номеру создаёт xlsx, в A1 имя объекта."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    result = _invoke(["export", "--object", "5", "--out", str(out)], db_path)
    assert result.exit_code == 0, result.output
    assert out.exists()
    wb = load_workbook(out)
    ws = wb.active
    assert ws["A1"].value is not None
    assert "Объект 5" in str(ws["A1"].value)


def test_export_all_title_creates_xlsx(tmp_path: Path) -> None:
    """2) --all --title создаёт xlsx с обоими объектами."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    result = _invoke(
        ["export", "--all", "--title", "Сводный отчёт", "--out", str(out)],
        db_path,
    )
    assert result.exit_code == 0, result.output
    assert out.exists()
    wb = load_workbook(out)
    ws = wb.active
    names = [str(cell.value) for row in ws.iter_rows(min_col=2, max_col=2) for cell in row]
    assert any("Объект 5" in name for name in names), names
    assert any("Объект 6" in name for name in names), names


def test_export_object_with_all_fails(tmp_path: Path) -> None:
    """3a) --object вместе с --all → код 2, файла нет."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    result = _invoke(["export", "--object", "5", "--all", "--out", str(out)], db_path)
    assert result.exit_code == 2
    assert not out.exists()


def test_export_without_object_or_all_fails(tmp_path: Path) -> None:
    """3b) без --object и --all → код 2, файла нет."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    result = _invoke(["export", "--out", str(out)], db_path)
    assert result.exit_code == 2
    assert not out.exists()


def test_export_title_with_object_fails(tmp_path: Path) -> None:
    """4) --title с --object → код 2."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    result = _invoke(["export", "--object", "5", "--title", "X", "--out", str(out)], db_path)
    assert result.exit_code == 2
    assert not out.exists()


def test_export_non_root_or_unknown_number_fails(tmp_path: Path) -> None:
    """5) номер не корня и неизвестный номер → код 3, файла нет."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "report.xlsx"
    child_num = _child_number(db_path)
    result = _invoke(["export", "--object", child_num, "--out", str(out)], db_path)
    assert result.exit_code == 3, f"Expected code 3, got {result.exit_code}: {result.output}"
    assert not out.exists()

    result = _invoke(["export", "--object", "999", "--out", str(out)], db_path)
    assert result.exit_code == 3
    assert not out.exists()


def test_export_json_object_subtree(tmp_path: Path) -> None:
    """6) export-json --object по номеру выгружает нужное поддерево."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "pack.json"
    result = _invoke(["export-json", "--object", "5", str(out)], db_path)
    assert result.exit_code == 0, result.output
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    names = [node["name"] for node in data["nodes"]]
    assert "Объект 5" in names
    assert "Этап 5.1" in names
    assert "Объект 6" not in names


def test_export_json_accepts_non_root_number(tmp_path: Path) -> None:
    """6b) export-json --object принимает номер вложенного узла (любой узел)."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "pack.json"
    child_num = _child_number(db_path)
    result = _invoke(["export-json", "--object", child_num, str(out)], db_path)
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text(encoding="utf-8"))
    names = [node["name"] for node in data["nodes"]]
    assert names == ["Этап 5.1"]


def test_legacy_export_export_json_fails(tmp_path: Path) -> None:
    """7) «export export-json x.json» завершается ошибкой, x.json не создан."""
    db_path = _setup_db(tmp_path)
    out = tmp_path / "x.json"
    result = _invoke(["export", "export-json", str(out)], db_path)
    assert result.exit_code != 0
    assert not out.exists()
