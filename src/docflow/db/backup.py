"""Создание, проверка и ротация резервных копий SQLite."""

import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

DEFAULT_KEEP = 20
_BACKUP_NAME = re.compile(r"docflow-\d{8}T\d{6}Z\.db\.bak\Z")


def backups_dir(db_path: Path) -> Path:
    """Вернуть каталог резервных копий рядом с базой."""
    return db_path.parent / "backups"


def _main_database_path(conn: sqlite3.Connection) -> Path:
    row = conn.execute("PRAGMA database_list").fetchone()
    if row is None or not row[2]:
        raise ValueError("Для резервной копии требуется файловая база данных")
    return Path(row[2])


def list_backups(dir_: Path) -> list[Path]:
    """Вернуть резервные копии от самой новой к самой старой."""
    if not dir_.is_dir():
        return []
    paths = [
        path for path in dir_.iterdir() if path.is_file() and _BACKUP_NAME.fullmatch(path.name)
    ]
    return sorted(paths, key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True)


def rotate(dir_: Path, keep: int = DEFAULT_KEEP) -> list[Path]:
    """Удалить копии старше заданного количества и вернуть удалённые пути."""
    if keep < 0:
        raise ValueError("Количество сохраняемых копий не может быть отрицательным")
    backups = list_backups(dir_)
    removed = backups[keep:]
    for path in removed:
        path.unlink()
    return removed


def verify_backup(path: Path) -> bool:
    """Проверить целостность SQLite-копии."""
    if not path.is_file():
        return False
    uri = f"file:{quote(path.resolve().as_posix(), safe='/')}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as backup_conn:
            result = backup_conn.execute("PRAGMA integrity_check").fetchall()
    except (OSError, sqlite3.Error):
        return False
    return result == [("ok",)]


def create_backup(
    conn: sqlite3.Connection,
    dest_dir: Path | None = None,
) -> Path:
    """Создать проверенную SQLite-копию и применить retention."""
    directory = dest_dir if dest_dir is not None else backups_dir(_main_database_path(conn))
    directory.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = directory / f"docflow-{timestamp}.db.bak"
    if target.exists():
        raise FileExistsError(f"Резервная копия уже существует: {target}")

    temporary = directory / f".{target.name}.{uuid4().hex}.tmp"
    try:
        with closing(sqlite3.connect(temporary)) as backup_conn:
            conn.backup(backup_conn)
        if not verify_backup(temporary):
            raise sqlite3.DatabaseError("Резервная копия не прошла integrity_check")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)

    rotate(directory, DEFAULT_KEEP)
    return target
