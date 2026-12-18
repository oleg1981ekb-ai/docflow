"""CLI commands for log management."""

import sqlite3

import questionary
import typer

from docflow.cli._common import (
    emit,
    handle_error,
    is_interactive,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.operations.errors import OperationError
from docflow.operations.progress import progress_add

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


@app.command()
def add(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    text: str = typer.Argument(..., help="Progress log text"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
) -> None:
    """Add a progress log entry."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            confirmed = questionary.confirm("Добавить запись хода выполнения?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        progress_add(conn, node_id, text, actor="user")
        if json_mode:
            emit({"progress_added": True, "node_id": node_id, "text": text}, json_mode=True)
        else:
            emit({"added": True, "node_id": node_id, "text": text})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
