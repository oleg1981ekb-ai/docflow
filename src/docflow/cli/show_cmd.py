"""CLI commands for show/find/due."""

import sqlite3
from typing import Any

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.import_export.serializers import (
    serialize_node,
    serialize_node_tree,
)
from docflow.operations.errors import OperationError

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


def _render_children(node: dict[str, Any], indent: int = 0) -> None:
    number = str(node.get("number") or "")
    name = str(node.get("name") or "")
    typer.echo(f"{'  ' * indent}{number} {name}".rstrip())
    for child in node.get("children") or ():
        _render_children(child, indent + 1)


@app.command()
def show(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID to show"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    depth: int = typer.Option(1, "--depth", help="Recursion depth for children"),
) -> None:
    """Show node card with details."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        if json_mode:
            emit(serialize_node_tree(conn, node_id, depth), json_mode=True)
        else:
            # Build human-readable card
            node_data = serialize_node(conn, node_id)
            lines = [
                f"Номер: {node_data.get('number', 'N/A')}",
                f"Название: {node_data.get('name', 'N/A')}",
                f"Тип: {node_data.get('node_type', 'N/A')}",
                f"Исполнитель: {node_data.get('executor', 'N/A')}",
                f"Дата начала: {node_data.get('start_date', 'N/A')}",
                f"Дата окончания: {node_data.get('end_date', 'N/A')}",
                f"Группа: {node_data.get('is_group', False)}",
                f"Эффективное начало: {node_data.get('effective_start', 'N/A')}",
                f"Эффективное окончание: {node_data.get('effective_end', 'N/A')}",
            ]
            emit("\n".join([ln for ln in lines if ln != "N/A"]))
            tree = serialize_node_tree(conn, node_id, depth)
            for child in tree.get("children") or ():
                _render_children(child, 1)
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
