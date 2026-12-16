"""Фикстуры для операций."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations


@pytest.fixture
def db_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = open_db(tmp_path / "operations.db")
    apply_migrations(conn, backup=False)
    try:
        yield conn
    finally:
        conn.close()
