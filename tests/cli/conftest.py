"""Фикстуры для CLI тестов."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations


@pytest.fixture
def db_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """Create a temp DB with migrations applied - same pattern as existing tests."""
    conn = open_db(tmp_path / "cli_test.db")
    apply_migrations(conn, backup=False)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def cli_conn(db_conn: sqlite3.Connection) -> sqlite3.Connection:
    """Return the db_conn for use in CLI tests."""
    return db_conn


@pytest.fixture
def cli_runner() -> Any:
    from typer.testing import CliRunner

    return CliRunner()
