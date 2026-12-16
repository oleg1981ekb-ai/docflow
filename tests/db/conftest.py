"""Фикстуры для тестов базы данных."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from docflow.db.connection import open_db


@pytest.fixture
def tmp_db_path(tmp_path: Path) -> Path:
    """Вернуть путь к временной базе."""
    return tmp_path / "docflow.db"


@pytest.fixture
def tmp_conn(tmp_db_path: Path) -> Iterator[sqlite3.Connection]:
    """Открыть временную базу и закрыть соединение после теста."""
    conn = open_db(tmp_db_path)
    try:
        yield conn
    finally:
        conn.close()
