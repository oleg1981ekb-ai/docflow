"""Tests for deterministic key-based JSON pack export."""

import sqlite3
from typing import Any

import pytest

from docflow.import_export import PackError, export_pack, import_pack


def _stage(
    key: str,
    *,
    start: str | None = "2026-01-01",
    end: str | None = "2026-01-10",
    **extra: Any,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": None,
        "node_type": "stage",
        "name": key,
    }
    if start is not None:
        node["start"] = start
    if end is not None:
        node["end"] = end
    node.update(extra)
    return node


def test_ep1_empty_database_exports_complete_empty_pack(db_conn: sqlite3.Connection) -> None:
    assert export_pack(db_conn) == {
        "version": 1,
        "nodes": [],
        "links": [],
        "progress_log": [],
        "custom_fields": [],
    }


def test_ep2_export_has_deterministic_keys_and_preserves_baselines(
    db_conn: sqlite3.Connection,
) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage(
                    "later",
                    sort_order=20,
                    baseline_start="2025-11-01",
                    baseline_end="2025-11-10",
                ),
                _stage("earlier", sort_order=10),
            ],
        },
    )

    pack = export_pack(db_conn)

    assert [node["key"] for node in pack["nodes"]] == ["n1", "n2"]
    assert [node["name"] for node in pack["nodes"]] == ["earlier", "later"]
    assert pack["nodes"][0]["baseline_start"] == "2026-01-01"
    assert pack["nodes"][0]["baseline_end"] == "2026-01-10"
    assert pack["nodes"][1]["baseline_start"] == "2025-11-01"
    assert pack["nodes"][1]["baseline_end"] == "2025-11-10"
    assert pack["nodes"][0]["start"] == "2026-01-01"


def test_ep3_export_preserves_parent_keys_and_links(db_conn: sqlite3.Connection) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage("group", start=None, end=None),
                _stage(
                    "leaf",
                    parent="group",
                    baseline_start="2025-12-01",
                    baseline_end="2025-12-10",
                ),
                _stage("leaf2", parent="group"),
            ],
            "links": [{"from": "leaf", "to": "leaf2", "lag": 0}],
        },
    )
    pack = export_pack(db_conn)

    assert pack["nodes"][0]["parent"] is None
    assert pack["nodes"][1]["parent"] == pack["nodes"][0]["key"]
    assert pack["nodes"][1]["baseline_start"] == "2025-12-01"
    assert len(pack["links"]) == 1
    assert pack["links"][0]["from"] == pack["nodes"][1]["key"]
    assert pack["links"][0]["to"] == pack["nodes"][2]["key"]
    assert pack["links"][0]["lag"] == 0
    assert pack["links"][0]["created_at"]


def test_ep4_subtree_export_uses_existing_parent_number(
    db_conn: sqlite3.Connection,
    existing_group_factory: Any,
) -> None:
    existing_group_factory("5.23")
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [_stage("child", parent="5.23")],
        },
    )

    pack = export_pack(db_conn, result.created_ids["nodes"]["child"])

    assert len(pack["nodes"]) == 1
    assert pack["nodes"][0]["key"] == "n1"
    assert pack["nodes"][0]["parent"] == "5.23"


def test_ep5_subtree_export_omits_links_to_outside_selection(
    db_conn: sqlite3.Connection,
) -> None:
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [_stage("a"), _stage("b")],
            "links": [{"from": "a", "to": "b", "lag": 0}],
        },
    )

    pack = export_pack(db_conn, result.created_ids["nodes"]["a"])

    assert pack["links"] == []


def test_ep6_unknown_object_is_an_explicit_error(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        export_pack(db_conn, "missing")

    assert error.value.code == "NODE_NOT_FOUND"
    assert error.value.exit_code == 3


def test_ep7_export_round_trips_progress_and_custom_fields(db_conn: sqlite3.Connection) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [_stage("a")],
            "progress_log": [
                {"node": "a", "text": "Started", "created_at": "2026-01-02T00:00:00Z"}
            ],
            "custom_fields": [
                {"node": "a", "field_name": "cost", "field_type": "number", "value": "42"}
            ],
        },
        actor="agent",
    )

    pack = export_pack(db_conn)

    assert pack["progress_log"][0]["node"] == "n1"
    assert pack["progress_log"][0]["actor"] == "agent"
    assert pack["progress_log"][0]["text"] == "Started"
    assert pack["custom_fields"] == [
        {"node": "n1", "field_name": "cost", "field_type": "number", "value": "42"}
    ]
