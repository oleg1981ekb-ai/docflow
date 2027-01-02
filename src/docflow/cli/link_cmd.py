"""CLI commands for link management."""

import sqlite3
from typing import Any

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.core.ordering import sibling_sort_key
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


def _node_sort_key(node: tuple[Any, ...]) -> tuple[int, tuple[int, ...] | tuple[int, str, str]]:
    node_id, number, sort_order, created_at = node
    return sibling_sort_key(number, int(sort_order), str(created_at), str(node_id))


def _display_ref(node: tuple[Any, ...]) -> str:
    node_id, number, _sort_order, _created_at = node
    text = str(number).strip() if number is not None else ""
    return text or str(node_id)


@app.command()
def list(
    ctx: typer.Context,
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """List all dependency links."""
    conn = _open_db(ctx)
    try:
        link_rows = conn.execute(
            "SELECT id, pred_id, succ_id, lag_days, created_at FROM dependencies"
        ).fetchall()
        node_rows = {
            str(row[0]): (str(row[0]), row[1], row[2], str(row[3]))
            for row in conn.execute("SELECT id, number, sort_order, created_at FROM nodes")
        }
        links = [
            {
                "id": str(row[0]),
                "pred_id": str(row[1]),
                "succ_id": str(row[2]),
                "lag": row[3],
                "created_at": str(row[4]),
            }
            for row in link_rows
        ]
        links.sort(
            key=lambda link: (
                _node_sort_key(node_rows[link["pred_id"]]),
                _node_sort_key(node_rows[link["succ_id"]]),
                link["created_at"],
                link["id"],
            )
        )
        data = [
            {
                "id": link["id"],
                "pred": _display_ref(node_rows[link["pred_id"]]),
                "succ": _display_ref(node_rows[link["succ_id"]]),
                "lag": link["lag"],
                "created": link["created_at"],
            }
            for link in links
        ]
        if json_mode:
            emit(data, json_mode=True)
        else:
            for item in data:
                emit(
                    f"Связь {item['pred']} → {item['succ']} (лаг {item['lag']} дн, id {item['id']})"
                )
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
