"""CLI command for initializing the database and saved XLSX template."""

import os
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Annotated
from zipfile import BadZipFile

import typer
from openpyxl import load_workbook  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import (  # type: ignore[import-untyped]  # openpyxl has no installed stubs
    InvalidFileException,
)

from docflow.cli._common import emit, handle_error
from docflow.db import connection
from docflow.db.runner import MigrationError, apply_migrations
from docflow.import_export.errors import PackError, pack_error


def _validate_template(path: Path) -> None:
    if path.suffix.lower() != ".xlsx" or not path.is_file():
        raise pack_error("INVALID_ARGUMENT", f"Файл шаблона XLSX не найден: {path}")
    try:
        workbook = load_workbook(path, read_only=True)
        workbook.close()
    except (BadZipFile, InvalidFileException, OSError, ValueError, KeyError, IndexError) as exc:
        raise pack_error("INVALID_ARGUMENT", f"Некорректный файл XLSX: {path}") from exc


def _install_template(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".template-",
        suffix=".xlsx",
        dir=target.parent,
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        shutil.copyfile(source, temporary_path)
        os.replace(temporary_path, target)
    finally:
        temporary_path.unlink(missing_ok=True)


def init(
    template: Annotated[Path, typer.Option("--template", help="Путь к файлу шаблона XLSX")],
    json_mode: Annotated[bool, typer.Option("--json", help="Вывод в формате JSON")] = False,
) -> None:
    """Инициализировать базу и сохранить шаблон XLSX."""
    try:
        _validate_template(template)
        template_path = connection.default_template_path()
        _install_template(template, template_path)

        conn = connection.open_db(connection.default_db_path())
        try:
            migration_result = apply_migrations(conn, backup=True)
        finally:
            conn.close()
    except PackError as exc:
        handle_error(exc)
        return
    except (OSError, sqlite3.Error, MigrationError) as exc:
        handle_error(exc)
        return

    if json_mode:
        emit(
            {
                "initialized": True,
                "template": str(template_path),
                "migrations_applied": len(migration_result.applied),
            },
            json_mode=True,
        )
    else:
        emit(f"Шаблон сохранён: {template_path}")
