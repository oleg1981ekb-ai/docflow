"""Error handling for docflow CLI."""

import sys

import typer

from docflow.import_export.errors import PackError
from docflow.operations.errors import OperationError


def handle_error(err: PackError | OperationError | Exception) -> None:
    """Handle an error: print to stderr and exit with appropriate code."""
    if isinstance(err, PackError):
        d = err.to_dict()
        typer.echo(f"{d['code']}: {d['message']}", err=True)
        if d.get("node"):
            typer.echo(f"  node: {d['node']}", err=True)
        if d.get("field"):
            typer.echo(f"  field: {d['field']}", err=True)
        sys.exit(err.exit_code)
    elif isinstance(err, OperationError):
        typer.echo(f"{err.code}: {err.message}", err=True)
        sys.exit(1)
    else:
        typer.echo(f"Error: {err}", err=True)
        sys.exit(1)
