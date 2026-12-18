"""CLI commands for node management."""

import sqlite3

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
from docflow.operations.node import (
    node_baseline_revise,
    node_create,
    node_delete,
    node_done,
    node_exclude,
    node_include,
    node_renumber,
    node_undone,
    node_update,
)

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
    parent: str | None = typer.Option(None, "--parent", help="Parent node number/ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Add a new node."""
    conn = _open_db(ctx)
    try:
        parent_id = resolve_node(conn, parent) if parent else None
        result = node_create(
            conn,
            name=name,
            node_type="stage",
            parent_id=parent_id,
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


@app.command()
def edit(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    name: str | None = typer.Option(None, "--name", help="New name"),
    executor: str | None = typer.Option(None, "--executor", help="New executor"),
    start: str | None = typer.Option(None, "--start", help="New start date DD.MM.YYYY"),
    end: str | None = typer.Option(None, "--end", help="New end date DD.MM.YYYY"),
    pin: bool | None = typer.Option(None, "--pin/--unpin", help="Set/unset manual override"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Edit a node's fields."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        result = node_update(
            conn,
            node_id,
            name=name,
            executor=executor,
            start_date=start,
            end_date=end,
            manual_override=pin,
            actor="user",
        )

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"updated": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def done(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    done_date: str = typer.Option(..., "--done-date", help="Date of completion DD.MM.YYYY"),
    confirmation: str = typer.Option(..., "--confirmation", help="Confirmation text"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
):
    """Mark a node as done."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            from docflow.cli._common import questionary

            confirmed = questionary.confirm("Подтвердить исполнение?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = node_done(
            conn,
            node_id,
            done_date=done_date,
            confirmation=confirmation,
            actor="user",
        )

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"done": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def undone(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    reason: str = typer.Option(..., "--reason", help="Reason for unlocking"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
):
    """Unmark a previously done node."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            from docflow.cli._common import questionary

            confirmed = questionary.confirm("Разблокировать этап?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = node_undone(conn, node_id, reason=reason, actor="user")

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"undone": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def exclude(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
):
    """Exclude a node from calculation."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            from docflow.cli._common import questionary

            confirmed = questionary.confirm("Исключить этап?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = node_exclude(conn, node_id, actor="user")

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"excluded": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def include(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Include a previously excluded node."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        result = node_include(conn, node_id, actor="user")

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"included": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def delete(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
):
    """Delete a node and its subtree."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            from docflow.cli._common import questionary

            confirmed = questionary.confirm("Удалить этап и все подпункты?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = node_delete(conn, node_id, actor="user")

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"deleted": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command()
def renumber(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Current node number or ID"),
    new_number: str = typer.Argument(..., help="New node number"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
):
    """Change a node's number."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        result = node_renumber(conn, node_id, new_number, actor="user")

        if json_mode:
            emit(
                {"node_id": result.entity_id, "new_number": new_number},
                json_mode=True,
            )
        else:
            emit({"renumbered": True, "new_number": new_number})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()


@app.command("baseline-revise")
def baseline_revise(
    ctx: typer.Context,
    number: str = typer.Argument(..., help="Node number or ID"),
    new_start: str = typer.Option(..., "--start", help="New baseline start DD.MM.YYYY"),
    new_end: str = typer.Option(..., "--end", help="New baseline end DD.MM.YYYY"),
    reason: str = typer.Option(..., "--reason", help="Reason for revision"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
):
    """Revise baseline dates for a node."""
    conn = _open_db(ctx)
    try:
        node_id = resolve_node(conn, number)
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            from docflow.cli._common import questionary

            confirmed = questionary.confirm("Пересмотреть базовый план?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = node_baseline_revise(conn, node_id, new_start, new_end, reason, actor="user")

        if json_mode:
            emit({"node_id": result.entity_id}, json_mode=True)
        else:
            emit({"baseline_revised": True, "node_id": result.entity_id})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
