"""Проверки операций над узлами."""

import inspect
import json
import sqlite3

import pytest

from docflow.operations import (
    OperationError,
    is_group,
    link_create,
    node_baseline_revise,
    node_create,
    node_delete,
    node_done,
    node_exclude,
    node_group_preview,
    node_include,
    node_renumber,
    node_undone,
    node_update,
    progress_add,
)


def _create_stage(
    conn: sqlite3.Connection,
    name: str,
    *,
    parent_id: str | None = None,
    number: str | None = None,
    confirm_group: bool = False,
    transfer_incoming: str = "move",
) -> str:
    if parent_id is None and number is None:
        created = conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE action IN ('node.create', 'node.group_form')"
        ).fetchone()
        number = str(int(created[0]) + 1)
    result = node_create(
        conn,
        name=name,
        node_type="stage",
        parent_id=parent_id,
        number=number,
        start_date="2026-03-01",
        end_date="2026-03-05",
        confirm_group=confirm_group,
        transfer_incoming=transfer_incoming,
    )
    assert result.entity_id is not None
    return result.entity_id


def _node(conn: sqlite3.Connection, node_id: str) -> dict[str, object]:
    cursor = conn.execute(
        "SELECT id, parent_id, node_type, number, name, sort_order, is_excluded, "
        "manual_override, start_date, end_date, baseline_start, baseline_end, done_date, "
        "confirmation FROM nodes WHERE id = ?",
        (node_id,),
    )
    row = cursor.fetchone()
    assert row is not None
    return dict(zip((column[0] for column in cursor.description or ()), row, strict=True))


def _last_audit(conn: sqlite3.Connection) -> tuple[str, str | None]:
    row = conn.execute("SELECT action, payload FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    assert row is not None
    return str(row[0]), row[1]


def test_n1_node_create_sets_baseline_order_and_audit(db_conn: sqlite3.Connection) -> None:
    result = node_create(
        db_conn,
        name="Stage",
        node_type="stage",
        number="1",
        start_date="01.03.2026",
        end_date="05.03.2026",
    )
    assert result.entity_id is not None
    node = _node(db_conn, result.entity_id)
    assert node["baseline_start"] == "2026-03-01"
    assert node["baseline_end"] == "2026-03-05"
    assert node["sort_order"] == 0
    assert node["number"] == "1"
    assert _last_audit(db_conn)[0] == "node.create"


def test_n2_node_create_increments_order_under_a_group(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    first_id = _create_stage(db_conn, "First child", parent_id=parent_id, confirm_group=True)
    second_id = _create_stage(db_conn, "Second child", parent_id=parent_id)

    assert is_group(db_conn, parent_id)
    assert _node(db_conn, first_id)["sort_order"] == 0
    assert _node(db_conn, second_id)["sort_order"] == 1
    assert _node(db_conn, second_id)["number"] == "1#2"


def test_n3_leaf_parent_requires_group_preview_confirmation(
    db_conn: sqlite3.Connection,
) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    before_audit = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()
    before_nodes = db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone()

    with pytest.raises(OperationError) as error:
        _create_stage(db_conn, "Child", parent_id=parent_id)

    assert error.value.code == "GROUP_PREVIEW_REQUIRED"
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == before_audit
    assert db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == before_nodes


def test_n4_node_update_does_not_change_dates_and_audits_changes(
    db_conn: sqlite3.Connection,
) -> None:
    node_id = _create_stage(db_conn, "Before")
    node_update(db_conn, node_id, name="After", executor="A", internal_note="Private")

    node = _node(db_conn, node_id)
    assert node["name"] == "After"
    assert node["start_date"] == "2026-03-01"
    assert node["end_date"] == "2026-03-05"
    assert _last_audit(db_conn)[0] == "node.update"


def test_n5_node_done_records_completion(db_conn: sqlite3.Connection) -> None:
    node_id = _create_stage(db_conn, "Stage")
    node_done(db_conn, node_id, "05.03.2026", "act 1")
    node = _node(db_conn, node_id)
    assert node["done_date"] == "2026-03-05"
    assert node["confirmation"] == "act 1"
    assert _last_audit(db_conn)[0] == "node.done"


def test_n6_node_done_twice_raises_already_done(db_conn: sqlite3.Connection) -> None:
    node_id = _create_stage(db_conn, "Stage")
    node_done(db_conn, node_id, "2026-03-05", "act 1")

    with pytest.raises(OperationError) as error:
        node_done(db_conn, node_id, "2026-03-05", "act 2")

    assert error.value.code == "ALREADY_DONE"


def test_n7_node_undone_clears_completion_and_records_reason(
    db_conn: sqlite3.Connection,
) -> None:
    node_id = _create_stage(db_conn, "Stage")
    node_done(db_conn, node_id, "2026-03-05", "act 1")
    node_undone(db_conn, node_id, "Date entered incorrectly")

    node = _node(db_conn, node_id)
    action, payload_text = _last_audit(db_conn)
    assert node["done_date"] is None
    assert node["confirmation"] is None
    assert action == "node.undone"
    assert json.loads(payload_text or "{}")["reason"] == "Date entered incorrectly"


def test_n8_node_exclude_and_include_are_audited(db_conn: sqlite3.Connection) -> None:
    node_id = _create_stage(db_conn, "Stage")
    node_exclude(db_conn, node_id)
    assert _node(db_conn, node_id)["is_excluded"] == 1
    assert _last_audit(db_conn)[0] == "node.exclude"

    node_include(db_conn, node_id)
    assert _node(db_conn, node_id)["is_excluded"] == 0
    assert _last_audit(db_conn)[0] == "node.include"


def test_n9_node_delete_removes_leaf_and_keeps_audit(db_conn: sqlite3.Connection) -> None:
    node_id = _create_stage(db_conn, "Stage")
    prior_audits = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    node_delete(db_conn, node_id)

    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (node_id,)).fetchone() is None
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == prior_audits + 1
    assert _last_audit(db_conn)[0] == "node.delete"


def test_n10_node_delete_rejects_executed_descendant(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    child_id = _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)
    node_done(db_conn, child_id, "2026-03-05", "act 1")

    with pytest.raises(OperationError) as error:
        node_delete(db_conn, parent_id)

    assert error.value.code == "HAS_DONE_CHILDREN"
    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (parent_id,)).fetchone()
    assert db_conn.execute("SELECT 1 FROM nodes WHERE id = ?", (child_id,)).fetchone()


def test_n11_node_delete_removes_entire_group_in_one_audit(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    first_id = _create_stage(db_conn, "First", parent_id=parent_id, confirm_group=True)
    second_id = _create_stage(db_conn, "Second", parent_id=parent_id)
    before = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    node_delete(db_conn, parent_id)

    assert db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == (0,)
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before + 1
    payload = json.loads(_last_audit(db_conn)[1] or "{}")
    assert {node["id"] for node in payload["snapshot"]["nodes"]} == {
        parent_id,
        first_id,
        second_id,
    }


def test_n12_node_create_rejects_invalid_node_type(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        node_create(db_conn, name="Bad", node_type="group")

    assert error.value.code == "INVALID_NODE_TYPE"


def test_n13_node_update_rejects_missing_node(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        node_update(db_conn, "missing", name="New")

    assert error.value.code == "NODE_NOT_FOUND"


def test_n14_node_baseline_revise_requires_reason_and_audits_it(
    db_conn: sqlite3.Connection,
) -> None:
    node_id = _create_stage(db_conn, "Stage")
    node_baseline_revise(db_conn, node_id, "2026-03-02", "2026-03-08", "Approved change")

    node = _node(db_conn, node_id)
    action, payload_text = _last_audit(db_conn)
    assert node["baseline_start"] == "2026-03-02"
    assert node["baseline_end"] == "2026-03-08"
    assert action == "node.baseline_revise"
    assert json.loads(payload_text or "{}")["reason"] == "Approved change"


def test_n15_confirm_group_false_rolls_back_without_audit(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    before_nodes = db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone()
    before_audits = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()

    with pytest.raises(OperationError) as error:
        node_create(
            db_conn,
            name="Child",
            node_type="stage",
            parent_id=parent_id,
            start_date="2026-03-06",
            end_date="2026-03-10",
        )

    assert error.value.code == "GROUP_PREVIEW_REQUIRED"
    assert db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == before_nodes
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == before_audits


def test_n16_group_preview_is_read_only_and_lists_links(db_conn: sqlite3.Connection) -> None:
    predecessor_id = _create_stage(db_conn, "Predecessor")
    parent_id = _create_stage(db_conn, "Parent")
    successor_id = _create_stage(db_conn, "Successor")
    incoming_id = node_create_link_id(db_conn, predecessor_id, parent_id)
    outgoing_id = node_create_link_id(db_conn, parent_id, successor_id)
    before_nodes = db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone()
    before_audits = db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()

    preview = node_group_preview(db_conn, parent_id)

    assert preview.will_clear["start_date"] == "2026-03-01"
    assert preview.incoming_links[0]["id"] == incoming_id
    assert preview.outgoing_links[0]["id"] == outgoing_id
    assert preview.transfer_incoming == "move"
    assert db_conn.execute("SELECT COUNT(*) FROM nodes").fetchone() == before_nodes
    assert db_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone() == before_audits


def node_create_link_id(
    conn: sqlite3.Connection,
    pred_id: str,
    succ_id: str,
) -> str:
    from docflow.operations import link_create

    result = link_create(conn, pred_id, succ_id)
    assert result.entity_id is not None
    return result.entity_id


def test_n17_group_form_moves_incoming_and_preserves_outgoing_links(
    db_conn: sqlite3.Connection,
) -> None:
    predecessor_id = _create_stage(db_conn, "Predecessor")
    parent_id = _create_stage(db_conn, "Parent")
    successor_id = _create_stage(db_conn, "Successor")
    incoming_id = node_create_link_id(db_conn, predecessor_id, parent_id)
    outgoing_id = node_create_link_id(db_conn, parent_id, successor_id)
    db_conn.execute("UPDATE nodes SET manual_override = 1 WHERE id = ?", (parent_id,))

    child_id = _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)

    parent = _node(db_conn, parent_id)
    assert parent["start_date"] is None
    assert parent["baseline_start"] is None
    assert parent["manual_override"] == 0
    assert db_conn.execute(
        "SELECT succ_id FROM dependencies WHERE id = ?", (incoming_id,)
    ).fetchone() == (child_id,)
    assert db_conn.execute(
        "SELECT pred_id FROM dependencies WHERE id = ?", (outgoing_id,)
    ).fetchone() == (parent_id,)
    assert _last_audit(db_conn)[0] == "node.group_form"


def test_n18_group_form_can_delete_incoming_links(db_conn: sqlite3.Connection) -> None:
    predecessor_id = _create_stage(db_conn, "Predecessor")
    parent_id = _create_stage(db_conn, "Parent")
    incoming_id = node_create_link_id(db_conn, predecessor_id, parent_id)

    child_id = _create_stage(
        db_conn,
        "Child",
        parent_id=parent_id,
        confirm_group=True,
        transfer_incoming="delete",
    )

    assert (
        db_conn.execute("SELECT 1 FROM dependencies WHERE id = ?", (incoming_id,)).fetchone()
        is None
    )
    payload = json.loads(_last_audit(db_conn)[1] or "{}")
    assert payload["links_deleted"][0]["id"] == incoming_id
    assert db_conn.execute("SELECT parent_id FROM nodes WHERE id = ?", (child_id,)).fetchone() == (
        parent_id,
    )


def test_n19_done_parent_cannot_become_group(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    node_done(db_conn, parent_id, "2026-03-05", "act 1")

    with pytest.raises(OperationError) as error:
        _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)

    assert error.value.code == "DONE_PARENT_CANNOT_BE_GROUP"


def test_n20_excluded_parent_cannot_become_group(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    node_exclude(db_conn, parent_id)

    with pytest.raises(OperationError) as error:
        _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)

    assert error.value.code == "EXCLUDED_PARENT_CANNOT_BE_GROUP"


def test_n21_renumber_leaves_descendant_number_unchanged(
    db_conn: sqlite3.Connection,
) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    child_id = _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)
    child_number = _node(db_conn, child_id)["number"]
    result = node_renumber(db_conn, parent_id, "12")

    assert _node(db_conn, parent_id)["number"] == "12"
    assert _node(db_conn, child_id)["number"] == child_number
    assert child_number == "1#1"
    assert result.entity_id == parent_id
    assert _last_audit(db_conn)[0] == "node.renumber"


def test_n22_node_update_does_not_expose_number_parameter() -> None:
    assert "number" not in inspect.signature(node_update).parameters


def test_n23_is_group_distinguishes_group_and_leaf(db_conn: sqlite3.Connection) -> None:
    parent_id = _create_stage(db_conn, "Parent")
    assert not is_group(db_conn, parent_id)
    _create_stage(db_conn, "Child", parent_id=parent_id, confirm_group=True)
    assert is_group(db_conn, parent_id)


def test_create_does_not_reuse_number_after_delete_or_undo(db_conn: sqlite3.Connection) -> None:
    first_id = _create_stage(db_conn, "First")
    first_number = _node(db_conn, first_id)["number"]
    node_delete(db_conn, first_id)
    second_id = _create_stage(db_conn, "Second")

    assert first_number == "1"
    assert _node(db_conn, second_id)["number"] == "2"


def test_node_create_rejects_invalid_date_range(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        node_create(
            db_conn,
            name="Stage",
            node_type="stage",
            number="1",
            start_date="2026-03-05",
            end_date="2026-03-01",
        )
    assert error.value.code == "INVALID_DATE_RANGE"


def test_node_create_rejects_non_stage_parent(db_conn: sqlite3.Connection) -> None:
    doc = node_create(db_conn, name="Doc", node_type="document", number="1")
    assert doc.entity_id is not None
    with pytest.raises(OperationError) as error:
        node_create(
            db_conn,
            name="Child",
            node_type="document",
            parent_id=doc.entity_id,
        )
    assert error.value.code == "INVALID_PARENT_TYPE"


def test_n24_node_delete_audit_contains_full_snapshot(db_conn: sqlite3.Connection) -> None:
    parent = _create_stage(db_conn, "Parent")
    first = _create_stage(db_conn, "First", parent_id=parent, confirm_group=True)
    second = _create_stage(db_conn, "Second", parent_id=parent)
    grandchild = _create_stage(db_conn, "Grandchild", parent_id=first, confirm_group=True)
    predecessor = _create_stage(db_conn, "Predecessor")
    successor = _create_stage(db_conn, "Successor")
    link_create(db_conn, predecessor, second)
    link_create(db_conn, second, grandchild)
    link_create(db_conn, grandchild, successor)
    progress_add(db_conn, second, "Started")
    db_conn.execute(
        "INSERT INTO custom_fields (id, node_id, field_name, field_type, value) "
        "VALUES ('custom-1', ?, 'reference', 'text', 'A-1')",
        (second,),
    )

    node_delete(db_conn, parent)

    payload = json.loads(_last_audit(db_conn)[1] or "{}")
    snapshot = payload["snapshot"]
    assert payload["subtree_ids"] == [node["id"] for node in snapshot["nodes"]]
    assert set(snapshot) == {"nodes", "dependencies", "progress_log", "custom_fields"}
    assert len(snapshot["nodes"]) == 4
    assert len(snapshot["dependencies"]) == 3
    assert len(snapshot["progress_log"]) == 1
    assert len(snapshot["custom_fields"]) == 1


def test_n25_node_delete_rolls_back_if_dependency_delete_fails(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _create_stage(db_conn, "Parent")
    child = _create_stage(db_conn, "Child", parent_id=parent, confirm_group=True)
    external = _create_stage(db_conn, "External")
    link_create(db_conn, child, external)
    progress_add(db_conn, child, "Started")
    db_conn.execute(
        "INSERT INTO custom_fields (id, node_id, field_name, field_type, value) "
        "VALUES ('custom-rollback', ?, 'reference', 'text', 'A-2')",
        (child,),
    )
    before_nodes = db_conn.execute("SELECT id, parent_id FROM nodes ORDER BY id").fetchall()
    before_links = db_conn.execute("SELECT id, pred_id, succ_id FROM dependencies").fetchall()
    before_progress = db_conn.execute("SELECT id, node_id, text FROM progress_log").fetchall()
    before_fields = db_conn.execute(
        "SELECT id, node_id, field_name, value FROM custom_fields"
    ).fetchall()
    before_audits = db_conn.execute("SELECT id, action FROM audit_log").fetchall()
    db_conn.execute(
        "CREATE TRIGGER fail_dependency_delete BEFORE DELETE ON dependencies "
        "BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
    )

    with pytest.raises(sqlite3.IntegrityError):
        node_delete(db_conn, parent)

    assert db_conn.execute("SELECT id, parent_id FROM nodes ORDER BY id").fetchall() == before_nodes
    assert (
        db_conn.execute("SELECT id, pred_id, succ_id FROM dependencies").fetchall() == before_links
    )
    assert (
        db_conn.execute("SELECT id, node_id, text FROM progress_log").fetchall() == before_progress
    )
    assert (
        db_conn.execute("SELECT id, node_id, field_name, value FROM custom_fields").fetchall()
        == before_fields
    )
    assert db_conn.execute("SELECT id, action FROM audit_log").fetchall() == before_audits


def test_n26_top_level_node_requires_number(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(OperationError) as error:
        node_create(db_conn, name="Document", node_type="document")

    assert error.value.code == "NUMBER_REQUIRED"


def test_n27_top_level_number_is_explicit_and_not_unique(db_conn: sqlite3.Connection) -> None:
    first = node_create(db_conn, name="First", node_type="document", number="5.23.1")
    second = node_create(db_conn, name="Second", node_type="document", number="5.23.1")

    assert first.entity_id != second.entity_id
    assert db_conn.execute("SELECT number FROM nodes ORDER BY name").fetchall() == [
        ("5.23.1",),
        ("5.23.1",),
    ]


def test_n28_child_number_is_automatic(db_conn: sqlite3.Connection) -> None:
    parent = _create_stage(db_conn, "Parent", number="5.23.1")

    with pytest.raises(OperationError) as error:
        node_create(
            db_conn,
            name="Child",
            node_type="stage",
            parent_id=parent,
            number="ignored",
            start_date="2026-03-01",
            end_date="2026-03-05",
            confirm_group=True,
        )

    assert error.value.code == "NUMBER_AUTO_FOR_CHILD"
    assert not is_group(db_conn, parent)


def test_n29_child_number_indexes_are_not_reused_after_delete(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _create_stage(db_conn, "Parent", number="5.23.1")
    first = _create_stage(db_conn, "First", parent_id=parent, confirm_group=True)
    second = _create_stage(db_conn, "Second", parent_id=parent)
    assert _node(db_conn, first)["number"] == "5.23.1#1"
    assert _node(db_conn, second)["number"] == "5.23.1#2"

    node_delete(db_conn, first)
    third = _create_stage(db_conn, "Third", parent_id=parent)

    assert _node(db_conn, third)["number"] == "5.23.1#3"


def test_n30_renumber_does_not_cascade_to_children(db_conn: sqlite3.Connection) -> None:
    parent = _create_stage(db_conn, "Parent", number="5.23.1")
    child = _create_stage(db_conn, "Child", parent_id=parent, confirm_group=True)

    node_renumber(db_conn, parent, "5.23.2")

    assert _node(db_conn, parent)["number"] == "5.23.2"
    assert _node(db_conn, child)["number"] == "5.23.1#1"


def test_n31_delete_last_child_restores_group_form_dates(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _create_stage(db_conn, "Parent")
    child = _create_stage(db_conn, "Child", parent_id=parent, confirm_group=True)
    group_form_id = db_conn.execute(
        "SELECT id FROM audit_log WHERE action = 'node.group_form' ORDER BY id DESC LIMIT 1"
    ).fetchone()[0]

    node_delete(db_conn, child)

    parent_dates = db_conn.execute(
        "SELECT start_date, end_date, baseline_start, baseline_end FROM nodes WHERE id = ?",
        (parent,),
    ).fetchone()
    assert parent_dates == ("2026-03-01", "2026-03-05", "2026-03-01", "2026-03-05")
    group_unform = db_conn.execute(
        "SELECT id, payload FROM audit_log WHERE action = 'node.group_unform'"
    ).fetchone()
    assert group_unform is not None
    group_unform_id, group_unform_text = group_unform
    group_unform_payload = json.loads(group_unform_text)
    assert group_unform_payload["restored"] == {
        "start_date": "2026-03-01",
        "end_date": "2026-03-05",
        "baseline_start": "2026-03-01",
        "baseline_end": "2026-03-05",
    }
    assert group_unform_payload["source_group_form_audit_id"] == group_form_id
    delete_payload = json.loads(
        db_conn.execute(
            "SELECT payload FROM audit_log WHERE action = 'node.delete' ORDER BY id DESC LIMIT 1"
        ).fetchone()[0]
    )
    assert delete_payload["post_delete"] == {
        "parent_id": parent,
        "group_unform_audit_id": group_unform_id,
    }


def test_n32_delete_last_child_without_group_form_clears_parent_dates(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _create_stage(db_conn, "Parent")
    db_conn.execute(
        "INSERT INTO nodes (id, parent_id, node_type, number, name, created_at, updated_at) "
        "VALUES ('synthetic-child', ?, 'stage', '1#1', 'Synthetic', "
        "'2026-03-01T00:00:00Z', '2026-03-01T00:00:00Z')",
        (parent,),
    )

    node_delete(db_conn, "synthetic-child")

    assert db_conn.execute(
        "SELECT start_date, end_date, baseline_start, baseline_end FROM nodes WHERE id = ?",
        (parent,),
    ).fetchone() == (None, None, None, None)
    payload_text = db_conn.execute(
        "SELECT payload FROM audit_log WHERE action = 'node.group_unform'"
    ).fetchone()[0]
    payload = json.loads(payload_text)
    assert payload["restored"] is None
    assert payload["source_group_form_audit_id"] is None


def test_n33_delete_one_of_two_children_keeps_parent_as_group(
    db_conn: sqlite3.Connection,
) -> None:
    parent = _create_stage(db_conn, "Parent")
    first = _create_stage(db_conn, "First", parent_id=parent, confirm_group=True)
    _create_stage(db_conn, "Second", parent_id=parent)

    node_delete(db_conn, first)

    assert is_group(db_conn, parent)
    assert db_conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = 'node.group_unform'"
    ).fetchone() == (0,)
