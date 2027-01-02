"""Tests for link list ordering and node-number display (SPEC §7.2)."""

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import docflow.db.connection as dbc
from docflow.cli.main import app
from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations
from docflow.import_export import import_pack
from docflow.operations.link import link_create


def _stage(
    key: str,
    *,
    parent: str | None,
    number: str | None,
    **extra: Any,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": parent,
        "node_type": "stage",
        "name": key,
        "start": "2027-04-01",
        "end": "2027-04-10",
    }
    if number is not None:
        node["number"] = number
    node.update(extra)
    return node


@pytest.fixture
def link_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    db_path = tmp_path / "links.db"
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


def _prepare_nodes(conn: Any) -> dict[str, str]:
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
                _stage("c2", parent="obj", number="5.2"),
                _stage("c9", parent="obj", number="5.9"),
                _stage("c10", parent="obj", number="5.10"),
                _stage("tail", parent="obj", number=None),
                _stage("alpha", parent="obj", number=None),
            ],
        },
    )
    rows = {str(row[0]): str(row[1]) for row in conn.execute("SELECT id, name FROM nodes")}
    ids = {name: node_id for node_id, name in rows.items()}
    tail_id = ids["tail"]
    alpha_id = ids["alpha"]
    # Contradict ids with creation order and remove sort_order as a signal.
    conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("zzz-node", tail_id))
    conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("aaa-node", alpha_id))
    conn.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-01T00:00:00Z", "zzz-node"),
    )
    conn.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-02T00:00:00Z", "aaa-node"),
    )
    conn.commit()
    return {
        "c2": ids["c2"],
        "c9": ids["c9"],
        "c10": ids["c10"],
        "tail": "zzz-node",
        "alpha": "aaa-node",
    }


def _invoke(runner: CliRunner, *args: str) -> str:
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


def test_link_list_sorts_by_pred_succ_and_shows_numbers(link_db: Any, runner: CliRunner) -> None:
    ids = _prepare_nodes(link_db)
    link_create(link_db, ids["c10"], ids["c9"], lag_days=1)
    link_create(link_db, ids["c2"], ids["c9"])
    link_create(link_db, ids["c2"], ids["c10"])
    link_create(link_db, ids["tail"], ids["c9"])
    link_create(link_db, ids["alpha"], ids["c10"])

    data = json.loads(_invoke(runner, "link", "list", "--json"))

    pairs = [(item["pred"], item["succ"]) for item in data]
    assert pairs == [
        ("5.2", "5.9"),
        ("5.2", "5.10"),
        ("5.10", "5.9"),
        ("zzz-node", "5.9"),
        ("aaa-node", "5.10"),
    ]
    out = _invoke(runner, "link", "list")
    assert data[0]["id"] in out
    assert ids["c2"] not in out
    assert ids["c10"] not in out
