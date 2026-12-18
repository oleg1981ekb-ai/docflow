"""CLI commands for object management."""

import sqlite3

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.import_export.json_pack import export_pack
from docflow.import_export.serializers import serialize_node
from docflow.operations.errors import OperationError
from docflow.operations.node import node_create

app = typer.Typer()


def _open_db(ctx: typer.Context) -> sqlite3.Connection:
    db_path = ctx.obj.get("db_path") if ctx.obj else None
    return open_db_connection(db_path)


@app.command()
def add(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number, e.g. 5.23.2"),
    name: str = typer.Argument(..., help="Node name"),
    executor: str | None = typer.Option(None, "--executor", help="Executor name"),
    start: str | None = typer.Option(None, "--start", help="Start date DD.MM.YYYY"),
    end: str | None = typer.Option(None, "--end", help="End date DD.MM.YYYY"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Add a new node under the current object."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number, id_flag=False)
        existing = conn.execute("SELECT id FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if existing:
            handle_error(
                PackError(
                    "INVALID_DATA",
                    f"Узел {number} уже существует.",
                    exit_code=3,
                )
            )

        result = node_create(
            conn,
            name=name,
            node_type="stage",
            number=number,
            start_date=start,
            end_date=end,
            executor=executor,
            actor="user",
        )

        if json_mode:
            emit(
                {"node_id": result.entity_id, "number": number, "name": name},
                json_mode=True,
            )
        else:
            emit({"number": number, "name": name, "id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command("list")
def list_objects(
    ctx: typer.Context,
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """List all nodes in the current object."""
    conn = _open_db(ctx)
    try:
        rows = conn.execute(
            "SELECT id, number, name, node_type, start_date, end_date FROM nodes"
        ).fetchall()
        data = [
            {
                "id": str(row[0]),
                "number": row[1],
                "name": row[2],
                "type": row[3],
                "start": row[4],
                "end": row[5],
            }
            for row in rows
        ]
        if json_mode:
            emit(data, json_mode=True)
        else:
            for item in data:
                emit(item)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def show(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID to show"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    depth: int = typer.Option(1, "--depth", help="Recursion depth for children"),
):
    """Show node details."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number, id_flag=False)
        node_data = serialize_node(conn, node_id)
        if json_mode:
            emit(node_data, json_mode=True)
        else:
            emit(node_data)
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def copy(
    ctx: typer.Context,
    new_object_number: str | None = typer.Option(
        None, "--new-number", help="Number for new object's root"
    ),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Copy the current object's structure."""
    conn = _open_db(ctx)
    try:
        obj = export_pack(conn)
        if json_mode:
            emit(obj, json_mode=True)
        else:
            nodes_count = len(obj.get("nodes", []))
            links_count = len(obj.get("links", []))
            emit({"nodes_count": nodes_count, "links_count": links_count})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
