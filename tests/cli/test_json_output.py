"""Дополнительные тесты для CLI (json форматы, конкретные команды)."""

import json

from typer.testing import CliRunner

from docflow.cli.main import app


def test_object_list_json_structure() -> None:
    """Test object list --json returns a list."""
    import pathlib
    import tempfile

    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = pathlib.Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["object", "list", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output.strip())
        assert isinstance(data, list)

        dbc.default_db_path = original


def test_find_json() -> None:
    """Test find command with --json."""
    import pathlib
    import tempfile

    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = pathlib.Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["find", "nonexistent", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output.strip())
        assert isinstance(data, list)

        dbc.default_db_path = original


def test_due_json() -> None:
    """Test due command with --json."""
    import pathlib
    import tempfile

    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = pathlib.Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["due", "--days", "7", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output.strip())
        assert isinstance(data, list)

        dbc.default_db_path = original


def test_field_list_json() -> None:
    """Test field list --json."""
    import pathlib
    import tempfile

    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = pathlib.Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()
        result = runner.invoke(app, ["field", "list", "5.1", "--json"])
        assert result.exit_code == 0
        data = json.loads(result.output.strip())
        assert isinstance(data, list)

        dbc.default_db_path = original
