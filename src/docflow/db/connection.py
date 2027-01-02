"""Подключение к локальной базе данных."""

import os
import sqlite3
import sys
from pathlib import Path


def default_db_path() -> Path:
    """Вернуть путь к базе данных для текущей операционной системы."""
    if sys.platform == "darwin":
        data_dir = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        data_dir = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data_dir / "docflow" / "docflow.db"


def default_template_path() -> Path:
    """Вернуть путь к сохранённому шаблону отчёта."""
    return default_db_path().with_name("template.xlsx")


def open_db(path: Path | None = None) -> sqlite3.Connection:
    """Открыть базу и включить проверку внешних ключей."""
    db_path = path if path is not None else default_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
    except sqlite3.Error:
        conn.close()
        raise
    return conn
