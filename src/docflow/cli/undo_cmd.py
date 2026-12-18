"""CLI command for undo."""

import questionary
import typer

from docflow.cli._common import emit, handle_error, is_interactive, open_db_connection
from docflow.import_export.errors import PackError
from docflow.operations.errors import OperationError
from docflow.operations.undo import undo as undo_operation

app = typer.Typer()


@app.command()
def undo(
    ctx: typer.Context,
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
    yes: bool = typer.Option(False, "--yes", help="Skip confirmation"),
) -> None:
    """Undo the last operation."""
    conn = open_db_connection()
    try:
        interactive = is_interactive(json_mode) and not yes
        if interactive:
            confirmed = questionary.confirm("Отменить последнюю операцию?").ask()
            if not confirmed:
                emit({"cancelled": True})
                return

        result = undo_operation(conn, actor="user")
        if json_mode:
            emit({"undone": True, "audit_id": result.audit_id}, json_mode=True)
        else:
            emit({"undone": True})
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
