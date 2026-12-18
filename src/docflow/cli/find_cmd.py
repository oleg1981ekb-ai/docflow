"""CLI command for find."""

import sqlite3

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
)
from docflow.import_export.errors import PackError
from docflow.import_export.serializers import serialize_find
from docflow.operations.errors import OperationError

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


@app.command()
def find(
    ctx: typer.Context,
    query: str = typer.Argument(..., help="Search substring for name/number"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Find nodes by substring in name/number."""
    conn = _open_db(ctx)
    try:
        results = serialize_find(conn, query)
        if json_mode:
            emit(results, json_mode=True)
        else:
            if not results:
                emit("Ничего не найдено")
                return
            for item in results:
                emit(f"№ {item.get('number', '')}: {item.get('name', '')}")
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
