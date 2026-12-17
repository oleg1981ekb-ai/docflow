"""Tests for stable JSON pack error representations."""

import sqlite3
from typing import Any

import pytest

from docflow.import_export import PackError, import_pack
from docflow.import_export.errors import ERROR_EXIT_CODES, pack_error


def _stage(key: str, **values: Any) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": None,
        "node_type": "stage",
        "name": key,
        "start": "2026-01-01",
        "end": "2026-01-10",
    }
    node.update(values)
    return node


def test_ie1_error_without_node_or_field_omits_optional_keys() -> None:
    error = pack_error("PACK_VERSION_REQUIRED", "Version is required.", field="version")

    assert error.to_dict() == {
        "code": "PACK_VERSION_REQUIRED",
        "message": "Version is required.",
        "field": "version",
        "exit_code": 2,
    }


def test_ie2_error_with_node_and_field_has_flat_shape() -> None:
    error = pack_error(
        "GROUP_HAS_DATES",
        "group stage must have no own dates or baseline",
        node="node-a",
        field="baseline_start",
    )

    assert error.to_dict() == {
        "code": "GROUP_HAS_DATES",
        "message": "group stage must have no own dates or baseline",
        "node": "node-a",
        "field": "baseline_start",
        "exit_code": 2,
    }


def test_ie3_group_dates_use_error_shape_from_spec_rule(db_conn: sqlite3.Connection) -> None:
    pack = {
        "version": 1,
        "nodes": [
            _stage("node-a", start="2026-01-01"),
            _stage("node-b", parent="node-a"),
        ],
    }

    with pytest.raises(PackError) as error:
        import_pack(db_conn, pack)

    assert error.value.to_dict() == {
        "code": "GROUP_HAS_DATES",
        "message": "group stage must have no own dates or baseline",
        "node": "node-a",
        "field": "start",
        "exit_code": 2,
    }


def test_ie4_cycle_error_uses_spec_code_and_exit_code(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            {
                "version": 1,
                "nodes": [_stage("node-a"), _stage("node-b")],
                "links": [
                    {"from": "node-a", "to": "node-b"},
                    {"from": "node-b", "to": "node-a"},
                ],
            },
        )

    assert error.value.code == "CYCLE_DETECTED"
    assert error.value.node in {"node-a", "node-b"}
    assert error.value.to_dict() == {
        "code": "CYCLE_DETECTED",
        "message": "Обнаружен цикл зависимостей",
        "node": error.value.node,
        "exit_code": 3,
    }


def test_ie5_every_registered_error_has_valid_exit_code() -> None:
    assert set(ERROR_EXIT_CODES.values()) <= {0, 1, 2, 3}


def test_ie6_unknown_error_code_is_not_silently_defaulted() -> None:
    with pytest.raises(ValueError, match="Unknown pack error code"):
        pack_error("NOT_REGISTERED", "Unknown")
