"""Точка входа CLI docflow."""

from typing import Annotated

import typer

from docflow import __version__

app = typer.Typer()


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"docflow {__version__}")
        raise typer.Exit(code=0)


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=version_callback, is_eager=True),
    ] = False,
) -> None:
    """Учёт этапов и документов объектов капитального строительства."""
