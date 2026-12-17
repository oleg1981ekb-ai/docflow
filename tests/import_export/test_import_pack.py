"""Tests for transactional key-based JSON pack import."""

import importlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from docflow.db.backup import verify_backup
from docflow.import_export import PackError, import_pack


def _stage(
    key: str,
    *,
    parent: str | None = None,
    name: str | None = None,
    start: str | None = "2026-01-01",
    end: str | None = "2026-01-10",
    **extra: Any,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "key": key,
        "parent": parent,
        "name": name or key,
        "node_type": "stage",
    }
    if start is not None:
        node["start"] = start
    if end is not None:
        node["end"] = end
    node.update(extra)
    return node


def _pack(
    nodes: list[dict[str, Any]] | None = None,
    *,
    links: list[dict[str, Any]] | None = None,
    progress_log: list[dict[str, Any]] | None = None,
    custom_fields: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "version": 1,
        "nodes": nodes or [],
        "links": links or [],
        "progress_log": progress_log or [],
        "custom_fields": custom_fields or [],
    }


def _counts(conn: sqlite3.Connection) -> tuple[int, int, int, int, int]:
    return (
        conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM dependencies").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM progress_log").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM custom_fields").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0],
    )


def _backup_dir(conn: sqlite3.Connection) -> Path:
    db_path = Path(conn.execute("PRAGMA database_list").fetchone()[2])
    return db_path.parent / "backups"


def test_ip1_empty_pack_is_noop_without_backup_or_audit(db_conn: sqlite3.Connection) -> None:
    result = import_pack(db_conn, {"version": 1})

    assert result.applied
    assert result.counts == {"nodes": 0, "links": 0, "progress_log": 0, "custom_fields": 0}
    assert result.created_ids == {"nodes": {}}
    assert result.backup_path is None
    assert result.audit_id is None
    assert _counts(db_conn) == (0, 0, 0, 0, 0)


def test_ip2_missing_version_has_machine_readable_error(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, {})

    assert error.value.to_dict() == {
        "code": "PACK_VERSION_REQUIRED",
        "message": "Укажите версию схемы пакета.",
        "field": "version",
        "exit_code": 2,
    }


def test_ip3_unsupported_version_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, {"version": 99})

    assert error.value.code == "UNSUPPORTED_PACK_VERSION"
    assert error.value.exit_code == 2


def test_ip4_imports_spec_pack_under_existing_group(
    db_conn: sqlite3.Connection,
    existing_group_factory: Any,
) -> None:
    parent_id, _ = existing_group_factory("5.23")
    pack = _pack(
        [
            _stage(
                "node-a",
                parent="5.23",
                name="Согласование",
                start="2027-04-01",
                end="2027-04-10",
            ),
            _stage(
                "node-b",
                parent="5.23",
                name="Экспертиза",
                start="2027-04-11",
                end="2027-04-20",
            ),
        ],
        links=[{"from": "node-a", "to": "node-b", "lag": 3}],
    )

    result = import_pack(db_conn, pack)

    ids = result.created_ids["nodes"]
    assert result.applied
    assert result.counts["nodes"] == 2
    assert result.counts["links"] == 1
    assert db_conn.execute(
        "SELECT parent_id, start_date, end_date, baseline_start, baseline_end "
        "FROM nodes WHERE id = ?",
        (ids["node-a"],),
    ).fetchone() == (
        parent_id,
        "2027-04-01",
        "2027-04-10",
        "2027-04-01",
        "2027-04-10",
    )
    assert db_conn.execute("SELECT pred_id, succ_id, lag_days FROM dependencies").fetchone() == (
        ids["node-a"],
        ids["node-b"],
        3,
    )
    assert {
        row[0]
        for row in db_conn.execute(
            "SELECT action FROM audit_log WHERE action IN "
            "('node.imported', 'link.imported', 'pack.imported')"
        )
    } == {"node.imported", "link.imported", "pack.imported"}
    assert result.audit_id is not None


def test_ip4b_null_parent_creates_root_node(db_conn: sqlite3.Connection) -> None:
    result = import_pack(db_conn, _pack([_stage("root")]))
    node_id = result.created_ids["nodes"]["root"]

    assert db_conn.execute("SELECT parent_id FROM nodes WHERE id = ?", (node_id,)).fetchone() == (
        None,
    )


def test_ip4c_nested_keys_are_inserted_parent_first(db_conn: sqlite3.Connection) -> None:
    pack = _pack(
        [
            _stage("leaf", parent="middle"),
            _stage("middle", parent="root", start=None, end=None),
            _stage("root", start=None, end=None),
        ]
    )

    result = import_pack(db_conn, pack)
    ids = result.created_ids["nodes"]

    middle_parent = db_conn.execute(
        "SELECT parent_id FROM nodes WHERE id = ?", (ids["middle"],)
    ).fetchone()
    leaf_parent = db_conn.execute(
        "SELECT parent_id FROM nodes WHERE id = ?", (ids["leaf"],)
    ).fetchone()
    assert middle_parent == (ids["root"],)
    assert leaf_parent == (ids["middle"],)


def test_ip4d_duplicate_key_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1"), _stage("n1")]))

    assert error.value.code == "DUPLICATE_KEY"
    assert error.value.exit_code == 2


def test_ip4e_unknown_parent_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1", parent="nX")]))

    assert error.value.code == "UNKNOWN_PARENT_KEY"


def test_ip4h_existing_leaf_parent_is_rejected(
    db_conn: sqlite3.Connection,
    existing_leaf_factory: Any,
) -> None:
    existing_leaf_factory("5.99")
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("child", parent="5.99")]))

    assert error.value.code == "PARENT_IS_LEAF_STAGE"


def test_ip4_group_stage_with_start_date_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [
                    _stage("parent", start="2026-01-01", end=None),
                    _stage("child", parent="parent"),
                ]
            ),
        )

    assert error.value.code == "GROUP_HAS_DATES"
    assert error.value.field == "start"


def test_ip4q_group_stage_with_baseline_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [
                    _stage("parent", start=None, end=None, baseline_start="2025-01-01"),
                    _stage("child", parent="parent"),
                ]
            ),
        )

    assert error.value.code == "GROUP_HAS_DATES"
    assert error.value.field == "baseline_start"


def test_ip4q2_group_stage_with_baseline_end_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [
                    _stage("parent", start=None, end=None, baseline_end="2025-01-01"),
                    _stage("child", parent="parent"),
                ]
            ),
        )

    assert error.value.code == "GROUP_HAS_DATES"
    assert error.value.field == "baseline_end"


@pytest.mark.parametrize(
    ("start", "end", "field"),
    [
        (None, "2026-01-10", "start"),
        ("2026-01-01", None, "end"),
        (None, None, "start"),
    ],
)
def test_ip4f_leaf_stage_requires_both_dates(
    db_conn: sqlite3.Connection,
    start: str | None,
    end: str | None,
    field: str,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1", start=start, end=end)]))

    assert error.value.code == "MISSING_REQUIRED_FIELD"
    assert error.value.node == "n1"
    assert error.value.field == field


def test_ip4f_validation_checks_required_dates_before_date_format(
    db_conn: sqlite3.Connection,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1", start=None, end="февраль 2027")]))

    assert error.value.code == "MISSING_REQUIRED_FIELD"
    assert error.value.field == "start"


def test_ip4i_document_without_dates_is_allowed(db_conn: sqlite3.Connection) -> None:
    document = {"key": "doc", "parent": None, "node_type": "document", "name": "Drawing"}

    result = import_pack(db_conn, _pack([document]))

    node_id = result.created_ids["nodes"]["doc"]
    assert db_conn.execute(
        "SELECT start_date, end_date, baseline_start, baseline_end FROM nodes WHERE id = ?",
        (node_id,),
    ).fetchone() == (None, None, None, None)


def test_ip4r_non_stage_explicit_baseline_is_preserved(db_conn: sqlite3.Connection) -> None:
    document = {
        "key": "doc",
        "parent": None,
        "node_type": "document",
        "name": "Drawing",
        "baseline_start": "2025-01-01",
        "baseline_end": "2025-02-01",
    }

    result = import_pack(db_conn, _pack([document]))
    node_id = result.created_ids["nodes"]["doc"]

    assert db_conn.execute(
        "SELECT baseline_start, baseline_end FROM nodes WHERE id = ?", (node_id,)
    ).fetchone() == ("2025-01-01", "2025-02-01")


def test_ip4j_invalid_node_type_is_rejected(db_conn: sqlite3.Connection) -> None:
    node = _stage("n1")
    node["node_type"] = "xxx"

    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([node]))

    assert error.value.code == "INVALID_NODE_TYPE"


def test_ip4j_node_type_is_checked_before_other_required_node_fields(
    db_conn: sqlite3.Connection,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack([{"key": "n1", "node_type": "unknown", "parent": None}]),
        )

    assert error.value.code == "INVALID_NODE_TYPE"


def test_ip4e_parent_refs_are_checked_before_node_type(
    db_conn: sqlite3.Connection,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [
                    {
                        "key": "n1",
                        "parent": "missing",
                        "node_type": "unknown",
                        "name": "Node",
                    }
                ]
            ),
        )

    assert error.value.code == "UNKNOWN_PARENT_KEY"


def test_ip4k_invalid_date_format_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1", start="февраль 2027")]))

    assert error.value.code == "INVALID_DATE_FORMAT"


def test_ip4l_end_before_start_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack([_stage("n1", start="2026-06-01", end="2026-01-01")]),
        )

    assert error.value.code == "INVALID_DATE_RANGE"


def test_ip4l_baseline_range_is_checked_before_completion_state(
    db_conn: sqlite3.Connection,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [
                    _stage(
                        "n1",
                        baseline_start="2026-01-11",
                        done_date="2026-01-10",
                    )
                ]
            ),
        )

    assert error.value.code == "INVALID_DATE_RANGE"
    assert error.value.field == "baseline_end"


def test_ip4m_done_date_requires_confirmation(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("n1", done_date="2026-01-10")]))

    assert error.value.code == "INCOMPLETE_DONE"


def test_ip4n_custom_field_type_is_validated(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [_stage("n1")],
                custom_fields=[
                    {"node": "n1", "field_name": "foo", "field_type": "xxx", "value": "bar"}
                ],
            ),
        )

    assert error.value.code == "INVALID_FIELD_TYPE"


def test_ip7_link_uses_package_keys(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
        _pack(
            [_stage("a"), _stage("b")],
            links=[{"from": "a", "to": "b", "lag": 5}],
        ),
    )

    assert db_conn.execute("SELECT pred_id, succ_id, lag_days FROM dependencies").fetchone() == (
        result.created_ids["nodes"]["a"],
        result.created_ids["nodes"]["b"],
        5,
    )


def test_ip8_self_link_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack([_stage("a")], links=[{"from": "a", "to": "a"}]),
        )

    assert error.value.code == "SELF_LINK"


def test_ip9_link_cycle_is_rejected_before_backup(db_conn: sqlite3.Connection) -> None:
    before = _counts(db_conn)
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [_stage("a"), _stage("b")],
                links=[{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
            ),
        )

    assert error.value.code == "CYCLE_DETECTED"
    assert error.value.exit_code == 3
    assert _counts(db_conn) == before
    assert not list(_backup_dir(db_conn).glob("*"))


def test_ip9b_unknown_link_key_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack([_stage("a")], links=[{"from": "a", "to": "nX"}]),
        )

    assert error.value.code == "UNKNOWN_NODE_KEY"


def test_ip10_progress_log_resolves_new_key_and_actor(
    db_conn: sqlite3.Connection,
) -> None:
    result = import_pack(
        db_conn,
        _pack(
            [_stage("a")],
            progress_log=[{"node": "a", "text": "Started", "actor": "ignored"}],
        ),
        actor="agent",
    )

    assert db_conn.execute("SELECT node_id, actor, text FROM progress_log").fetchone() == (
        result.created_ids["nodes"]["a"],
        "agent",
        "Started",
    )
    assert db_conn.execute(
        "SELECT action, actor FROM audit_log WHERE action = 'progress.imported'"
    ).fetchone() == ("progress.imported", "agent")


def test_ip10b_progress_log_resolves_existing_number(
    db_conn: sqlite3.Connection,
    existing_leaf_factory: Any,
) -> None:
    existing_id = existing_leaf_factory("5.99")
    import_pack(
        db_conn,
        _pack(progress_log=[{"node": "5.99", "text": "Updated"}]),
    )

    assert db_conn.execute("SELECT node_id FROM progress_log").fetchone() == (existing_id,)


def test_ip10c_unknown_progress_node_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(progress_log=[{"node": "nX", "text": "Updated"}]),
        )

    assert error.value.code == "UNKNOWN_NODE_KEY"


def test_ip11_custom_field_resolves_new_key(db_conn: sqlite3.Connection) -> None:
    result = import_pack(
        db_conn,
        _pack(
            [_stage("a")],
            custom_fields=[
                {"node": "a", "field_name": "foo", "field_type": "text", "value": "bar"}
            ],
        ),
    )

    assert db_conn.execute(
        "SELECT node_id, field_name, field_type, value FROM custom_fields"
    ).fetchone() == (result.created_ids["nodes"]["a"], "foo", "text", "bar")


def test_ip11b_custom_field_resolves_existing_number(
    db_conn: sqlite3.Connection,
    existing_leaf_factory: Any,
) -> None:
    existing_id = existing_leaf_factory("5.99")
    import_pack(
        db_conn,
        _pack(
            custom_fields=[
                {"node": "5.99", "field_name": "foo", "field_type": "number", "value": "42"}
            ]
        ),
    )

    assert db_conn.execute("SELECT node_id FROM custom_fields").fetchone() == (existing_id,)


def test_ip11c_unknown_custom_field_node_is_rejected(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                custom_fields=[
                    {"node": "nX", "field_name": "foo", "field_type": "text", "value": "bar"}
                ]
            ),
        )

    assert error.value.code == "UNKNOWN_NODE_KEY"


def test_ip11d_custom_type_validation_precedes_link_reference_checks(
    db_conn: sqlite3.Connection,
) -> None:
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [_stage("a"), _stage("b")],
                links=[{"from": "a", "to": "missing"}],
                custom_fields=[
                    {"node": "a", "field_name": "foo", "field_type": "invalid", "value": "x"}
                ],
            ),
        )

    assert error.value.code == "INVALID_FIELD_TYPE"


def test_ip12_bad_link_rolls_back_nodes_and_audit(db_conn: sqlite3.Connection) -> None:
    before = _counts(db_conn)
    with pytest.raises(PackError):
        import_pack(
            db_conn,
            _pack(
                [_stage("a"), _stage("b")],
                links=[{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
            ),
        )

    assert _counts(db_conn) == before


def test_ip13_dry_run_returns_proposed_ids_without_side_effects(
    db_conn: sqlite3.Connection,
) -> None:
    before = _counts(db_conn)
    result = import_pack(db_conn, _pack([_stage("a")]), dry_run=True)

    assert not result.applied
    assert result.counts["nodes"] == 1
    assert result.created_ids["nodes"]["a"]
    assert result.backup_path is None
    assert result.audit_id is None
    assert _counts(db_conn) == before


def test_ip13b_dry_run_uses_the_same_validation_without_backup(
    db_conn: sqlite3.Connection,
) -> None:
    before = _counts(db_conn)
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack([_stage("leaf", start=None)]),
            dry_run=True,
        )

    assert error.value.code == "MISSING_REQUIRED_FIELD"
    assert _counts(db_conn) == before
    assert not _backup_dir(db_conn).exists()


def test_ip14_apply_creates_verified_backup(db_conn: sqlite3.Connection) -> None:
    result = import_pack(db_conn, _pack([_stage("a")]))

    assert result.applied
    assert result.backup_path is not None
    assert verify_backup(result.backup_path)
    assert result.audit_id is not None
    summary = db_conn.execute(
        "SELECT action, payload FROM audit_log WHERE id = ?", (result.audit_id,)
    ).fetchone()
    assert summary is not None
    assert summary[0] == "pack.imported"
    assert json.loads(summary[1])["counts"]["nodes"] == 1


def test_ip15_external_transaction_is_rejected_before_backup(
    db_conn: sqlite3.Connection,
) -> None:
    db_conn.execute(
        "INSERT INTO audit_log (created_at, actor, action, entity_type, entity_id, payload) "
        "VALUES ('2026-01-01T00:00:00Z', 'user', 'seed', 'test', NULL, '{}')"
    )
    assert db_conn.in_transaction

    with pytest.raises(PackError) as error:
        import_pack(db_conn, _pack([_stage("a")]))

    assert error.value.code == "TRANSACTION_ACTIVE"
    backup_dir = _backup_dir(db_conn)
    assert not backup_dir.exists()
    db_conn.rollback()


def test_ip16_all_audit_rows_use_agent_actor(db_conn: sqlite3.Connection) -> None:
    import_pack(
        db_conn,
        _pack(
            [_stage("a"), _stage("b")],
            links=[{"from": "a", "to": "b"}],
            progress_log=[{"node": "a", "text": "Started"}],
            custom_fields=[
                {"node": "a", "field_name": "foo", "field_type": "text", "value": "bar"}
            ],
        ),
        actor="agent",
    )

    assert db_conn.execute("SELECT DISTINCT actor FROM audit_log").fetchall() == [("agent",)]


def test_ip17_default_actor_is_user(db_conn: sqlite3.Connection) -> None:
    import_pack(db_conn, _pack([_stage("a")]))

    assert db_conn.execute("SELECT DISTINCT actor FROM audit_log").fetchall() == [("user",)]


def test_ip18_database_failure_rolls_back_and_keeps_backup(
    db_conn: sqlite3.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _counts(db_conn)
    module = importlib.import_module("docflow.import_export.json_pack")
    write_audit = module.write_audit

    def fail_link_audit(*args: Any, **kwargs: Any) -> Any:
        if kwargs["action"] == "link.imported":
            raise sqlite3.IntegrityError("synthetic failure")
        return write_audit(*args, **kwargs)

    monkeypatch.setattr(module, "write_audit", fail_link_audit)
    with pytest.raises(PackError) as error:
        import_pack(
            db_conn,
            _pack(
                [_stage("a"), _stage("b")],
                links=[{"from": "a", "to": "b"}],
            ),
        )

    assert error.value.code == "OPERATION_ERROR"
    assert _counts(db_conn) == before
    backup_dir = Path(db_conn.execute("PRAGMA database_list").fetchone()[2]).parent / "backups"
    assert len(list(backup_dir.glob("docflow-*.db.bak"))) == 1
