"""Fixtures for import/export tests."""

import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations
from docflow.operations import node_create


@pytest.fixture
def db_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = open_db(tmp_path / "import-export.db")
    apply_migrations(conn, backup=False)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def existing_group_factory(
    db_conn: sqlite3.Connection,
) -> Callable[[str], tuple[str, str]]:
    def create(number: str = "5.23") -> tuple[str, str]:
        parent = node_create(
            db_conn,
            name="Existing group",
            node_type="stage",
            number=number,
            start_date="2026-01-01",
            end_date="2026-01-10",
        )
        assert parent.entity_id is not None
        child = node_create(
            db_conn,
            name="Existing child",
            node_type="stage",
            parent_id=parent.entity_id,
            start_date="2026-01-01",
            end_date="2026-01-10",
            confirm_group=True,
        )
        assert child.entity_id is not None
        return parent.entity_id, child.entity_id

    return create


@pytest.fixture
def existing_leaf_factory(db_conn: sqlite3.Connection) -> Callable[[str], str]:
    def create(number: str = "5.99") -> str:
        result = node_create(
            db_conn,
            name="Existing leaf",
            node_type="stage",
            number=number,
            start_date="2026-01-01",
            end_date="2026-01-10",
        )
        assert result.entity_id is not None
        return result.entity_id

    return create
