"""Tests for read-only JSON serializers."""

import sqlite3
from datetime import date, timedelta
from typing import Any

import pytest

from docflow.import_export import (
    PackError,
    import_pack,
    serialize_due,
    serialize_find,
    serialize_history,
    serialize_link,
    serialize_log,
    serialize_node,
    serialize_object,
    serialize_progress,
)


def _stage(key: str, *, start: str, end: str, **extra: Any) -> dict[str, Any]:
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


def test_js1_serialize_node_includes_effective_dates(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {"key": "group", "parent": None, "node_type": "stage", "name": "Group"},
                _stage("first", start="2026-01-02", end="2026-01-10", parent="group"),
                _stage("second", start="2026-01-01", end="2026-01-12", parent="group"),
            ],
        },
    )
    group_id = result.created_ids["nodes"]["group"]

    payload = serialize_node(db_conn, group_id)

    assert payload["is_group"] is True
    assert payload["effective_start"] == "2026-01-01"
    assert payload["effective_end"] == "2026-01-12"
    assert payload["start_date"] is None


def test_js2_serialize_object_returns_tree_and_related_records(
    db_conn: sqlite3.Connection,
) -> None:
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {"key": "group", "parent": None, "node_type": "stage", "name": "Group"},
                _stage("a", start="2026-01-01", end="2026-01-10", parent="group"),
                _stage("b", start="2026-01-02", end="2026-01-11", parent="group"),
            ],
            "links": [{"from": "a", "to": "b", "lag": 2}],
            "progress_log": [{"node": "a", "text": "Started"}],
            "custom_fields": [
                {"node": "b", "field_name": "cost", "field_type": "number", "value": "42"}
            ],
        },
    )

    payload = serialize_object(db_conn, result.created_ids["nodes"]["group"])

    assert payload["root"]["name"] == "Group"
    assert {child["name"] for child in payload["root"]["children"]} == {"a", "b"}
    assert len(payload["dependencies"]) == 1
    assert payload["dependencies"][0]["lag_days"] == 2
    assert len(payload["progress_log"]) == 1
    assert payload["custom_fields"][0]["value"] == "42"


def test_js3_due_orders_overdue_before_upcoming_and_filters_other_states(
    db_conn: sqlite3.Connection,
) -> None:
    today = date.today()
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage(
                    "overdue",
                    start=(today - timedelta(days=4)).isoformat(),
                    end=(today - timedelta(days=1)).isoformat(),
                ),
                _stage(
                    "upcoming",
                    start=today.isoformat(),
                    end=(today + timedelta(days=3)).isoformat(),
                ),
                _stage(
                    "excluded",
                    start=(today - timedelta(days=2)).isoformat(),
                    end=(today - timedelta(days=1)).isoformat(),
                    is_excluded=True,
                ),
                _stage(
                    "done",
                    start=(today - timedelta(days=3)).isoformat(),
                    end=(today - timedelta(days=1)).isoformat(),
                    done_date=(today - timedelta(days=1)).isoformat(),
                    confirmation="confirmed",
                ),
                _stage(
                    "far",
                    start=today.isoformat(),
                    end=(today + timedelta(days=10)).isoformat(),
                ),
            ],
        },
    )

    due = serialize_due(db_conn, days=7)

    assert [item["id"] for item in due] == [
        result.created_ids["nodes"]["overdue"],
        result.created_ids["nodes"]["upcoming"],
    ]
    assert due[0]["days_remaining"] == -1
    assert due[1]["days_remaining"] == 3


def test_js4_due_rejects_negative_days(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        serialize_due(db_conn, days=-1)

    assert error.value.code == "MISSING_REQUIRED_FIELD"


def test_js5_find_is_case_insensitive_and_number_sorted(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage(
                    "ten",
                    start="2026-01-01",
                    end="2026-01-10",
                    name="Needle ten",
                    number="5.10",
                ),
                _stage(
                    "two",
                    start="2026-01-01",
                    end="2026-01-10",
                    name="Needle two",
                    number="5.2",
                ),
            ],
        },
    )

    found = serialize_find(db_conn, "NEEDLE")

    assert [item["id"] for item in found] == [
        result.created_ids["nodes"]["two"],
        result.created_ids["nodes"]["ten"],
    ]
    with pytest.raises(PackError) as error:
        serialize_find(db_conn, " ")
    assert error.value.code == "MISSING_REQUIRED_FIELD"


def test_js6_log_history_and_entity_serializers(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                _stage("a", start="2026-01-01", end="2026-01-10"),
                _stage("b", start="2026-01-01", end="2026-01-10"),
            ],
            "links": [{"from": "a", "to": "b", "lag": 1}],
            "progress_log": [{"node": "a", "text": "Started"}],
        },
        actor="agent",
    )
    node_id = result.created_ids["nodes"]["a"]
    link_id = db_conn.execute("SELECT id FROM dependencies").fetchone()[0]
    progress_id = db_conn.execute("SELECT id FROM progress_log").fetchone()[0]

    assert serialize_log(db_conn)[0]["text"] == "Started"
    assert serialize_log(db_conn, node_id)[0]["actor"] == "agent"
    assert serialize_history(db_conn, "node", node_id)[0]["payload"]["key"] == "a"
    assert serialize_link(db_conn, link_id)["lag_days"] == 1
    assert serialize_progress(db_conn, progress_id)["text"] == "Started"


@pytest.mark.parametrize(
    ("serializer", "args", "code"),
    [
        (serialize_node, ("missing",), "NODE_NOT_FOUND"),
        (serialize_object, ("missing",), "NODE_NOT_FOUND"),
        (serialize_link, ("missing",), "LINK_NOT_FOUND"),
        (serialize_progress, ("missing",), "PROGRESS_NOT_FOUND"),
        (serialize_find, ("",), "MISSING_REQUIRED_FIELD"),
    ],
)
def test_js7_read_serializers_return_explicit_missing_input_errors(
    db_conn: sqlite3.Connection,
    serializer: Any,
    args: tuple[str, ...],
    code: str,
) -> None:
    with pytest.raises(PackError) as error:
        serializer(db_conn, *args)

    assert error.value.code == code


def _prepare_no_number_siblings(db_conn: sqlite3.Connection) -> dict[str, str]:
    result = import_pack(
        db_conn,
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
                _stage("alpha", parent="obj", number=None, start="2027-04-01", end="2027-04-10"),
                _stage("omega", parent="obj", number=None, start="2027-04-01", end="2027-04-10"),
            ],
        },
    )
    ids = {str(row[0]): str(row[1]) for row in db_conn.execute("SELECT id, name FROM nodes")}
    alpha_id = next(node_id for node_id, name in ids.items() if name == "alpha")
    omega_id = next(node_id for node_id, name in ids.items() if name == "omega")
    db_conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("aaa-node", alpha_id))
    db_conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("zzz-node", omega_id))
    db_conn.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-02T00:00:00Z", "aaa-node"),
    )
    db_conn.execute(
        "UPDATE nodes SET sort_order = 0, created_at = ? WHERE id = ?",
        ("2027-01-01T00:00:00Z", "zzz-node"),
    )
    db_conn.commit()
    return result.created_ids["nodes"]


def test_js8_find_without_number_uses_creation_order(db_conn: sqlite3.Connection) -> None:
    _prepare_no_number_siblings(db_conn)

    found = serialize_find(db_conn, "a")

    assert [item["name"] for item in found] == ["omega", "alpha"]


def test_js9_serialize_object_children_are_canonical(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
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
                _stage("c2", parent="obj", number="5.2", start="2027-04-01", end="2027-04-10"),
                _stage("c9", parent="obj", number="5.9", start="2027-04-01", end="2027-04-10"),
                _stage("c10", parent="obj", number="5.10", start="2027-04-01", end="2027-04-10"),
                _stage("zzz", parent="obj", number=None, start="2027-04-01", end="2027-04-10"),
            ],
        },
    )
    zzz_id = result.created_ids["nodes"]["zzz"]
    db_conn.execute(
        "UPDATE nodes SET sort_order = 0, created_at = '2026-01-01T00:00:00Z' WHERE id = ?",
        (zzz_id,),
    )

    payload = serialize_object(db_conn, result.created_ids["nodes"]["obj"])

    assert [child["number"] for child in payload["root"]["children"]] == [
        "5.2",
        "5.9",
        "5.10",
        None,
    ]
    assert payload["root"]["children"][-1]["name"] == "zzz"
