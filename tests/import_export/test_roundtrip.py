"""Round-trip tests for package import and export."""

import sqlite3
from pathlib import Path
from typing import Any

from docflow.db.connection import open_db
from docflow.db.runner import apply_migrations
from docflow.import_export import export_pack, import_pack


def _stage(
    key: str,
    *,
    start: str = "2027-04-01",
    end: str = "2027-04-10",
    **extra: Any,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": None,
        "node_type": "stage",
        "name": key,
        "start": start,
        "end": end,
    }
    node.update(extra)
    return node


def _second_database(tmp_path: Path) -> sqlite3.Connection:
    target_dir = tmp_path / "second-database"
    target_dir.mkdir()
    conn = open_db(target_dir / "roundtrip-target.db")
    apply_migrations(conn, backup=False)
    return conn


def test_rt1_revised_baseline_survives_export_and_import(
    db_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage(
                    "n1",
                    start="2027-04-01",
                    end="2027-04-10",
                    baseline_start="2027-03-15",
                    baseline_end="2027-03-31",
                )
            ],
        },
    )
    exported = export_pack(db_conn)
    target = _second_database(tmp_path)
    try:
        import_pack(target, exported)

        assert target.execute(
            "SELECT start_date, end_date, baseline_start, baseline_end FROM nodes"
        ).fetchone() == ("2027-04-01", "2027-04-10", "2027-03-15", "2027-03-31")
    finally:
        target.close()


def test_rt2_spec_pack_defaults_leaf_baseline_and_exports_it(
    db_conn: sqlite3.Connection,
) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage("node-a", name="Согласование"),
                _stage("node-b", name="Экспертиза", start="2027-04-11", end="2027-04-20"),
            ],
            "links": [{"from": "node-a", "to": "node-b", "lag": 3}],
        },
    )

    pack = export_pack(db_conn)

    assert pack["nodes"][0]["baseline_start"] == pack["nodes"][0]["start"]
    assert pack["nodes"][0]["baseline_end"] == pack["nodes"][0]["end"]
    assert pack["nodes"][1]["baseline_start"] == pack["nodes"][1]["start"]
    assert pack["nodes"][1]["baseline_end"] == pack["nodes"][1]["end"]


def test_rt3_round_trip_preserves_links_progress_and_custom_fields(
    db_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [_stage("first"), _stage("second", start="2027-04-11", end="2027-04-20")],
            "links": [{"from": "first", "to": "second", "lag": -2}],
            "progress_log": [{"node": "first", "text": "Started"}],
            "custom_fields": [
                {"node": "second", "field_name": "cost", "field_type": "number", "value": "42"}
            ],
        },
        actor="agent",
    )
    exported = export_pack(db_conn)
    target = _second_database(tmp_path)
    try:
        import_pack(target, exported, actor="agent")

        assert target.execute("SELECT lag_days FROM dependencies").fetchone() == (-2,)
        assert target.execute("SELECT text, actor FROM progress_log").fetchone() == (
            "Started",
            "agent",
        )
        assert target.execute(
            "SELECT field_name, field_type, value FROM custom_fields"
        ).fetchone() == ("cost", "number", "42")
    finally:
        target.close()


def test_rt4_round_trip_regenerates_internal_ids_but_preserves_references(
    db_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    source = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {"key": "group", "parent": None, "node_type": "stage", "name": "Group"},
                _stage("leaf", parent="group"),
            ],
        },
    )
    source_id = source.created_ids["nodes"]["leaf"]
    exported = export_pack(db_conn)
    target = _second_database(tmp_path)
    try:
        imported = import_pack(target, exported)
        target_id = imported.created_ids["nodes"][exported["nodes"][1]["key"]]

        assert target_id != source_id
        parent = target.execute("SELECT parent_id FROM nodes WHERE id = ?", (target_id,)).fetchone()
        assert parent == (imported.created_ids["nodes"][exported["nodes"][0]["key"]],)
    finally:
        target.close()
