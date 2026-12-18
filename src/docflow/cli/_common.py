"""Common utilities for docflow CLI."""

import json
import sqlite3
import sys
from typing import Any

__all__ = [
    "resolve_node",
    "emit",
    "is_interactive",
    "open_db_connection",
    "format_date_ru",
    "handle_error",
]

import typer

from docflow.cli.errors import handle_error  # noqa: F401


def resolve_node(conn: sqlite3.Connection, ref: str, id_flag: bool = False) -> str:
    """Resolve a node reference to a node ID.

    If id_flag is True, ref is treated as a node ID directly.
    Otherwise, look up by number first, then fall back to treating ref as ID.
    """
    if id_flag:
        return ref

    row = conn.execute("SELECT id FROM nodes WHERE number = ?", (ref,)).fetchone()
    if row is not None:
        return str(row[0])

    return ref


def emit(data: Any, json_mode: bool = False) -> None:
    """Emit data to stdout: JSON if json_mode, otherwise human-readable."""
    if json_mode:
        typer.echo(json.dumps(data, ensure_ascii=False))
    else:
        if isinstance(data, dict):
            _render_dict(data)
        elif isinstance(data, list):
            _render_list(data)
        else:
            typer.echo(str(data))


def _render_dict(d: dict[str, Any], indent: int = 0) -> None:
    prefix = "  " * indent
    for key, value in d.items():
        if isinstance(value, dict):
            typer.echo(f"{prefix}{key}:")
            _render_dict(value, indent + 1)
        elif isinstance(value, list):
            typer.echo(f"{prefix}{key}:")
            for item in value:
                if isinstance(item, dict):
                    _render_dict(item, indent + 1)
                else:
                    typer.echo(f"{prefix}  - {item}")
        else:
            typer.echo(f"{prefix}{key}: {value}")


def _render_list(items: list[Any]) -> None:
    for item in items:
        if isinstance(item, dict):
            _render_dict(item)
        else:
            typer.echo(f"  - {item}")


def is_interactive(json_mode: bool = False) -> bool:
    """Check if running interactively (tty and not json mode)."""
    return sys.stdin.isatty() and not json_mode


def open_db_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a database connection at the given path or default path."""
    from docflow.db.connection import default_db_path, open_db

    path = db_path or str(default_db_path())
    return open_db(__import__("pathlib").Path(path))


def format_date_ru(value: str | None) -> str | None:
    """Format a date from ISO to Russian format."""
    if value is None:
        return None
    try:
        from docflow.core.date_engine import format_date_iso, parse_date

        parsed = parse_date(value)
        return format_date_iso(parsed)
    except ValueError:
        return value
