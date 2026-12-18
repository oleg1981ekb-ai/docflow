"""CLI commands for export."""

import json
from pathlib import Path

import typer

from docflow.cli._common import emit, handle_error, open_db_connection
from docflow.import_export.errors import PackError
from docflow.import_export.json_pack import export_pack
from docflow.operations.errors import OperationError

app = typer.Typer()


@app.command()
def export_json(
    ctx: typer.Context,
    file_path: str = typer.Argument(..., help="Path to export JSON file"),
    object_id: str | None = typer.Option(None, "--object", help="Object/root node ID"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Export data to JSON pack."""
    conn = open_db_connection()
    try:
        result = export_pack(conn, object_id=object_id)
        file = Path(file_path)
        file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        nodes_count = len(result.get("nodes", []))
        links_count = len(result.get("links", []))
        if json_mode:
            emit(
                {"exported": True, "file": file_path, "nodes": nodes_count, "links": links_count},
                json_mode=True,
            )
        else:
            emit(f"Экспортировано в {file_path}: {nodes_count} узлов, {links_count} связей")
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
