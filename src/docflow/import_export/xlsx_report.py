"""XLSX report builder and writer per SPEC §7.1–7.2 and ADR-0006/0007."""

import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore[import-untyped]

from docflow.core.date_engine import NodeDateState
from docflow.core.ordering import sibling_sort_key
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

_TRAFFIC_MARKERS: dict[str, str] = {
    "🔴": "просрочен",
    "🟡": "внимание",
    "🟢": "в срок",
}

FILL_HEADER = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
FILL_OBJECT = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
FILL_DONE = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
FILL_TRAFFIC: dict[str, PatternFill] = {
    "🔴": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
    "🟡": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
    "🟢": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
}

COLUMN_WIDTHS: dict[str, int] = {"A": 8, "B": 60, "C": 25, "D": 14, "E": 24, "F": 50}
WRAP_COLUMNS: tuple[int, ...] = (2, 3, 6)


def _sibling_sort_key(node: dict[str, Any] | None, node_id: str) -> tuple[Any, ...]:
    """Sort key for siblings using the canonical core ordering key."""
    sort_order = node.get("sort_order", 0) if node is not None else 0
    created_at = node.get("created_at", "") if node is not None else ""
    number = node.get("number") if node is not None else None
    return sibling_sort_key(number, int(sort_order), str(created_at), node_id)


def _order_tree(
    root_id: str,
    states: dict[str, NodeDateState],
    visible_ids: set[str],
    nodes: dict[str, dict[str, Any]],
) -> list[str]:
    """Tree traversal order from root; siblings sorted by numeric number components."""
    ordered: list[str] = []
    visited: set[str] = set()

    def _traverse(node_id: str) -> None:
        if node_id in visited or node_id not in visible_ids:
            return
        visited.add(node_id)
        if node_id != root_id:
            ordered.append(node_id)
        children = [cid for cid in states[node_id].children_ids if cid in visible_ids]
        children.sort(key=lambda cid: _sibling_sort_key(nodes.get(cid), cid))
        for child_id in children:
            _traverse(child_id)

    _traverse(root_id)
    return ordered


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


def _format_progress_date(value: str) -> str:
    """Convert created_at (ISO date/datetime) to DD.MM.YYYY."""
    text = value.strip()
    date_part = text.split("T")[0].split(" ")[0]
    parts = date_part.split("-")
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return text


def _progress_text(conn: sqlite3.Connection, node_id: str) -> str:
    rows = conn.execute(
        "SELECT created_at, text FROM progress_log WHERE node_id = ? ORDER BY created_at, id",
        (node_id,),
    ).fetchall()
    entries = []
    for created_at, text in rows:
        entries.append(f"{_format_progress_date(created_at)} - {text}")
    return "\n".join(entries)


def _node_payloads(
    conn: sqlite3.Connection,
    states: dict[str, NodeDateState],
    visible_ids: set[str],
) -> dict[str, dict[str, Any]]:
    query = "SELECT id, number, name, executor, sort_order, created_at FROM nodes"
    rows = _row_dicts(conn.execute(query))
    return {str(row["id"]): row for row in rows}


def _set_text_cell(ws: Any, row: int, col: int, value: str) -> None:
    """Write a string cell ensuring data_type 's' (text, not formula)."""
    cell = ws.cell(row=row, column=col)
    cell.value = value
    if cell.data_type == "f":
        cell.data_type = "s"


def _write_header(
    ws: Any,
    *,
    title: str,
    today: date,
    template_path: str | None,
) -> None:
    """Write header rows 1–3 per §7.1: title, column names, report date."""
    if template_path is None:
        _set_text_cell(ws, 1, 1, title)
        ws["A1"].font = Font(bold=True, size=12)
        for col_idx, name in enumerate(COLUMNS, start=1):
            _set_text_cell(ws, 2, col_idx, name)
            cell = ws.cell(row=2, column=col_idx)
            cell.font = Font(bold=True, size=10)
        date_cell = ws.cell(row=3, column=4, value=today)
        date_cell.number_format = DATE_FORMAT
    else:
        # template already contains rows 1-3; only override A1 and the date cell
        _set_text_cell(ws, 1, 1, title)
        date_cell = ws.cell(row=3, column=4, value=today)
        date_cell.number_format = DATE_FORMAT


def _prepare_template(wb: Workbook) -> Any:
    ws = wb.active
    for sheet in tuple(wb.worksheets):
        if sheet is not ws:
            wb.remove(sheet)
    ws.sheet_state = "visible"
    if ws.max_row >= 4:
        ws.delete_rows(4, ws.max_row - 3)
    for dimension in ws.row_dimensions.values():
        dimension.hidden = False
    for dimension in ws.column_dimensions.values():
        dimension.hidden = False
    return ws


def _write_object_row(ws: Any, row_idx: int, name: str, number: str = "") -> None:
    """Object row: merged B–F, bold, filled."""
    _set_text_cell(ws, row_idx, 1, number or "")
    ws.merge_cells(start_row=row_idx, start_column=2, end_row=row_idx, end_column=6)
    cell = ws.cell(row=row_idx, column=2)
    cell.value = name
    if cell.data_type == "f":
        cell.data_type = "s"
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
    _set_text_cell(ws, row_idx, 1, str(node.get("number") or ""))
    _set_text_cell(ws, row_idx, 2, str(node.get("name") or ""))
    _set_text_cell(ws, row_idx, 3, str(node.get("executor") or ""))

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
            if state.done_date is not None:
                # Executed stage: E cell stays green with "исполнен" marker
                end_cell.fill = FILL_TRAFFIC["🟢"]
                end_cell.number_format = f'{DATE_FORMAT} "исполнен"'
            else:
                word = _TRAFFIC_MARKERS.get(colour)
                if word is not None:
                    end_cell.number_format = f'{DATE_FORMAT} "{word}"'

    if state.done_date is not None:
        for col in range(1, 7):
            ws.cell(row=row_idx, column=col).fill = FILL_DONE

    progress = node.get("_progress_text")
    if progress:
        progress_cell = ws.cell(row=row_idx, column=6)
        progress_cell.value = progress
        if progress_cell.data_type == "f":
            progress_cell.data_type = "s"
        progress_cell.alignment = Alignment(wrap_text=True)


def _write_group_row(ws: Any, row_idx: int, node: dict[str, Any]) -> None:
    """Group row: dates empty per §7.2."""
    _set_text_cell(ws, row_idx, 1, str(node.get("number") or ""))
    _set_text_cell(ws, row_idx, 2, str(node.get("name") or ""))
    _set_text_cell(ws, row_idx, 3, str(node.get("executor") or ""))
    _set_text_cell(ws, row_idx, 6, "")


def _node_address(node: dict[str, Any]) -> str:
    """Return the node's address per SPEC §4.1 (number field)."""
    number = node.get("number")
    if number:
        return str(number)
    return ""


def _node_address_map(
    nodes: dict[str, dict[str, Any]],
    states: dict[str, NodeDateState],
) -> dict[str, str]:
    """Build address map: number if present, else <parent address>#<sort_order+1>."""
    cache: dict[str, str] = {}

    def _addr(node_id: str) -> str:
        if node_id in cache:
            return cache[node_id]
        node = nodes.get(node_id, {})
        number = node.get("number")
        if number:
            addr = str(number)
        else:
            state = states.get(node_id)
            if state is not None and state.parent_id:
                parent_addr = _addr(state.parent_id)
                addr = f"{parent_addr}#{node.get('sort_order', 0) + 1}"
            else:
                addr = str(node.get("sort_order", 0) + 1)
        cache[node_id] = addr
        return addr

    return {nid: _addr(nid) for nid in nodes}


def _append_text_row(ws: Any, values: list[Any]) -> None:
    """Append a row forcing string cells to data_type 's' (not formula, R6)."""
    ws.append(values)
    for cell in ws[ws.max_row]:
        if cell.data_type == "f":
            cell.data_type = "s"


def _write_confirmation_sheet(
    wb: Workbook,
    conn: sqlite3.Connection,
    nodes: dict[str, dict[str, Any]],
    visible_ids: set[str],
    report_order: list[str] | None = None,
    states: dict[str, NodeDateState] | None = None,
) -> None:
    """Confirmations sheet per §7.2 (отдельный лист)."""
    ws = wb.create_sheet(title="Подтверждения")
    _append_text_row(ws, ["Узел", "Мероприятие", "Подтверждение"])
    ids = report_order if report_order else sorted(visible_ids)
    address_map = _node_address_map(nodes, states) if states else {}
    for node_id in ids:
        row = conn.execute("SELECT confirmation FROM nodes WHERE id = ?", (node_id,)).fetchone()
        confirmation = row[0] if row is not None and row[0] is not None else None
        if confirmation is None:
            continue
        node = nodes.get(node_id, {})
        addr = address_map.get(node_id, _node_address(node))
        _append_text_row(ws, [addr, node.get("name", ""), confirmation])


def _write_custom_fields_sheet(
    wb: Workbook,
    conn: sqlite3.Connection,
    nodes: dict[str, dict[str, Any]],
    visible_ids: set[str],
    report_order: list[str] | None = None,
    states: dict[str, NodeDateState] | None = None,
) -> None:
    """Custom fields sheet per §7.2 (отдельный лист)."""
    ws = wb.create_sheet(title="Пользовательские поля")
    _append_text_row(ws, ["Узел", "Мероприятие", "Поле", "Тип", "Значение"])
    ids = report_order if report_order else sorted(visible_ids)
    address_map = _node_address_map(nodes, states) if states else {}
    for node_id in ids:
        field_rows = conn.execute(
            "SELECT field_name, field_type, value FROM custom_fields "
            "WHERE node_id = ? ORDER BY field_name",
            (node_id,),
        ).fetchall()
        node = nodes.get(node_id, {})
        for field_name, field_type, value in field_rows:
            addr = address_map.get(node_id, _node_address(node))
            _append_text_row(ws, [addr, node.get("name", ""), field_name, field_type, value])


def _setup_print(ws: Any, *, preserve_layout: bool = False) -> None:
    """Print setup; fitToPage always, widths/alignment only without template (R7)."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = True
    ws.page_setup.fitToHeight = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:3"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    if preserve_layout:
        return
    for col_letter, width in COLUMN_WIDTHS.items():
        ws.column_dimensions[col_letter].width = width
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, min_col=1, max_col=6):
        for cell in row:
            if cell.column in WRAP_COLUMNS:
                cell.alignment = Alignment(wrap_text=True)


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

    nodes = _node_payloads(conn, states, set())

    if all_objects:
        root_ids = [node_id for node_id, state in states.items() if state.parent_id is None]
        roots = sorted(root_ids, key=lambda rid: _sibling_sort_key(nodes.get(rid), rid))
    else:
        assert object_id is not None
        if object_id not in states:
            raise pack_error("NODE_NOT_FOUND", f"Объект {object_id!r} не найден.", node=object_id)
        roots = [object_id]

    if template_path is not None:
        wb = load_workbook(template_path)
        ws = _prepare_template(wb)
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

    row_idx = 4
    # Collect all visible IDs per root for report order and sheet writing
    per_root_order: dict[str, list[str]] = {}
    for root in roots:
        root_state = states[root]
        root_node = nodes.get(root, {"name": root})

        if all_objects or root_state.parent_id is None:
            _write_object_row(
                ws, row_idx, str(root_node.get("name", root)), root_node.get("number", "")
            )
            row_idx += 1

        visible_ids = _collect_visible_ids(states, root_id=root, hide_done=hide_done)
        ordered = _order_tree(root, states, visible_ids, nodes)
        per_root_order[root] = ordered

        for node_id in ordered:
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

    # One confirmation and one custom_fields sheet per book, rows in report order (R8: root first)
    sheet_order: list[str] = []
    for root in roots:
        if not states[root].is_excluded:
            sheet_order.append(root)
        sheet_order.extend(per_root_order[root])

    all_visible_ids: set[str] = set(sheet_order)
    _write_confirmation_sheet(
        wb,
        conn,
        nodes,
        all_visible_ids,
        report_order=sheet_order,
        states=states,
    )
    _write_custom_fields_sheet(
        wb,
        conn,
        nodes,
        all_visible_ids,
        report_order=sheet_order,
        states=states,
    )

    _setup_print(ws, preserve_layout=template_path is not None)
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
