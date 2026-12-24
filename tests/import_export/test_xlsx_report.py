"""Tests for the XLSX report builder per SPEC §7.1–7.2 and ADR-0007."""

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook  # type: ignore[import-untyped]

from docflow.import_export import build_report, write_report
from docflow.import_export.errors import PackError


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


def _import_object_with_stages(db_conn: sqlite3.Connection) -> dict[str, str]:
    """Import a simple object with two stages, return created ids."""
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект А",
                    "number": "1",
                },
                _stage("s9", parent="object", number="5.9"),
                _stage("s10", parent="object", number="5.10"),
            ],
        },
    )
    return result.created_ids["nodes"]


def test_xr1_build_report_requires_exactly_one_of_object_or_all(
    db_conn: sqlite3.Connection,
) -> None:
    ids = _import_object_with_stages(db_conn)

    with pytest.raises(PackError) as error:
        build_report(db_conn, object_id=ids["object"], all_objects=True)
    assert error.value.code == "INVALID_ARGUMENT"

    with pytest.raises(PackError) as error:
        build_report(db_conn)
    assert error.value.code == "INVALID_ARGUMENT"


def test_xr2_build_report_summary_requires_title(db_conn: sqlite3.Connection) -> None:
    _import_object_with_stages(db_conn)

    with pytest.raises(PackError) as error:
        build_report(db_conn, all_objects=True)
    assert error.value.code == "MISSING_REQUIRED_FIELD"


def test_xr3_build_report_unknown_object_raises(db_conn: sqlite3.Connection) -> None:
    with pytest.raises(PackError) as error:
        build_report(db_conn, object_id="missing")
    assert error.value.code == "NODE_NOT_FOUND"


def test_xr4_single_object_title_in_a1(db_conn: sqlite3.Connection) -> None:
    ids = _import_object_with_stages(db_conn)

    wb = build_report(db_conn, object_id=ids["object"])

    assert "Объект А" in str(wb.active["A1"].value)


def test_xr5_summary_title_in_a1(db_conn: sqlite3.Connection) -> None:
    _import_object_with_stages(db_conn)

    wb = build_report(db_conn, all_objects=True, title="Сводный отчёт")

    assert wb.active["A1"].value == "Сводный отчёт"


def test_xr6_header_rows_and_date_value(db_conn: sqlite3.Connection) -> None:
    ids = _import_object_with_stages(db_conn)
    today = date(2026, 12, 24)

    wb = build_report(db_conn, object_id=ids["object"], today=today)

    ws = wb.active
    assert ws["A1"].value is not None
    headers = [ws.cell(row=2, column=col).value for col in range(1, 7)]
    assert headers == [
        "№ п/п",
        "Мероприятие",
        "Исполнитель",
        "Дата начала",
        "Дата окончания",
        "Ход выполнения",
    ]
    date_cell = ws.cell(row=3, column=4)
    assert date_cell.value == today
    assert date_cell.data_type != "f"  # value, not formula


def test_xr7_rows_sorted_by_number_components(db_conn: sqlite3.Connection) -> None:
    ids = _import_object_with_stages(db_conn)

    wb = build_report(db_conn, object_id=ids["object"])
    ws = wb.active

    numbers = []
    for row in range(4, ws.max_row + 1):
        value = ws.cell(row=row, column=1).value
        if value is not None:
            numbers.append(str(value))
    assert numbers.index("5.9") < numbers.index("5.10")


def test_xr8_write_report_saves_file(
    db_conn: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    ids = _import_object_with_stages(db_conn)
    out = tmp_path / "report.xlsx"

    write_report(db_conn, out, object_id=ids["object"])

    assert out.exists()
    reopened = load_workbook(out)
    assert reopened.active is not None


def test_xr9_done_stage_shows_done_date_in_end_column(
    db_conn: sqlite3.Connection,
) -> None:
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект Б",
                },
                _stage(
                    "done_stage",
                    parent="object",
                    start="2026-12-01",
                    end="2026-12-10",
                    done_date="2026-12-05",
                    confirmation="act-1",
                ),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    ws = wb.active

    end_value = None
    for row in range(4, ws.max_row + 1):
        if str(ws.cell(row=row, column=2).value) == "done_stage":
            cell = ws.cell(row=row, column=5)
            end_value = cell.value
    assert end_value == date(2026, 12, 5)


def test_xr10_traffic_light_off_has_no_marker(db_conn: sqlite3.Connection) -> None:
    ids = _import_object_with_stages(db_conn)

    wb = build_report(db_conn, object_id=ids["object"])
    ws = wb.active

    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=5)
        if cell.value is not None:
            assert "RED" not in str(cell.number_format)
            assert "YELLOW" not in str(cell.number_format)


def test_xr11_traffic_light_on_writes_marker(db_conn: sqlite3.Connection) -> None:
    ids = _import_object_with_stages(db_conn)
    today = date(2026, 12, 24)

    wb = build_report(
        db_conn,
        object_id=ids["object"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active

    markers = []
    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=5)
        if cell.value is not None:
            fmt = str(cell.number_format)
            for marker in ("RED", "YELLOW", "GREEN"):
                if marker in fmt:
                    markers.append(marker)
    assert len(markers) > 0


def test_xr12_hide_done_removes_done_rows(db_conn: sqlite3.Connection) -> None:
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект В",
                },
                _stage(
                    "done_stage",
                    parent="object",
                    done_date="2026-12-05",
                    confirmation="act-1",
                ),
                _stage("active_stage", parent="object"),
            ],
        },
    )
    wb_normal = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    wb_hidden = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["object"],
        hide_done=True,
    )

    names_normal = {
        str(wb_normal.active.cell(row=row, column=2).value)
        for row in range(4, wb_normal.active.max_row + 1)
    }
    names_hidden = {
        str(wb_hidden.active.cell(row=row, column=2).value)
        for row in range(4, wb_hidden.active.max_row + 1)
    }
    assert "done_stage" in names_normal
    assert "done_stage" not in names_hidden
    assert "active_stage" in names_hidden


def test_xr13_excluded_stage_not_in_report(db_conn: sqlite3.Connection) -> None:
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект Г",
                },
                _stage("excluded_stage", parent="object", is_excluded=True),
                _stage("visible_stage", parent="object"),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    names = {
        str(wb.active.cell(row=row, column=2).value) for row in range(4, wb.active.max_row + 1)
    }
    assert "excluded_stage" not in names
    assert "visible_stage" in names


def test_xr14_progress_text_in_report_with_wrap(db_conn: sqlite3.Connection) -> None:
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект Д",
                },
                _stage("with_progress", parent="object"),
            ],
            "progress_log": [
                {"node": "with_progress", "text": "Работа начата"},
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])

    found = False
    for row in range(4, wb.active.max_row + 1):
        cell = wb.active.cell(row=row, column=6)
        if cell.value is not None and "Работа начата" in str(cell.value):
            found = True
            assert cell.alignment.wrap_text is True
    assert found


def test_xr15_confirmation_and_custom_fields_on_separate_sheets(
    db_conn: sqlite3.Connection,
) -> None:
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "object",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект Е",
                },
                _stage(
                    "stage_conf",
                    parent="object",
                    start="2026-12-01",
                    end="2026-12-10",
                    done_date="2026-12-05",
                    confirmation="акт №5",
                ),
                _stage("stage_field", parent="object"),
            ],
            "custom_fields": [
                {
                    "node": "stage_field",
                    "field_name": "cost",
                    "field_type": "number",
                    "value": "42",
                }
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])

    assert "Подтверждения" in wb.sheetnames
    assert "Пользовательские поля" in wb.sheetnames

    conf_ws = wb["Подтверждения"]
    conf_texts = [str(cell.value) for row in conf_ws.iter_rows() for cell in row]
    assert any("акт №5" in text for text in conf_texts)

    fields_ws = wb["Пользовательские поля"]
    field_values = [str(cell.value) for row in fields_ws.iter_rows() for cell in row]
    assert any("42" in value for value in field_values)
