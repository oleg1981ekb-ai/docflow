"""CLI commands for field management."""

import typer

from docflow.cli._common import (
    emit,
    handle_error,
    open_db_connection,
    resolve_node,
)
from docflow.import_export.errors import PackError
from docflow.operations.errors import OperationError
from docflow.operations.node import node_update

app = typer.Typer()


@app.command()
def set(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    field_name: str = typer.Argument(..., help="Field name"),
    field_value: str = typer.Argument(..., help="Field value"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Set a custom field value."""
    conn = open_db_connection()
    try:
        node_id = resolve_node(conn, number)
        result = node_update(
            conn,
            node_id,
            internal_note=f"{field_name}={field_value}",
            actor="user",
        )
        if json_mode:
            emit(
                {"node_id": result.entity_id, "field": field_name, "value": field_value},
                json_mode=True,
            )
        else:
            emit({"set": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def list(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """List custom fields for a node."""
    conn = open_db_connection()
    try:
        node_id = resolve_node(conn, number)
        rows = conn.execute(
            "SELECT field_name, field_type, value FROM custom_fields WHERE node_id = ?",
            (node_id,),
        ).fetchall()
        data = [{"name": row[0], "type": row[1], "value": row[2]} for row in rows]
        if json_mode:
            emit(data, json_mode=True)
        else:
            if not data:
                emit("Пользовательские поля не найдены")
                return
            for f in data:
                emit(f"{f['name']} ({f['type']}): {f['value']}")
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def delete(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    field_name: str = typer.Argument(..., help="Field to delete"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Delete a custom field."""
    conn = open_db_connection()
    try:
        node_id = resolve_node(conn, number)
        conn.execute(
            "DELETE FROM custom_fields WHERE node_id = ? AND field_name = ?",
            (node_id, field_name),
        )
        conn.commit()
        if json_mode:
            emit({"deleted": True, "field": field_name, "node_id": node_id}, json_mode=True)
        else:
            emit({"deleted": True})
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
