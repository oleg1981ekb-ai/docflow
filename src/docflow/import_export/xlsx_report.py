"""XLSX report builder and writer per SPEC §7.1–7.2 and ADR-0006/0007."""

import re
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore[import-untyped]

from docflow.core.date_engine import NodeDateState
from docflow.core.traffic_light import compute_traffic_light
from docflow.operations.graph_loader import load_graph

from .errors import pack_error

COLUMNS: tuple[str, ...] = (
    "№ п/п",
    "Мероприятие",
    "Исполнитель",
    "Дата начала",
    "Дата окончания",
    "Ход выполнения",
)

DATE_FORMAT = "DD.MM.YYYY"
_OBJECT_TITLE = (
    "Дорожная карта получения положительного заключения достоверности "
    "определения сметной стоимости по объекту «{}»"
)

_TRAFFIC_MARKERS: dict[str, str] = {"🔴": "RED", "🟡": "YELLOW", "🟢": "GREEN"}

FILL_HEADER = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
FILL_OBJECT = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
FILL_DONE = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
FILL_TRAFFIC: dict[str, PatternFill] = {
    "🔴": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
    "🟡": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
    "🟢": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
}


def _number_sort_key(number: str | None, node_id: str) -> tuple[int, tuple[int, ...], str, str]:
    text = str(number) if number is not None else ""
    components = re.split(r"[.#]", text)
    if components and all(component.isdigit() for component in components):
        return 0, tuple(int(part) for part in components), "", node_id
    return 1, (), text, node_id


def _row_dicts(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    columns = tuple(column[0] for column in cursor.description or ())
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _subtree_ids(states: dict[str, NodeDateState], root_id: str) -> set[str]:
    ids: set[str] = set()
    pending = [root_id]
    while pending:
        node_id = pending.pop()
        if node_id in ids:
            continue
        ids.add(node_id)
        state = states[node_id]
        if state.is_group:
            pending.extend(state.children_ids)
    return ids


def _collect_visible_ids(
    states: dict[str, NodeDateState],
    *,
    root_id: str | None,
    hide_done: bool,
) -> set[str]:
    """Return ids of nodes to render per SPEC §7.2 visibility rules.

    - excluded nodes never appear
    - groups without visible leaf descendants are hidden
    - hide_done removes done leaf stages
    - object root always stays
    """
    scope: set[str] | None = None
    if root_id is not None:
        scope = _subtree_ids(states, root_id)

    visible_stages: set[str] = set()
    for node_id, state in states.items():
        if scope is not None and node_id not in scope:
            continue
        if state.is_group or state.is_excluded:
            continue
        if hide_done and state.done_date is not None:
            continue
        visible_stages.add(node_id)

    def _group_has_visible_leaf(node_id: str, visited: set[str]) -> bool:
        if node_id in visited:
            return False
        visited.add(node_id)
        state = states[node_id]
        if not state.is_group:
            return node_id in visible_stages
        return any(_group_has_visible_leaf(child, visited) for child in state.children_ids)

    visible = set(visible_stages)
    for node_id, state in states.items():
        if scope is not None and node_id not in scope:
            continue
        if state.is_group and _group_has_visible_leaf(node_id, set()):
            visible.add(node_id)

    if root_id is not None:
        visible.add(root_id)
    return visible


def _progress_text(conn: sqlite3.Connection, node_id: str) -> str:
    rows = conn.execute(
        "SELECT created_at, text FROM progress_log WHERE node_id = ? ORDER BY created_at, id",
        (node_id,),
    ).fetchall()
    entries = []
    for created_at, text in rows:
        entries.append(f"{created_at} - {text}")
    return "\n".join(entries)


def _node_payloads(
    conn: sqlite3.Connection,
    states: dict[str, NodeDateState],
    visible_ids: set[str],
) -> dict[str, dict[str, Any]]:
    rows = _row_dicts(conn.execute("SELECT id, number, name, executor FROM nodes"))
    return {str(row["id"]): row for row in rows}


def _write_header(
    ws: Any,
    *,
    title: str,
    today: date,
    template_path: str | None,
) -> None:
    """Write header rows 1–3 per §7.1: title, column names, report date."""
    if template_path is None:
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=12)
        for col_idx, name in enumerate(COLUMNS, start=1):
            cell = ws.cell(row=2, column=col_idx, value=name)
            cell.font = Font(bold=True, size=10)
        date_cell = ws.cell(row=3, column=4, value=today)
        date_cell.number_format = DATE_FORMAT
    else:
        # template already contains rows 1-3; only override A1 and the date cell
        ws["A1"] = title
        date_cell = ws.cell(row=3, column=4, value=today)
        date_cell.number_format = DATE_FORMAT


def _write_object_row(ws: Any, row_idx: int, name: str) -> None:
    """Object row: merged B–F, bold, filled."""
    ws.merge_cells(start_row=row_idx, start_column=2, end_row=row_idx, end_column=6)
    cell = ws.cell(row=row_idx, column=2, value=name)
    cell.font = Font(bold=True, size=10)
    for col in range(1, 7):
        ws.cell(row=row_idx, column=col).fill = FILL_OBJECT


def _write_stage_row(
    ws: Any,
    row_idx: int,
    node: dict[str, Any],
    state: NodeDateState,
    *,
    traffic_light: bool,
    states: dict[str, NodeDateState],
    today: date,
) -> None:
    """Write a stage row with dates, progress text and optional traffic light."""
    ws.cell(row=row_idx, column=1, value=node.get("number"))
    ws.cell(row=row_idx, column=2, value=node.get("name"))
    ws.cell(row=row_idx, column=3, value=node.get("executor"))

    if state.start_date is not None:
        start_cell = ws.cell(row=row_idx, column=4, value=state.start_date)
        start_cell.number_format = DATE_FORMAT

    end_value = state.done_date if state.done_date is not None else state.end_date
    if end_value is not None:
        end_cell = ws.cell(row=row_idx, column=5, value=end_value)
        end_cell.number_format = DATE_FORMAT
        if traffic_light:
            colour = compute_traffic_light(state, states, today=today)
            end_cell.fill = FILL_TRAFFIC.get(colour, FILL_TRAFFIC["🟢"])
            marker = _TRAFFIC_MARKERS.get(colour)
            if marker is not None:
                end_cell.number_format = f'{DATE_FORMAT};;;"{marker}"'

    if state.done_date is not None:
        for col in range(1, 7):
            ws.cell(row=row_idx, column=col).fill = FILL_DONE

    progress = node.get("_progress_text")
    if progress:
        progress_cell = ws.cell(row=row_idx, column=6, value=progress)
        progress_cell.alignment = Alignment(wrap_text=True)


def _write_group_row(ws: Any, row_idx: int, node: dict[str, Any]) -> None:
    """Group row: dates empty per §7.2."""
    ws.cell(row=row_idx, column=1, value=node.get("number"))
    ws.cell(row=row_idx, column=2, value=node.get("name"))
    ws.cell(row=row_idx, column=3, value=node.get("executor"))
    ws.cell(row=row_idx, column=6, value="")


def _write_confirmation_sheet(
    wb: Workbook,
    conn: sqlite3.Connection,
    nodes: dict[str, dict[str, Any]],
    visible_ids: set[str],
) -> None:
    """Confirmations sheet per §7.2 (отдельный лист)."""
    ws = wb.create_sheet(title="Подтверждения")
    ws.append(["Узел", "Мероприятие", "Подтверждение"])
    for node_id in sorted(visible_ids):
        row = conn.execute("SELECT confirmation FROM nodes WHERE id = ?", (node_id,)).fetchone()
        confirmation = row[0] if row is not None and row[0] is not None else None
        if confirmation is None:
            continue
        node = nodes.get(node_id, {})
        ws.append([node_id, node.get("name", ""), confirmation])


def _write_custom_fields_sheet(
    wb: Workbook,
    conn: sqlite3.Connection,
    nodes: dict[str, dict[str, Any]],
    visible_ids: set[str],
) -> None:
    """Custom fields sheet per §7.2 (отдельный лист)."""
    ws = wb.create_sheet(title="Пользовательские поля")
    ws.append(["Узел", "Мероприятие", "Поле", "Тип", "Значение"])
    for node_id in sorted(visible_ids):
        field_rows = conn.execute(
            "SELECT field_name, field_type, value FROM custom_fields "
            "WHERE node_id = ? ORDER BY field_name",
            (node_id,),
        ).fetchall()
        node = nodes.get(node_id, {})
        for field_name, field_type, value in field_rows:
            ws.append([node_id, node.get("name", ""), field_name, field_type, value])


def _setup_print(ws: Any) -> None:
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = True
    ws.page_setup.fitToHeight = False
    ws.print_title_rows = "1:3"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4


def build_report(
    conn: sqlite3.Connection,
    *,
    object_id: str | None = None,
    all_objects: bool = False,
    hide_done: bool = False,
    traffic_light: bool = False,
    title: str | None = None,
    template_path: str | None = None,
    today: date | None = None,
) -> Workbook:
    """Build an XLSX workbook per SPEC §7.1–7.2 (no CLI wiring)."""
    if (object_id is not None) == all_objects:
        raise pack_error(
            "INVALID_ARGUMENT",
            "Укажите ровно одно из object_id / all_objects.",
        )
    if all_objects and title is None:
        raise pack_error(
            "MISSING_REQUIRED_FIELD",
            "Для сводного отчёта укажите title.",
            field="title",
        )
    if today is None:
        today = date.today()

    _, states = load_graph(conn)

    if all_objects:
        roots = sorted(node_id for node_id, state in states.items() if state.parent_id is None)
    else:
        assert object_id is not None
        if object_id not in states:
            raise pack_error("NODE_NOT_FOUND", f"Объект {object_id!r} не найден.", node=object_id)
        roots = [object_id]

    if template_path is not None:
        wb = load_workbook(template_path)
        ws = wb.active
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "Report"

    if all_objects:
        assert title is not None
        header_title = title
    else:
        name_row = conn.execute("SELECT name FROM nodes WHERE id = ?", (object_id,)).fetchone()
        object_name = str(name_row[0]) if name_row is not None else object_id
        header_title = _OBJECT_TITLE.format(object_name)

    _write_header(ws, title=header_title, today=today, template_path=template_path)

    nodes = _node_payloads(conn, states, set())

    row_idx = 4
    for root in roots:
        root_state = states[root]
        root_node = nodes.get(root, {"name": root})

        if all_objects or root_state.parent_id is None:
            _write_object_row(ws, row_idx, str(root_node.get("name", root)))
            row_idx += 1

        visible_ids = _collect_visible_ids(states, root_id=root, hide_done=hide_done)

        ordered: list[tuple[tuple[int, tuple[int, ...], str, str], str]] = []
        for node_id in visible_ids:
            if node_id == root:
                continue
            node = nodes.get(node_id, {})
            ordered.append((_number_sort_key(node.get("number"), node_id), node_id))
        ordered.sort(key=lambda item: item[0])

        for _, node_id in ordered:
            state = states[node_id]
            node = dict(nodes.get(node_id, {}))
            node["_progress_text"] = _progress_text(conn, node_id)
            if state.is_group:
                _write_group_row(ws, row_idx, node)
            else:
                _write_stage_row(
                    ws,
                    row_idx,
                    node,
                    state,
                    traffic_light=traffic_light,
                    states=states,
                    today=today,
                )
            row_idx += 1

    for root in roots:
        visible_ids = _collect_visible_ids(states, root_id=root, hide_done=hide_done)
        _write_confirmation_sheet(wb, conn, nodes, visible_ids)
        _write_custom_fields_sheet(wb, conn, nodes, visible_ids)

    _setup_print(ws)
    return wb


def write_report(
    conn: sqlite3.Connection,
    path: str | Path,
    *,
    object_id: str | None = None,
    all_objects: bool = False,
    hide_done: bool = False,
    traffic_light: bool = False,
    title: str | None = None,
    template_path: str | None = None,
    today: date | None = None,
) -> None:
    """Build the report and save it to path."""
    wb = build_report(
        conn,
        object_id=object_id,
        all_objects=all_objects,
        hide_done=hide_done,
        traffic_light=traffic_light,
        title=title,
        template_path=template_path,
        today=today,
    )
    wb.save(path)
