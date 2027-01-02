"""Tests for init --template and exporting from the saved XLSX template."""

import json
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook  # type: ignore[import-untyped]
from openpyxl.styles import Font  # type: ignore[import-untyped]
from typer.testing import CliRunner

import docflow.db.connection as dbc
from docflow.cli.main import app
from docflow.db.backup import list_backups
from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations, current_version, load_migrations
from docflow.operations.node import node_create


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    db_path = tmp_path / "app" / "docflow.db"
    monkeypatch.setattr(dbc, "default_db_path", lambda: db_path)
    return db_path, db_path.with_name("template.xlsx")


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _make_template(path: Path, title: str = "Template title") -> None:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Template"
    worksheet["A1"] = title
    worksheet["B2"] = "Custom column header"
    worksheet["B2"].font = Font(bold=True, color="FFFF0000")
    worksheet["D3"] = "=TODAY()"
    worksheet["A4"] = "TEMPLATE BODY"
    worksheet.column_dimensions["B"].width = 47
    worksheet.column_dimensions["C"].hidden = True
    worksheet.row_dimensions[20].hidden = True
    workbook.create_sheet("Unused template sheet")
    workbook.save(path)


def _seed_object(db_path: Path) -> None:
    conn = open_db(db_path)
    try:
        node_create(
            conn,
            name="Test object",
            node_type="stage",
            number="1",
            start_date="2027-01-01",
            end_date="2027-01-10",
            actor="user",
        )
    finally:
        conn.close()


def test_init_creates_database_schema_without_nodes_and_copies_template(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    db_path, saved_template = paths
    source = tmp_path / "source.xlsx"
    _make_template(source)

    result = runner.invoke(app, ["init", "--template", str(source)])

    assert result.exit_code == 0, result.output
    assert saved_template.read_bytes() == source.read_bytes()
    conn = open_db(db_path)
    try:
        assert current_version(conn) == len(load_migrations())
        assert conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0] == 0
    finally:
        conn.close()
    assert len(list_backups(db_path.parent / "backups")) == 1


def test_init_missing_template_preserves_existing_saved_template(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    _db_path, saved_template = paths
    saved_template.parent.mkdir(parents=True)
    saved_template.write_bytes(b"existing template")

    result = runner.invoke(
        app,
        ["init", "--template", str(tmp_path / "missing.xlsx")],
    )

    assert result.exit_code == 2
    assert "INVALID_ARGUMENT" in result.output
    assert saved_template.read_bytes() == b"existing template"


def test_init_invalid_xlsx_does_not_create_saved_template(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    _db_path, saved_template = paths
    invalid = tmp_path / "invalid.xlsx"
    invalid.write_bytes(b"not an xlsx file")

    result = runner.invoke(app, ["init", "--template", str(invalid)])

    assert result.exit_code == 2
    assert "INVALID_ARGUMENT" in result.output
    assert not saved_template.exists()


def test_init_rejects_non_xlsx_extension(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    _db_path, saved_template = paths
    source = tmp_path / "valid.xlsx"
    wrong_extension = tmp_path / "template.xls"
    _make_template(source)
    wrong_extension.write_bytes(source.read_bytes())

    result = runner.invoke(
        app,
        ["init", "--template", str(wrong_extension)],
    )

    assert result.exit_code == 2
    assert "INVALID_ARGUMENT" in result.output
    assert not saved_template.exists()


def test_init_json_returns_success_and_saved_template_path(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    _db_path, saved_template = paths
    source = tmp_path / "source.xlsx"
    _make_template(source)

    result = runner.invoke(app, ["init", "--template", str(source), "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["initialized"] is True
    assert payload["template"] == str(saved_template)
    assert payload["migrations_applied"] == len(load_migrations())


def test_repeated_init_replaces_template_and_preserves_existing_nodes(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    db_path, saved_template = paths
    first = tmp_path / "first.xlsx"
    second = tmp_path / "second.xlsx"
    _make_template(first, "First template")
    _make_template(second, "Second template")
    assert runner.invoke(app, ["init", "--template", str(first)]).exit_code == 0
    _seed_object(db_path)

    result = runner.invoke(app, ["init", "--template", str(second)])

    assert result.exit_code == 0, result.output
    assert saved_template.read_bytes() == second.read_bytes()
    conn = open_db(db_path)
    try:
        assert conn.execute("SELECT name FROM nodes").fetchall() == [("Test object",)]
    finally:
        conn.close()


def test_export_uses_and_cleans_saved_template(
    tmp_path: Path, paths: tuple[Path, Path], runner: CliRunner
) -> None:
    db_path, saved_template = paths
    source = tmp_path / "source.xlsx"
    output = tmp_path / "report.xlsx"
    _make_template(source)
    init_result = runner.invoke(app, ["init", "--template", str(source)])
    assert init_result.exit_code == 0, init_result.output
    _seed_object(db_path)

    result = runner.invoke(
        app,
        ["export", "--object", "1", "--out", str(output)],
    )

    assert result.exit_code == 0, result.output
    workbook = load_workbook(output)
    worksheet = workbook.active
    assert worksheet.title == "Template"
    assert "Unused template sheet" not in workbook.sheetnames
    assert "TEMPLATE BODY" not in {cell.value for row in worksheet.iter_rows() for cell in row}
    assert "Test object" in str(worksheet["A1"].value)
    assert worksheet["B2"].value == "Custom column header"
    assert worksheet["B2"].font.bold is True
    assert worksheet.column_dimensions["B"].width == 47
    assert worksheet.column_dimensions["C"].hidden is False
    assert worksheet.row_dimensions[20].hidden is False
    date_cell = worksheet["D3"]
    assert date_cell.data_type == "d"
    assert isinstance(date_cell.value, (date, datetime))


def test_export_without_saved_template_uses_builtin_header(
    tmp_path: Path,
    paths: tuple[Path, Path],
    runner: CliRunner,
) -> None:
    db_path, saved_template = paths
    conn = open_db(db_path)
    try:
        apply_migrations(conn, backup=False)
    finally:
        conn.close()
    _seed_object(db_path)
    output = tmp_path / "report.xlsx"

    result = runner.invoke(app, ["export", "--object", "1", "--out", str(output)])

    assert result.exit_code == 0, result.output
    assert not saved_template.exists()
    workbook = load_workbook(output)
    assert "Test object" in str(workbook.active["A1"].value)
