"""CLI commands for export."""

import json
import sqlite3
from pathlib import Path

import typer

from docflow.cli._common import emit, handle_error, open_db_connection
from docflow.db.connection import default_template_path
from docflow.import_export.errors import PackError, pack_error
from docflow.import_export.json_pack import export_pack
from docflow.import_export.xlsx_report import write_report
from docflow.operations.errors import OperationError


def _resolve_export_object(
    conn: sqlite3.Connection,
    ref: str,
    *,
    id_flag: bool,
    roots_only: bool,
) -> str:
    """Разрешить ссылку --object/--id в node id по правилам C2 (TASK 6.1a)."""
    if id_flag:
        row = conn.execute("SELECT id, parent_id FROM nodes WHERE id = ?", (ref,)).fetchone()
        if row is None:
            raise pack_error("NODE_NOT_FOUND", f"Узел {ref!r} не найден.")
        if roots_only and row[1] is not None:
            raise pack_error("NODE_NOT_FOUND", f"Узел {ref!r} не является корнем объекта.")
        return str(row[0])
    if roots_only:
        rows = conn.execute(
            "SELECT id FROM nodes WHERE number = ? AND parent_id IS NULL",
            (ref,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT id FROM nodes WHERE number = ?", (ref,)).fetchall()
    if not rows:
        raise pack_error("NODE_NOT_FOUND", f"Узел {ref!r} не найден.")
    if len(rows) > 1:
        raise pack_error("INVALID_ARGUMENT", f"Найдено несколько узлов с номером {ref!r}.")
    return str(rows[0][0])


def export(
    ctx: typer.Context,
    object_id: str | None = typer.Option(None, "--object", help="Номер объекта/корневого узла"),
    id_flag: bool = typer.Option(False, "--id", help="Воспринимать --object как ID узла"),
    all_objects: bool = typer.Option(False, "--all", help="Экспорт всех объектов"),
    out: str = typer.Option(..., "--out", help="Путь к XLSX файлу"),
    title: str | None = typer.Option(
        None, "--title", help="Заголовок сводного отчёта (только с --all)"
    ),
    hide_done: bool = typer.Option(False, "--hide-done", help="Скрыть выполненные этапы"),
    traffic_light: bool = typer.Option(False, "--traffic-light", help="Раскрасить по светофору"),
    json_mode: bool = typer.Option(False, "--json", help="Вывод в формате JSON"),
) -> None:
    """Экспорт отчёта в XLSX."""
    conn = open_db_connection()
    try:
        if (object_id is not None) == all_objects:
            handle_error(
                pack_error(
                    "INVALID_ARGUMENT",
                    "Укажите ровно одно из --object / --all.",
                )
            )
        if title is not None and not all_objects:
            handle_error(
                pack_error(
                    "INVALID_ARGUMENT",
                    "--title допустим только с --all.",
                )
            )
        obj_id: str | None = None
        if object_id is not None:
            obj_id = _resolve_export_object(conn, object_id, id_flag=id_flag, roots_only=True)
        template_path = default_template_path()
        write_report(
            conn,
            out,
            object_id=obj_id,
            all_objects=all_objects,
            hide_done=hide_done,
            traffic_light=traffic_light,
            title=title,
            template_path=str(template_path) if template_path.is_file() else None,
        )
        if json_mode:
            emit({"exported": True, "file": out}, json_mode=True)
        else:
            emit(f"Отчёт сохранён в {out}")
    except (PackError, OperationError, OSError) as e:
        handle_error(e)
    finally:
        conn.close()


def export_json(
    ctx: typer.Context,
    file_path: str = typer.Argument(..., help="Путь к файлу JSON экспорта"),
    object_id: str | None = typer.Option(None, "--object", help="Номер узла"),
    id_flag: bool = typer.Option(False, "--id", help="Воспринимать --object как ID узла"),
    json_mode: bool = typer.Option(False, "--json", help="Вывод в формате JSON"),
) -> None:
    """Экспорт JSON пакета."""
    conn = open_db_connection()
    try:
        node_id: str | None = None
        if object_id is not None:
            node_id = _resolve_export_object(conn, object_id, id_flag=id_flag, roots_only=False)
        result = export_pack(conn, object_id=node_id)
        file = Path(file_path)
        file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        nodes_count = len(result.get("nodes", []))
        links_count = len(result.get("links", []))
        if json_mode:
            emit(
                {
                    "exported": True,
                    "file": file_path,
                    "nodes": nodes_count,
                    "links": links_count,
                },
                json_mode=True,
            )
        else:
            emit(f"Экспортировано в {file_path}: {nodes_count} узлов, {links_count} связей")
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
