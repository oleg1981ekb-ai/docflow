"""Проверки резервного копирования и retention."""

import sqlite3
from contextlib import closing
from pathlib import Path

from docflow.db.backup import (
    backups_dir,
    create_backup,
    list_backups,
    rotate,
    verify_backup,
)
from docflow.db.runner import apply_migrations


def test_create_backup_returns_valid_file(
    tmp_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    destination = tmp_path / "backups"

    backup_path = create_backup(tmp_conn, destination)

    assert backup_path.is_file()
    assert backup_path.parent == destination
    assert backup_path.name.startswith("docflow-")
    assert backup_path.name.endswith(".db.bak")
    assert verify_backup(backup_path)


def test_backup_preserves_database_rows(
    tmp_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    tmp_conn.execute("CREATE TABLE nodes (id TEXT)")
    tmp_conn.execute("CREATE TABLE audit_log (id INTEGER)")
    tmp_conn.execute("INSERT INTO nodes VALUES ('node-1')")
    tmp_conn.execute("INSERT INTO audit_log VALUES (1)")
    tmp_conn.commit()

    backup_path = create_backup(tmp_conn, tmp_path / "backups")

    with closing(sqlite3.connect(backup_path)) as backup_conn:
        assert backup_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == (1,)
        assert backup_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == (1,)


def test_rotate_keeps_newest_backups(tmp_path: Path) -> None:
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    names = [f"docflow-20260101T00000{index}Z.db.bak" for index in range(5)]
    for name in names:
        (backup_dir / name).write_bytes(b"backup")

    removed = rotate(backup_dir, keep=3)

    assert {path.name for path in removed} == set(names[:2])
    assert {path.name for path in list_backups(backup_dir)} == set(names[2:])


def test_verify_backup_rejects_corrupt_file(tmp_path: Path) -> None:
    corrupt_path = tmp_path / "docflow-20260101T000000Z.db.bak"
    corrupt_path.write_bytes(b"not a sqlite database")

    assert not verify_backup(corrupt_path)


def test_apply_migrations_backs_up_only_when_pending(
    tmp_conn: sqlite3.Connection,
    tmp_db_path: Path,
) -> None:
    result = apply_migrations(tmp_conn)

    assert result.backup_path is not None
    assert result.backup_path.parent == backups_dir(tmp_db_path)
    assert verify_backup(result.backup_path)
    with closing(sqlite3.connect(result.backup_path)) as backup_conn:
        assert backup_conn.execute("PRAGMA user_version").fetchone() == (0,)

    repeated = apply_migrations(tmp_conn)

    assert repeated.backup_path is None
