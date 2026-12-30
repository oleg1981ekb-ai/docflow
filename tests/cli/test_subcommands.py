"""Тесты для объектов: проверка подкоманд."""

import re

from typer.testing import CliRunner

from docflow.cli.main import app


def test_object_subcommands() -> None:
    """Test object subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["object", "--help"])
    assert result.exit_code == 0
    assert "add" in result.output
    assert "list" in result.output
    assert "show" in result.output
    assert "copy" in result.output


def test_node_subcommands() -> None:
    """Test node subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["node", "--help"])
    assert result.exit_code == 0
    expected = [
        "add",
        "edit",
        "done",
        "undone",
        "exclude",
        "include",
        "delete",
        "renumber",
        "baseline-revise",
    ]
    for cmd in expected:
        assert cmd in result.output


def test_link_subcommands() -> None:
    """Test link subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["link", "--help"])
    assert result.exit_code == 0
    assert "add" in result.output
    assert "delete" in result.output
    assert "list" in result.output


def test_log_subcommands() -> None:
    """Test log subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["log", "--help"])
    assert result.exit_code == 0
    assert "add" in result.output


def test_show_subcommands() -> None:
    """Test show command (no subcommands)."""
    runner = CliRunner()
    result = runner.invoke(app, ["show", "--help"])
    assert result.exit_code == 0
    # show is a direct command, not a sub-app


def test_find_subcommands() -> None:
    """Test find command."""
    runner = CliRunner()
    result = runner.invoke(app, ["find", "--help"])
    assert result.exit_code == 0


def test_due_subcommands() -> None:
    """Test due command."""
    runner = CliRunner()
    result = runner.invoke(app, ["due", "--help"])
    assert result.exit_code == 0


def test_field_subcommands() -> None:
    """Test field subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["field", "--help"])
    assert result.exit_code == 0
    assert "set" in result.output
    assert "list" in result.output
    assert "delete" in result.output


def test_history_subcommands() -> None:
    """Test history command help."""
    runner = CliRunner()
    result = runner.invoke(app, ["history", "--help"])
    assert result.exit_code == 0
    # history is a top-level command taking a number argument


def test_import_subcommands() -> None:
    """Test import subcommands."""
    runner = CliRunner()
    result = runner.invoke(app, ["import", "--help"])
    assert result.exit_code == 0
    assert "import-json" in result.output


def test_export_subcommands() -> None:
    """Test export top-level command."""
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["--help"],
        env={"COLUMNS": "200"},
    )
    assert result.exit_code == 0
    assert "export-json" in result.output
    result = runner.invoke(
        app,
        ["export", "--help"],
        env={"COLUMNS": "200"},
    )
    assert result.exit_code == 0
    output = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    assert "--object" in output
    assert "--all" in output


def test_undo_subcommands() -> None:
    """Test undo command."""
    runner = CliRunner()
    result = runner.invoke(app, ["undo", "--help"])
    assert result.exit_code == 0
