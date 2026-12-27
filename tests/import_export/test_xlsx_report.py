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
            for marker in ("просрочен", "внимание", "в срок", "исполнен"):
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


def test_f1_marker_words_in_number_format(db_conn: sqlite3.Connection) -> None:
    """F1: number_format is DD.MM.YYYY "<слово>" with Russian words."""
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
                    "name": "Объект Ф1",
                    "number": "1",
                },
                _stage(
                    "overdue",
                    parent="object",
                    number="1.1",
                    start="2026-01-01",
                    end="2026-01-10",
                ),
                _stage(
                    "nearly_due",
                    parent="object",
                    number="1.2",
                    start="2026-01-01",
                    end="2026-12-30",
                ),
                _stage(
                    "on_time",
                    parent="object",
                    number="1.3",
                    start="2026-01-01",
                    end="2027-06-01",
                ),
            ],
        },
    )
    today = date(2026, 12, 24)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["object"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active

    fmt_by_value: dict[date, str] = {}
    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=5)
        if cell.value is not None and isinstance(cell.value, date):
            fmt_by_value[cell.value] = str(cell.number_format)

    fmt_overdue = fmt_by_value.get(date(2026, 1, 10), "")
    assert "просрочен" in fmt_overdue, f"Expected 'просрочен', got: {fmt_overdue}"
    fmt_nearly = fmt_by_value.get(date(2026, 12, 30), "")
    assert "внимание" in fmt_nearly, f"Expected 'внимание', got: {fmt_nearly}"
    fmt_on_time = fmt_by_value.get(date(2027, 6, 1), "")
    assert "в срок" in fmt_on_time, f"Expected 'в срок', got: {fmt_on_time}"


def test_f2_manual_override_conflict_yellow(db_conn: sqlite3.Connection) -> None:
    """F2: manual_override with compute_start > start_date → yellow."""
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
                    "name": "Объект Ф2",
                    "number": "1",
                },
                _stage(
                    "pred",
                    parent="object",
                    number="1.1",
                    start="2027-04-01",
                    end="2027-04-10",
                ),
                _stage(
                    "fixed",
                    parent="object",
                    number="1.2",
                    start="2027-04-01",
                    end="2027-04-20",
                    manual_override=True,
                ),
            ],
            "links": [
                {"from": "pred", "to": "fixed", "lag": 0},
            ],
        },
    )
    today = date(2027, 4, 1)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["object"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active

    fmt_by_value: dict[date, str] = {}
    fill_by_value: dict[date, Any] = {}
    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=5)
        val = cell.value
        if val is not None and isinstance(val, date):
            fmt_by_value[val] = str(cell.number_format)
            fill_by_value[val] = cell.fill

    assert date(2027, 4, 10) in fmt_by_value
    fmt_fixed = fmt_by_value[date(2027, 4, 10)]
    assert "внимание" in fmt_fixed, f"Expected 'внимание', got: {fmt_fixed}"
    # Yellow fill for manual_override conflict
    assert "FFEB9C" in str(fill_by_value[date(2027, 4, 10)])


def test_f3_tree_traversal_order(db_conn: sqlite3.Connection) -> None:
    """F3: rows follow tree traversal; siblings sorted by numeric components."""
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
                    "name": "Объект Ф3",
                    "number": "1",
                },
                {
                    "key": "a",
                    "parent": "object",
                    "node_type": "stage",
                    "name": "group a",
                    "number": "1.2",
                },
                _stage("b", parent="object", number="1.3"),
                _stage("c", parent="a", number="9.1"),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    ws = wb.active

    numbers: list[str] = []
    for row in range(4, ws.max_row + 1):
        value = ws.cell(row=row, column=1).value
        if value is not None:
            numbers.append(str(value))

    # Tree traversal: a → c → b (child right after its parent, before next sibling).
    # Flat sort would give a, b, c (1.2 < 1.3 < 9.1).
    assert numbers.index("1.2") < numbers.index("9.1") < numbers.index("1.3"), (
        f"Expected tree order [1.2, 9.1, 1.3], got: {numbers}"
    )


def test_f4_object_number_in_column_a(db_conn: sqlite3.Connection) -> None:
    """F4: object number in column A; merge B–F preserved."""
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
                    "name": "Объект Ф4",
                    "number": "42",
                },
                _stage(
                    "s1",
                    parent="object",
                    number="42.1",
                    start="2026-01-01",
                    end="2026-12-31",
                ),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    ws = wb.active

    # Object row at row 4: number in column A
    obj_number = ws.cell(row=4, column=1).value
    assert obj_number == "42", f"Expected '42' in column A, got: {obj_number}"

    # B-F merged for object row at row 4
    merged_rows = {r.min_row for r in ws.merged_cells.ranges if r.min_col == 2 and r.max_col == 6}
    assert 4 in merged_rows, f"Object row 4 should have B–F merge, merged rows: {merged_rows}"


def test_f5_sheets_per_book_and_number_address(db_conn: sqlite3.Connection) -> None:
    """F5: one 'Подтверждения' and one 'Пользовательские поля' sheet per book.
    Rows in report order; replace ID with номер; subitem address per §4.1."""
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
                    "name": "Объект Ф5",
                    "number": "5",
                },
                _stage(
                    "conf",
                    parent="object",
                    number="5.1",
                    start="2026-12-01",
                    end="2026-12-10",
                    done_date="2026-12-05",
                    confirmation="акт №1",
                ),
                _stage("field", parent="object", number="5.2"),
            ],
            "custom_fields": [
                {
                    "node": "field",
                    "field_name": "cost",
                    "field_type": "number",
                    "value": "100",
                }
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])

    # One of each sheet (not one per root)
    assert "Подтверждения" in wb.sheetnames
    assert "Пользовательские поля" in wb.sheetnames
    conf_count = list(wb.sheetnames).count("Подтверждения")
    fields_count = list(wb.sheetnames).count("Пользовательские поля")
    assert conf_count == 1, f"Expected 1 'Подтверждения' sheet, got {conf_count}"
    assert fields_count == 1, f"Expected 1 'Пользовательские поля' sheet, got {fields_count}"

    # First column shows number, not node_id
    conf_ws = wb["Подтверждения"]
    first_data_cell = str(conf_ws.cell(row=2, column=1).value)
    assert first_data_cell == "5" or first_data_cell.startswith("5."), (
        f"Expected node number in first column, got: {first_data_cell}"
    )

    fields_ws = wb["Пользовательские поля"]
    first_field_cell = str(fields_ws.cell(row=2, column=1).value)
    assert first_field_cell == "5" or first_field_cell.startswith("5."), (
        f"Expected node number in first column, got: {first_field_cell}"
    )


def test_f6_print_setup_fit_to_page_and_widths(db_conn: sqlite3.Connection) -> None:
    """F6: fitToPage; column widths; wrap text in B, C, F."""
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
                    "name": "Объект Ф6",
                    "number": "6",
                },
                _stage(
                    "s1",
                    parent="object",
                    number="6.1",
                    start="2026-12-01",
                    end="2026-12-10",
                ),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    ws = wb.active

    # fitToPage
    assert ws.sheet_properties.pageSetUpPr.fitToPage is True

    # Column widths
    expected_widths = {"A": 8, "B": 60, "C": 25, "D": 14, "E": 24, "F": 50}
    for col_letter, expected_width in expected_widths.items():
        actual_width = ws.column_dimensions[col_letter].width
        assert actual_width == expected_width, (
            f"Column {col_letter}: expected {expected_width}, got {actual_width}"
        )

    # Wrap text in B, C, F columns
    for col in (2, 3, 6):
        cell = ws.cell(row=1, column=col)
        assert cell.alignment.wrap_text is True, f"Column {col} should have wrap_text True"


def test_f7_text_cells_not_formula(db_conn: sqlite3.Connection) -> None:
    """F7: title and custom rows are text (data_type 's'), not formula."""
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
                    "name": "Объект Ф7",
                    "number": "7",
                },
                _stage(
                    "s1",
                    parent="object",
                    number="7.1",
                    start="2026-12-01",
                    end="2026-12-10",
                ),
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["object"])
    ws = wb.active

    # Title cell A1 should be text, not formula
    title_cell = ws["A1"]
    assert title_cell.data_type == "s", (
        f"Expected data_type 's' for title, got: {title_cell.data_type}"
    )

    # A cell of a stage row should be text
    a_cell = ws.cell(row=5, column=1)
    assert a_cell.data_type == "s", f"Expected data_type 's' for A cell, got: {a_cell.data_type}"

    # Check text cells have data_type 's'
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=6):
        for cell in row:
            if cell.value is not None and isinstance(cell.value, str):
                if cell.value.startswith("="):
                    continue
                assert cell.data_type == "s", (
                    f"Expected data_type 's' for value '{cell.value[:20]}', got: {cell.data_type}"
                )


def test_f8_progress_date_format(db_conn: sqlite3.Connection) -> None:
    """F8: progress entry DD.MM.ГГГГ - текст."""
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
                    "name": "Объект Ф8",
                    "number": "8",
                },
                _stage("s1", parent="object", number="8.1"),
            ],
            "progress_log": [
                {"node": "s1", "text": "Работа начата"},
            ],
        },
    )
    today = date(2026, 12, 24)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["object"],
        today=today,
    )
    ws = wb.active

    # Find progress text in column F
    found = False
    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=6)
        if cell.value is not None and "Работа начата" in str(cell.value):
            found = True
            text = str(cell.value)
            assert " - " in text, f"Expected ' - ' separator, got: {text}"
            date_part = text.split(" - ")[0]
            parts = date_part.split(".")
            assert len(parts) == 3, f"Expected DD.MM.YYYY, got: {date_part}"
            assert len(parts[0]) == 2
            assert len(parts[1]) == 2
            assert len(parts[2]) == 4

    assert found, "Progress text 'Работа начата' should be found"


def test_f9_done_row_fill_and_executed_marker(db_conn: sqlite3.Connection) -> None:
    """F9: completed row fill D9D9D9; executed stage E cell green with 'исполнен'."""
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
                    "name": "Объект Ф9",
                    "number": "9",
                },
                _stage(
                    "done",
                    parent="object",
                    start="2026-12-01",
                    end="2026-12-10",
                    done_date="2026-12-05",
                    confirmation="act-1",
                ),
                _stage(
                    "active",
                    parent="object",
                    start="2026-12-01",
                    end="2027-06-01",
                ),
            ],
        },
    )
    today = date(2026, 12, 24)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["object"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active

    # Find done row
    done_fill = None
    done_fmt = None
    for row in range(4, ws.max_row + 1):
        cell = ws.cell(row=row, column=5)
        val = cell.value
        if val is not None and isinstance(val, date) and val == date(2026, 12, 5):
            done_fill = cell.fill
            done_fmt = str(cell.number_format)
            break

    assert done_fill is not None, "Done stage row should be found"
    # Fill should be D9D9D9
    assert done_fill.start_color.rgb in ("D9D9D9", "00D9D9D9"), (
        f"Expected D9D9D9 fill, got: {done_fill.start_color.rgb}"
    )

    # With traffic_light on done stage, E cell should have 'исполнен' marker
    assert done_fmt is not None, "done_fmt should not be None"
    assert "исполнен" in done_fmt, "expected 'исполнен' marker"


def test_r2_manual_override_within_threshold_returns_yellow(
    db_conn: sqlite3.Connection,
) -> None:
    """R2: зафиксированный этап без конфликта со сроком today+1 → 🟡."""
    from docflow.import_export import import_pack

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
                    "number": "1",
                },
                {
                    "key": "fixed_stage",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "Зафиксированный этап",
                    "start": "2026-12-01",
                    "end": "2026-12-25",
                    "manual_override": True,
                },
            ],
        },
    )
    today = date(2026, 12, 24)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["obj"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active
    found = False
    for row in range(4, ws.max_row + 1):
        if ws.cell(row=row, column=2).value == "Зафиксированный этап":
            end_cell = ws.cell(row=row, column=5)
            assert end_cell.fill.start_color.rgb in ("FFEB9C", "00FFEB9C"), (
                f"Expected yellow fill, got {end_cell.fill.start_color.rgb}"
            )
            found = True
    assert found


def test_r2_manual_override_overdue_returns_red(
    db_conn: sqlite3.Connection,
) -> None:
    """R2: просроченный зафиксированный → 🔴."""
    from docflow.import_export import import_pack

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
                    "number": "1",
                },
                {
                    "key": "fixed_stage",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "Просроченный зафиксированный",
                    "start": "2026-12-01",
                    "end": "2026-12-10",
                    "manual_override": True,
                },
            ],
        },
    )
    today = date(2026, 12, 24)
    wb = build_report(
        db_conn,
        object_id=result.created_ids["nodes"]["obj"],
        traffic_light=True,
        today=today,
    )
    ws = wb.active
    found = False
    for row in range(4, ws.max_row + 1):
        if ws.cell(row=row, column=2).value == "Просроченный зафиксированный":
            end_cell = ws.cell(row=row, column=5)
            assert end_cell.fill.start_color.rgb in ("FFC7CE", "00FFC7CE"), (
                f"Expected red fill, got {end_cell.fill.start_color.rgb}"
            )
            found = True
    assert found


def test_r3_siblings_no_number_sorted_by_sort_order(
    db_conn: sqlite3.Connection,
) -> None:
    """R3: два узла без номера, sort_order обратен порядку id."""
    from docflow.import_export import import_pack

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
                    "number": "1",
                },
                {
                    "key": "z_node",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "По sort_order первый",
                    "sort_order": 1,
                    "start": "2027-04-01",
                    "end": "2027-04-10",
                },
                {
                    "key": "a_node",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "По sort_order второй",
                    "sort_order": 2,
                    "start": "2027-04-01",
                    "end": "2027-04-10",
                },
            ],
        },
    )
    wb = build_report(db_conn, object_id=result.created_ids["nodes"]["obj"])
    ws = wb.active
    names = []
    for row in range(4, ws.max_row + 1):
        val = ws.cell(row=row, column=2).value
        if val is not None:
            names.append(str(val))
    assert names.index("По sort_order первый") < names.index("По sort_order второй")


def test_r4_objects_sorted_by_number_not_id(db_conn: sqlite3.Connection) -> None:
    """R4: два объекта, где порядок id обратен порядку номеров."""
    from docflow.import_export import import_pack

    result = import_pack(
        db_conn,
        {
            "version": 1,
            "nodes": [
                {
                    "key": "z_obj",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект Z",
                    "number": "1",
                    "start": "2027-04-01",
                    "end": "2027-04-10",
                },
                {
                    "key": "a_obj",
                    "parent": None,
                    "node_type": "stage",
                    "name": "Объект А",
                    "number": "2",
                    "start": "2027-04-01",
                    "end": "2027-04-10",
                },
            ],
        },
    )
    z_id = result.created_ids["nodes"]["z_obj"]
    a_id = result.created_ids["nodes"]["a_obj"]
    db_conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("zzz-object", z_id))
    db_conn.execute("UPDATE nodes SET id = ? WHERE id = ?", ("aaa-object", a_id))
    db_conn.commit()

    wb = build_report(db_conn, all_objects=True, title="Сводный отчёт")
    ws = wb.active
    names = []
    for row in range(4, ws.max_row + 1):
        val = ws.cell(row=row, column=2).value
        if val is not None:
            names.append(str(val))
    assert names.index("Объект Z") < names.index("Объект А")


def test_r5_subitem_address_in_confirmation_sheet(
    db_conn: sqlite3.Connection,
) -> None:
    """R5: подпункт с подтверждением, проверить столбец «Узел»."""
    from docflow.import_export import import_pack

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
                {
                    "key": "subitem",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "Подпункт",
                    "sort_order": 1,
                    "start": "2026-12-01",
                    "end": "2026-12-10",
                    "done_date": "2026-12-05",
                    "confirmation": "act-2",
                },
            ],
        },
    )
    obj_id = result.created_ids["nodes"]["obj"]
    wb = build_report(db_conn, object_id=obj_id)
    conf_sheet = None
    for name in wb.sheetnames:
        if name == "Подтверждения":
            conf_sheet = wb[name]
            break
    assert conf_sheet is not None
    found = False
    for row in range(2, conf_sheet.max_row + 1):
        if conf_sheet.cell(row=row, column=1).value == "5#2":
            found = True
            break
    assert found


def test_r6_no_formula_cells_in_sheets(db_conn: sqlite3.Connection) -> None:
    """R6/T2: "=2+2" на дочернем этапе — на листах как текст, нет ячеек data_type "f"."""
    from docflow.import_export import import_pack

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
                {
                    "key": "child",
                    "parent": "obj",
                    "node_type": "stage",
                    "name": "Дочерний этап",
                    "start": "2026-12-01",
                    "end": "2026-12-10",
                    "done_date": "2026-12-05",
                    "confirmation": "=2+2",
                },
            ],
            "custom_fields": [
                {
                    "node": "child",
                    "field_name": "Поле 1",
                    "field_type": "text",
                    "value": "=2+2",
                },
            ],
        },
    )
    obj_id = result.created_ids["nodes"]["obj"]
    wb = build_report(db_conn, object_id=obj_id)
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        for row in ws.iter_rows():
            for cell in row:
                assert cell.data_type != "f", (
                    f"Formula cell found in {sheet_name} at {cell.coordinate}: {cell.value}"
                )
    # T2: значения "=2+2" есть на листах именно как текст (data_type "s")
    conf_ws = wb["Подтверждения"]
    conf_values = [cell for row2 in conf_ws.iter_rows() for cell in row2 if cell.value == "=2+2"]
    assert conf_values, "Confirmation '=2+2' must be present on the confirmation sheet"
    assert all(cell.data_type == "s" for cell in conf_values)
    fields_ws = wb["Пользовательские поля"]
    field_values = [cell for row2 in fields_ws.iter_rows() for cell in row2 if cell.value == "=2+2"]
    assert field_values, "Custom field '=2+2' must be present on the custom fields sheet"
    assert all(cell.data_type == "s" for cell in field_values)


def test_t1_root_on_sheets_with_both_modes(
    db_conn: sqlite3.Connection,
) -> None:
    """T1: у объекта есть подтверждение и пользовательское поле: оба есть на листах,
    и с object_id, и с all_objects. Должен падать на 5c930edb."""
    from docflow.import_export import import_pack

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
                    "number": "1",
                    "start": "2026-12-01",
                    "end": "2026-12-10",
                    "done_date": "2026-12-05",
                    "confirmation": "акт №1",
                },
            ],
            "custom_fields": [
                {
                    "node": "obj",
                    "field_name": "Поле 1",
                    "field_type": "text",
                    "value": "значение",
                },
            ],
        },
    )
    obj_id = result.created_ids["nodes"]["obj"]

    # Check with object_id mode
    wb_obj = build_report(db_conn, object_id=obj_id)
    conf_texts_obj = [
        str(cell.value)
        for sheet_name in wb_obj.sheetnames
        for row in wb_obj[sheet_name].iter_rows()
        for cell in row
        if cell.value is not None
    ]
    fields_texts_obj = [
        str(cell.value)
        for sheet_name in wb_obj.sheetnames
        for row in wb_obj[sheet_name].iter_rows()
        for cell in row
        if cell.value is not None
    ]
    assert any("акт №1" in text for text in conf_texts_obj), (
        "Confirmation 'акт №1' should be on confirmation sheet with object_id"
    )
    assert any("значение" in text for text in fields_texts_obj), (
        "Custom field 'значение' should be on custom fields sheet with object_id"
    )

    # Check with all_objects mode (title required)
    wb_all = build_report(db_conn, all_objects=True, title="Сводный отчёт")
    conf_texts_all = [
        str(cell.value)
        for sheet_name in wb_all.sheetnames
        for row in wb_all[sheet_name].iter_rows()
        for cell in row
        if cell.value is not None
    ]
    fields_texts_all = [
        str(cell.value)
        for sheet_name in wb_all.sheetnames
        for row in wb_all[sheet_name].iter_rows()
        for cell in row
        if cell.value is not None
    ]
    assert any("акт №1" in text for text in conf_texts_all), (
        "Confirmation 'акт №1' should be on confirmation sheet with all_objects"
    )
    assert any("значение" in text for text in fields_texts_all), (
        "Custom field 'значение' should be on custom fields sheet with all_objects"
    )


def test_r7_template_preserves_column_width(db_conn: sqlite3.Connection, tmp_path: Path) -> None:
    """R7: шаблон с другой шириной колонки B сохраняет её."""
    from openpyxl import Workbook

    ids = _import_object_with_stages(db_conn)

    template = Workbook()
    ws_template = template.active
    ws_template.column_dimensions["B"].width = 99
    template_path = tmp_path / "template.xlsx"
    template.save(template_path)

    wb = build_report(db_conn, object_id=ids["object"], template_path=str(template_path))
    assert wb.active.column_dimensions["B"].width == 99
