"""CLI commands for import."""

import json
from pathlib import Path

import typer

from docflow.cli._common import emit, handle_error, open_db_connection
from docflow.import_export.errors import PackError
from docflow.import_export.json_pack import import_pack
from docflow.operations.errors import OperationError

app = typer.Typer()


@app.command()
def import_json(
    ctx: typer.Context,
    file_path: str = typer.Argument(..., help="Path to JSON import file"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Validate without applying"),
    actor: str = typer.Option("user", "--actor", help="Actor: user or agent"),
    json_mode: bool = typer.Option(False, "--json", help="Output in JSON format"),
) -> None:
    """Import data from JSON pack."""
    conn = open_db_connection()
    try:
        file = Path(file_path)
        if not file.exists():
            handle_error(
                PackError(
                    "INVALID_DATA",
                    f"Файл не найден: {file_path}",
                    exit_code=3,
                )
            )

        data = json.loads(file.read_text(encoding="utf-8"))
        result = import_pack(conn, data, dry_run=dry_run, actor=actor)

        if dry_run:
            if json_mode:
                emit(
                    {
                        "dry_run": True,
                        "applied": result.applied,
                        "counts": result.counts,
                        "warnings": result.warnings,
                    },
                    json_mode=True,
                )
            else:
                nodes = result.counts.get("nodes", 0)
                warns = len(result.warnings)
                msg = f"СухойRun: применено={result.applied}"
                msg += f", создано={nodes} узлов"
                msg += f", предупреждения={warns}"
                emit(msg)
        else:
            if json_mode:
                emit(
                    {
                        "imported": True,
                        "applied": result.applied,
                        "counts": result.counts,
                        "audit_id": result.audit_id,
                        "backup_path": str(result.backup_path) if result.backup_path else None,
                    },
                    json_mode=True,
                )
            else:
                msg = f"Применено: {result.applied}. "
                msg += f"Создано: {result.counts}. "
                msg += f"Резервная копия: {result.backup_path}"
                emit(msg)
    except PackError as e:
        handle_error(e)
    except OperationError as e:
        handle_error(e)
    finally:
        conn.close()
