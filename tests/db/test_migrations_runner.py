"""Проверки применения и атомарности миграций."""

import shutil
import sqlite3
from pathlib import Path

import pytest

from docflow.db.runner import (
    SchemaVersionTooNew,
    apply_migrations,
    current_version,
    migrations_dir,
)


def _insert_node(conn: sqlite3.Connection, node_id: str) -> None:
    conn.execute(
        "INSERT INTO nodes (id, node_type, name, created_at, updated_at) "
        "VALUES (?, 'stage', ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
        (node_id, node_id),
    )


def test_apply_migrations_initializes_empty_database(
    tmp_conn: sqlite3.Connection,
) -> None:
    result = apply_migrations(tmp_conn, backup=False)

    assert current_version(tmp_conn) == 1
    assert [migration.version for migration in result.applied] == [1]
    assert result.applied[0].name == "init"
    assert result.skipped == 0


def test_reapplying_migrations_is_idempotent(tmp_conn: sqlite3.Connection) -> None:
    apply_migrations(tmp_conn, backup=False)

    result = apply_migrations(tmp_conn)

    assert result.applied == []
    assert result.skipped == 1
    assert result.backup_path is None
    assert current_version(tmp_conn) == 1


def test_initial_migration_creates_tables_triggers_and_indexes(
    tmp_conn: sqlite3.Connection,
) -> None:
    apply_migrations(tmp_conn, backup=False)
    objects = tmp_conn.execute(
        "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
    ).fetchall()

    assert {name for kind, name in objects if kind == "table"} == {
        "nodes",
        "dependencies",
        "progress_log",
        "custom_fields",
        "audit_log",
    }
    assert {name for kind, name in objects if kind == "trigger"} == {
        "audit_log_no_update",
        "audit_log_no_delete",
    }
    assert {name for kind, name in objects if kind == "index"} == {
        "idx_nodes_parent",
        "idx_dependencies_pred",
        "idx_dependencies_succ",
        "idx_progress_log_node",
        "idx_audit_log_entity",
        "idx_audit_log_created_at",
    }


def test_audit_log_is_append_only(tmp_conn: sqlite3.Connection) -> None:
    apply_migrations(tmp_conn, backup=False)
    tmp_conn.execute(
        "INSERT INTO audit_log (created_at, actor, action, entity_type) "
        "VALUES ('2026-01-01T00:00:00Z', 'user', 'node.create', 'node')"
    )
    tmp_conn.commit()

    with pytest.raises(sqlite3.IntegrityError):
        tmp_conn.execute("UPDATE audit_log SET action = 'node.edit' WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError):
        tmp_conn.execute("DELETE FROM audit_log WHERE id = 1")

    assert tmp_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == (1,)
    assert current_version(tmp_conn) == 1


def test_foreign_key_rejects_missing_dependency_node(
    tmp_conn: sqlite3.Connection,
) -> None:
    apply_migrations(tmp_conn, backup=False)
    _insert_node(tmp_conn, "existing")

    with pytest.raises(sqlite3.IntegrityError):
        tmp_conn.execute(
            "INSERT INTO dependencies (id, pred_id, succ_id, created_at) "
            "VALUES ('link-1', 'missing', 'existing', '2026-01-01T00:00:00Z')"
        )


def test_node_type_check_rejects_unknown_value(
    tmp_conn: sqlite3.Connection,
) -> None:
    apply_migrations(tmp_conn, backup=False)

    with pytest.raises(sqlite3.IntegrityError):
        tmp_conn.execute(
            "INSERT INTO nodes (id, node_type, name, created_at, updated_at) "
            "VALUES ('node-1', 'xxx', 'Node', '2026-01-01T00:00:00Z', "
            "'2026-01-01T00:00:00Z')"
        )


def test_dependency_check_rejects_self_link(tmp_conn: sqlite3.Connection) -> None:
    apply_migrations(tmp_conn, backup=False)
    _insert_node(tmp_conn, "node-1")

    with pytest.raises(sqlite3.IntegrityError):
        tmp_conn.execute(
            "INSERT INTO dependencies (id, pred_id, succ_id, created_at) "
            "VALUES ('link-1', 'node-1', 'node-1', '2026-01-01T00:00:00Z')"
        )


def test_negative_dependency_lag_is_allowed(tmp_conn: sqlite3.Connection) -> None:
    apply_migrations(tmp_conn, backup=False)
    _insert_node(tmp_conn, "pred")
    _insert_node(tmp_conn, "succ")

    tmp_conn.execute(
        "INSERT INTO dependencies (id, pred_id, succ_id, lag_days, created_at) "
        "VALUES ('link-1', 'pred', 'succ', -3, '2026-01-01T00:00:00Z')"
    )

    assert tmp_conn.execute("SELECT lag_days FROM dependencies").fetchone() == (-3,)


def test_future_schema_version_raises_specific_error(
    tmp_conn: sqlite3.Connection,
) -> None:
    tmp_conn.execute("PRAGMA user_version = 99")

    with pytest.raises(SchemaVersionTooNew):
        apply_migrations(tmp_conn, backup=False)


def test_failed_migration_rolls_back_ddl_and_user_version(
    tmp_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    apply_migrations(tmp_conn, backup=False)
    test_migrations = tmp_path / "migrations"
    test_migrations.mkdir()
    shutil.copyfile(
        migrations_dir() / "001_init.sql",
        test_migrations / "001_init.sql",
    )
    (test_migrations / "002_test.sql").write_text(
        "CREATE TABLE rollback_marker (id INTEGER);\nTHIS IS NOT VALID SQL;\n",
        encoding="utf-8",
    )

    with pytest.raises(sqlite3.OperationalError):
        apply_migrations(tmp_conn, backup=False, dir_=test_migrations)

    assert current_version(tmp_conn) == 1
    assert tmp_conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'nodes'"
    ).fetchone() == ("nodes",)
    assert (
        tmp_conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'rollback_marker'"
        ).fetchone()
        is None
    )


def test_open_db_enables_foreign_keys(tmp_conn: sqlite3.Connection) -> None:
    assert tmp_conn.execute("PRAGMA foreign_keys").fetchone() == (1,)


def test_initial_migration_includes_spec_fields(
    tmp_conn: sqlite3.Connection,
) -> None:
    apply_migrations(tmp_conn, backup=False)
    node_columns = {row[1] for row in tmp_conn.execute("PRAGMA table_info(nodes)").fetchall()}
    custom_field_columns = {
        row[1] for row in tmp_conn.execute("PRAGMA table_info(custom_fields)").fetchall()
    }

    assert {"executor", "internal_note", "manual_override"} <= node_columns
    assert "field_type" in custom_field_columns
