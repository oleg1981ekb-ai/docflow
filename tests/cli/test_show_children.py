"""Tests for show children and canonical ordering (SPEC §7.2, criterion 23)."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import docflow.db.connection as dbc
from docflow.cli.main import app
from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations
from docflow.import_export import import_pack


def _stage(
    key: str,
    *,
    parent: str | None,
    number: str | None,
    start: str | None = "2027-04-01",
    end: str | None = "2027-04-10",
    **extra: Any,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": parent,
        "node_type": "stage",
        "name": key,
    }
    if number is not None:
        node["number"] = number
    if start is not None:
        node["start"] = start
    if end is not None:
        node["end"] = end
    node.update(extra)
    return node


@pytest.fixture
def show_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    db_path = tmp_path / "show.db"
    conn = open_db(db_path)
    apply_migrations(conn, backup=False)
    monkeypatch.setattr(dbc, "default_db_path", lambda: db_path)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def _prepare_tree(conn: Any) -> None:
    import_pack(
        conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "obj",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект",
                    "number": "5",
                },
                _stage("c2", parent="obj", number="5.2", start=None, end=None),
                _stage("c9", parent="obj", number="5.9"),
                _stage("c10", parent="obj", number="5.10"),
                _stage("l1", parent="c2", number="5.2.1"),
                _stage("l2", parent="c2", number="5.2.2"),
            ],
        },
    )


def _invoke(runner: CliRunner, *args: str) -> str:
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


def test_show_json_depth_one_children_are_canonical(show_db: Any, runner: CliRunner) -> None:
    _prepare_tree(show_db)

    data = json.loads(_invoke(runner, "show", "5", "--json"))

    assert [child["number"] for child in data["children"]] == ["5.2", "5.9", "5.10"]
    assert all(child["children"] == [] for child in data["children"])


def test_show_json_depth_two_includes_grandchildren(show_db: Any, runner: CliRunner) -> None:
    _prepare_tree(show_db)

    data = json.loads(_invoke(runner, "show", "5", "--json", "--depth", "2"))

    first = data["children"][0]
    assert first["number"] == "5.2"
    assert [child["number"] for child in first["children"]] == ["5.2.1", "5.2.2"]
    assert data["children"][1]["children"] == []
    assert data["children"][2]["children"] == []


def test_show_json_depth_zero_has_no_children(show_db: Any, runner: CliRunner) -> None:
    _prepare_tree(show_db)

    data = json.loads(_invoke(runner, "show", "5", "--json", "--depth", "0"))

    assert data["children"] == []


def test_show_human_lists_children_in_order_without_grandchildren(
    show_db: Any, runner: CliRunner
) -> None:
    _prepare_tree(show_db)

    output = _invoke(runner, "show", "5", "--depth", "1")

    child_lines = [
        line.strip().split()[0] for line in output.splitlines() if re.match(r"^\s{2}\d", line)
    ]
    assert child_lines == ["5.2", "5.9", "5.10"]
    assert "5.2.1" not in output


def test_show_children_without_number_use_creation_order(show_db: Any, runner: CliRunner) -> None:
    import_pack(
        show_db,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "obj",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект 8",
                    "number": "8",
                },
                _stage("alpha", parent="obj", number=None),
                _stage("omega", parent="obj", number=None),
            ],
        },
    )
    ids = {
        row[0]: row[1]
        for row in show_db.execute("SELECT id, name FROM nodes WHERE parent_id IS NOT NULL")
    }
    alpha_id = next(node_id for node_id, name in ids.items() if name == "alpha")
    omega_id = next(node_id for node_id, name in ids.items() if name == "omega")
    # Ids deliberately contradict creation order so a uuid/id sort cannot pass.
    show_db.execute("UPDATE nodes SET id = ? WHERE id = ?", ("aaa-node", alpha_id))
    show_db.execute("UPDATE nodes SET id = ? WHERE id = ?", ("zzz-node", omega_id))
    show_db.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-02T00:00:00Z", "aaa-node"),
    )
    show_db.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-01T00:00:00Z", "zzz-node"),
    )
    show_db.commit()

    data = json.loads(_invoke(runner, "show", "8", "--json"))

    assert [child["name"] for child in data["children"]] == ["omega", "alpha"]
