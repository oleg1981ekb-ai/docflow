"""Тесты для объектов: проверка структуры CLI."""

from typer.testing import CliRunner

from docflow.cli.main import app


def test_version_option() -> None:
    """Test --version flag."""
    runner = CliRunner()
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert "docflow" in result.output


def test_help_output() -> None:
    """Test --help flag."""
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    # Check main commands are listed
    assert "object" in result.output
    assert "node" in result.output


def test_subcommand_registration() -> None:
    """Test that sub-commands are registered."""
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    # All top-level commands should be present
    expected = [
        "object",
        "node",
        "link",
        "log",
        "show",
        "find",
        "due",
        "field",
        "history",
        "import",
        "export",
        "undo",
    ]
    for cmd in expected:
        assert cmd in result.output, f"Expected command {cmd} not found in help output"
