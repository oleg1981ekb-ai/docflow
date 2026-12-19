"""Тесты для объектов: функциональные тесты с реальной БД."""

import json
import tempfile
from pathlib import Path

from typer.testing import CliRunner

from docflow.cli.main import app


def test_object_list_with_db() -> None:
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


def test_object_add_requires_dates() -> None:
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


def test_object_add_with_dates() -> None:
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


def test_object_add_json() -> None:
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


def test_node_add_basic() -> None:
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


def test_link_add_basic() -> None:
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


def test_due_command() -> None:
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


def test_find_command() -> None:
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


def test_field_list_command() -> None:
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


def test_history_command() -> None:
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


def test_undo_command() -> None:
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


def test_object_copy_basic() -> None:
    """Test copying an object with just a root node."""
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

        runner = CliRunner()

        # Create source object root
        conn = open_db(db_path)
        node_create(
            conn,
            name="Source Object",
            node_type="stage",
            number="5",
            start_date="2026-01-01",
            end_date="2026-01-10",
            actor="user",
        )
        conn.close()

        # Copy object
        result = runner.invoke(
            app,
            [
                "object",
                "copy",
                "5",
                "6",
                "New Object",
                "--start",
                "01.01.2026",
                "--end",
                "10.01.2026",
            ],
        )
        assert result.exit_code == 0, f"Copy failed: {result.output}"

        # Verify new object exists
        conn = open_db(db_path)
        new_root = conn.execute(
            "SELECT id, number, name, start_date, end_date FROM nodes WHERE number = ?",
            ("6",),
        ).fetchone()
        assert new_root is not None, "New root not created"
        assert new_root[1] == "6", f"Wrong number: {new_root[1]}"
        assert new_root[2] == "New Object", f"Wrong name: {new_root[2]}"
        # Root should have the dates we provided
        assert new_root[3] == "2026-01-01", f"Start date not copied: {new_root[3]}"
        assert new_root[4] == "2026-01-10", f"End date not copied: {new_root[4]}"
        conn.close()

        dbc.default_db_path = original


def test_object_copy_with_children_and_links() -> None:
    """Test copying object with children and links - dates reset for children."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations
    from docflow.operations.link import link_create
    from docflow.operations.node import node_create

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()

        # Create source object with 2 children and a link
        conn = open_db(db_path)
        # Root
        root_result = node_create(
            conn,
            name="Source Object",
            node_type="stage",
            number="5",
            start_date="2026-01-01",
            end_date="2026-01-10",
            actor="user",
        )
        root_id = root_result.entity_id
        # Child 1 - first child converts parent to group, need confirm_group=True
        child1_result = node_create(
            conn,
            name="Stage 1",
            node_type="stage",
            parent_id=root_id,
            executor="Alice",
            start_date="2026-01-01",
            end_date="2026-01-05",
            actor="user",
            confirm_group=True,
        )
        child1_id = child1_result.entity_id
        # Child 2 - parent is now a group, no confirm_group needed
        child2_result = node_create(
            conn,
            name="Stage 2",
            node_type="stage",
            parent_id=root_id,
            executor="Bob",
            start_date="2026-01-06",
            end_date="2026-01-10",
            actor="user",
        )
        child2_id = child2_result.entity_id
        # Link between children
        assert child1_id is not None
        assert child2_id is not None
        link_create(conn, child1_id, child2_id, lag_days=0, actor="user")
        conn.close()

        # Copy object
        result = runner.invoke(
            app,
            [
                "object",
                "copy",
                "5",
                "7",
                "Copied Object",
                "--start",
                "01.02.2026",
                "--end",
                "10.02.2026",
            ],
        )
        assert result.exit_code == 0, f"Copy failed: {result.output}"

        # Verify structure
        conn = open_db(db_path)
        # New root
        new_root = conn.execute(
            "SELECT id, number, name, start_date, end_date FROM nodes WHERE number = ?",
            ("7",),
        ).fetchone()
        assert new_root is not None
        assert new_root[1] == "7"
        assert new_root[2] == "Copied Object"
        assert new_root[3] == "2026-02-01"
        assert new_root[4] == "2026-02-10"

        # Children of new root
        new_children = conn.execute(
            "SELECT id, number, name, executor, start_date, end_date, parent_id "
            "FROM nodes WHERE parent_id = ?",
            (new_root[0],),
        ).fetchall()
        assert len(new_children) == 2, f"Expected 2 children, got {len(new_children)}"

        # Check each child: executor copied, dates = root dates as placeholder
        for child in new_children:
            child_id, child_num, child_name, executor, start_date, end_date, parent_id = child
            assert parent_id == new_root[0], "Child parent should be new root"
            assert executor in ("Alice", "Bob"), f"Executor not copied: {executor}"
            assert start_date == "2026-02-01", f"Child start_date wrong: {start_date}"
            assert end_date == "2026-02-10", f"Child end_date wrong: {end_date}"

        # Links copied
        new_child_ids = [c[0] for c in new_children]
        placeholders = ",".join("?" * len(new_child_ids))
        links = conn.execute(
            f"SELECT pred_id, succ_id, lag_days FROM dependencies WHERE "
            f"pred_id IN ({placeholders}) OR succ_id IN ({placeholders})",
            new_child_ids * 2,
        ).fetchall()
        assert len(links) == 1, f"Expected 1 link, got {len(links)}"
        assert links[0][2] == 0, "Link lag not copied"

        conn.close()
        dbc.default_db_path = original


def test_object_copy_done_not_copied() -> None:
    """Test that done marks are NOT copied (SPEC §8.1)."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations
    from docflow.operations.node import node_create, node_done

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()

        # Create source object with a done child
        conn = open_db(db_path)
        root_result = node_create(
            conn,
            name="Source Object",
            node_type="stage",
            number="5",
            start_date="2026-01-01",
            end_date="2026-01-10",
            actor="user",
        )
        root_id = root_result.entity_id
        child_result = node_create(
            conn,
            name="Done Stage",
            node_type="stage",
            parent_id=root_id,
            executor="Alice",
            start_date="2026-01-01",
            end_date="2026-01-05",
            actor="user",
            confirm_group=True,
        )
        child_id = child_result.entity_id
        # Mark child as done
        assert child_id is not None
        node_done(conn, child_id, "2026-01-05", "User approved", actor="user")
        conn.close()

        # Copy object
        result = runner.invoke(
            app,
            [
                "object",
                "copy",
                "5",
                "8",
                "Copied Object",
                "--start",
                "01.01.2026",
                "--end",
                "10.01.2026",
            ],
        )
        assert result.exit_code == 0, f"Copy failed: {result.output}"

        # Verify done NOT copied
        conn = open_db(db_path)
        new_root = conn.execute("SELECT id FROM nodes WHERE number = ?", ("8",)).fetchone()[0]
        new_children = conn.execute(
            "SELECT id, name, done_date, confirmation FROM nodes WHERE parent_id = ?",
            (new_root,),
        ).fetchall()
        assert len(new_children) == 1
        child = new_children[0]
        assert child[2] is None, f"done_date should be None (not copied), got {child[2]}"
        assert child[3] is None, f"confirmation should be None (not copied), got {child[3]}"
        conn.close()

        dbc.default_db_path = original


def test_object_copy_source_dates() -> None:
    """Test --source-dates copies source dates to children instead of root dates."""
    import docflow.db.connection as dbc
    from docflow.db.connection import open_db
    from docflow.db.runner import apply_migrations
    from docflow.operations.link import link_create
    from docflow.operations.node import node_create

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        conn = open_db(db_path)
        apply_migrations(conn, backup=False)
        conn.close()

        original = dbc.default_db_path
        dbc.default_db_path = lambda: db_path

        runner = CliRunner()

        # Create source object with dates on children
        conn = open_db(db_path)
        root_result = node_create(
            conn,
            name="Source Object",
            node_type="stage",
            number="5",
            start_date="2026-01-01",
            end_date="2026-01-10",
            actor="user",
        )
        root_id = root_result.entity_id
        child1_result = node_create(
            conn,
            name="Stage 1",
            node_type="stage",
            parent_id=root_id,
            executor="Alice",
            start_date="2026-01-02",
            end_date="2026-01-05",
            actor="user",
            confirm_group=True,
        )
        child1_id = child1_result.entity_id
        child2_result = node_create(
            conn,
            name="Stage 2",
            node_type="stage",
            parent_id=root_id,
            executor="Bob",
            start_date="2026-01-06",
            end_date="2026-01-10",
            actor="user",
        )
        child2_id = child2_result.entity_id
        assert child1_id is not None
        assert child2_id is not None
        link_create(conn, child1_id, child2_id, lag_days=0, actor="user")
        conn.close()

        # Copy object with --source-dates
        result = runner.invoke(
            app,
            [
                "object",
                "copy",
                "5",
                "9",
                "Copied Object",
                "--start",
                "01.02.2026",
                "--end",
                "10.02.2026",
                "--source-dates",
            ],
        )
        assert result.exit_code == 0, f"Copy failed: {result.output}"

        # Verify structure
        conn = open_db(db_path)
        new_root = conn.execute(
            "SELECT id, number, name, start_date, end_date FROM nodes WHERE number = ?",
            ("9",),
        ).fetchone()
        assert new_root is not None
        assert new_root[3] == "2026-02-01", f"Root start: {new_root[3]}"
        assert new_root[4] == "2026-02-10", f"Root end: {new_root[4]}"

        # Children should get source dates, not root dates
        new_children = conn.execute(
            "SELECT id, number, name, executor, start_date, end_date, parent_id "
            "FROM nodes WHERE parent_id = ?",
            (new_root[0],),
        ).fetchall()
        assert len(new_children) == 2

        # Find Alice and Bob's children
        alice_child = [c for c in new_children if c[3] == "Alice"][0]
        bob_child = [c for c in new_children if c[3] == "Bob"][0]
        # Source child dates: Alice=2026-01-02..2026-01-05, Bob=2026-01-06..2026-01-10
        assert alice_child[4] == "2026-01-02", f"Alice child start: {alice_child[4]}"
        assert alice_child[5] == "2026-01-05", f"Alice child end: {alice_child[5]}"
        assert bob_child[4] == "2026-01-06", f"Bob child start: {bob_child[4]}"
        assert bob_child[5] == "2026-01-10", f"Bob child end: {bob_child[5]}"

        conn.close()
        dbc.default_db_path = original
