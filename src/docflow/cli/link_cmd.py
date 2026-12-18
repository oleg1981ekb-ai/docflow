"""CLI commands for link management."""

import sqlite3

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.operations.errors import OperationError
from docflow.operations.link import link_create, link_delete

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


@app.command()
def add(
    ctx: typer.Context,
    predecessor: str = typer.Argument(..., help="Predecessor node number/ID"),
    successor: str = typer.Argument(..., help="Successor node number/ID"),
    lag: int = typer.Option(0, "--lag", help="Lag in days (can be negative)"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Add a dependency link."""
    conn = _open_db(ctx)
    try:
        pred_id = resolve_node(conn, predecessor)
        succ_id = resolve_node(conn, successor)
        link_create(conn, pred_id, succ_id, lag_days=lag, actor="user")
        if json_mode:
            emit(
                {"link_created": True, "pred": predecessor, "succ": successor, "lag": lag},
                json_mode=True,
            )
        else:
            emit({"link": True, "predecessor": predecessor, "successor": successor, "lag": lag})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def delete(
    ctx: typer.Context,
    link_id: str = typer.Argument(..., help="Link ID to delete"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Delete a dependency link."""
    conn = _open_db(ctx)
    try:
        link_delete(conn, link_id, actor="user")
        if json_mode:
            emit({"link_deleted": True, "link_id": link_id}, json_mode=True)
        else:
            emit({"deleted": True, "link_id": link_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def list(
    ctx: typer.Context,
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """List all dependency links."""
    conn = _open_db(ctx)
    try:
        rows = conn.execute(
            "SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies"
        ).fetchall()
        data = [
            {
                "id": str(row[0]),
                "pred": row[1],
                "succ": row[2],
                "lag": row[3],
                "created": str(row[4]),
            }
            for row in rows
        ]
        if json_mode:
            emit(data, json_mode=True)
        else:
            for item in data:
                emit(f"Связь {item['pred']} → {item['succ']} (лаг {item['lag']} дн)")
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
