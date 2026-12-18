"""CLI commands for due."""

import sqlite3

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
)
from docflow.import_export.errors import PackError
from docflow.import_export.serializers import serialize_due
from docflow.operations.errors import OperationError

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


@app.command()
def due(
    ctx: typer.Context,
    days: int = typer.Option(7, "--days", help="Look ahead days (default 7)"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Show overdue and upcoming due stages."""
    conn = _open_db(ctx)
    try:
        due_list = serialize_due(conn, days=days)
        if json_mode:
            emit(due_list, json_mode=True)
        else:
            if not due_list:
                emit("Просроченных этапов нет")
                return
            for item in due_list:
                lines = [
                    f"{item.get('number', '')} {item.get('name', '')}",
                    f"  окончание: {item.get('effective_end', '')}",
                    f"  осталось дней: {item.get('days_remaining', 0)}",
                ]
                emit(" | ".join(line for line in lines if line != ""))
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
