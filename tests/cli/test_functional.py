"""Тесты для объектов: функциональные тесты с реальной БД."""

import json
import tempfile
from pathlib import Path

from typer.testing import CliRunner

from docflow.cli.main import app


def test_object_list_with_db():
    """Test object list with a temp DB."""
    # Create a temp DB with migrations
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        # Patch default_db_path
        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["object", "list"])
        assert result.exit_code == 0
        # Should show empty list or table header

        dbc.default_db_path = original


def test_object_add_requires_dates():
    """Test that object add requires dates for stage."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["object", "add", "5.1", "Test"])
        assert result.exit_code != 0
        assert "DATES_REQUIRED" in result.output or "даты" in result.output.lower()

        dbc.default_db_path = original


def test_object_add_with_dates():
    """Test object add with dates succeeds."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(
            app,
            ["object", "add", "5.1", "Test", "--start", "01.01.2026", "--end", "10.01.2026"],
        )
        assert result.exit_code == 0
        assert "5.1" in result.output

        dbc.default_db_path = original


def test_object_add_json():
    """Test object add with --json."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(
            app,
            [
                "object",
                "add",
                "5.2",
                "JSON test",
                "--json",
                "--start",
                "01.01.2026",
                "--end",
                "10.01.2026",
            ],
        )
        assert result.exit_code == 0
        data = json.loads(result.output.strip())
        assert data["number"] == "5.2"

        dbc.default_db_path = original


def test_node_add_basic():
    """Test node add command."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(
            app,
            ["node", "add", "5.10.1", "Test node", "--start", "01.01.2026", "--end", "10.01.2026"],
        )
        assert result.exit_code == 0

        dbc.default_db_path = original


def test_link_add_basic():
    """Test link add command - requires two nodes first."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations
    from docflow.operations.node import node_create

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        # Create two nodes first
        from docflow.db.connection import open_db

        conn2 = open_db(db_path)
        _ = node_create(
            conn2,
            name="Pred",
            node_type="stage",
            number="5.1",
            start_date="01.01.2026",
            end_date="10.01.2026",
        )
        _ = node_create(
            conn2,
            name="Succ",
            node_type="stage",
            number="5.2",
            start_date="01.01.2026",
            end_date="10.01.2026",
        )
        conn2.close()

        runner = CliRunner()
        result = runner.invoke(app, ["link", "add", "5.1", "5.2", "--lag", "0"])
        assert result.exit_code == 0

        dbc.default_db_path = original


def test_due_command():
    """Test due command output."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["due", "--days", "7"])
        assert result.exit_code == 0
        # Should output empty or list

        dbc.default_db_path = original


def test_find_command():
    """Test find command."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["find", "test"])
        assert result.exit_code == 0

        dbc.default_db_path = original


def test_field_list_command():
    """Test field list command."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["field", "list", "5.1"])
        assert result.exit_code == 0

        dbc.default_db_path = original


def test_history_command():
    """Test history command."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["history", "5.1"])
        assert result.exit_code == 0

        dbc.default_db_path = original


def test_undo_command():
    """Test undo command."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["undo", "--yes"])
        # On empty DB there is nothing to undo - command should report that
        assert (
            result.exit_code != 0
            or "Нет операции" in result.output
            or "NOTHING_TO_UNDO" in result.output
        )

        dbc.default_db_path = original
