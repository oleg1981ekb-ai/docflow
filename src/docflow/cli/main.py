"""Точка входа CLI docflow."""

from typing import Annotated

import typer

from docflow import __version__
from docflow.cli.due_cmd import due
from docflow.cli.export_cmd import export, export_json
from docflow.cli.field_cmd import app as field_app
from docflow.cli.find_cmd import find
from docflow.cli.history_cmd import history
from docflow.cli.import_cmd import app as import_app
from docflow.cli.init_cmd import init
from docflow.cli.link_cmd import app as link_app
from docflow.cli.log_cmd import app as log_app
from docflow.cli.node_cmd import app as node_app
from docflow.cli.object_cmd import app as object_app
from docflow.cli.show_cmd import show
from docflow.cli.undo_cmd import undo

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
    pass


# Register sub-apps
app.add_typer(object_app, name="object")
app.add_typer(node_app, name="node")
app.add_typer(link_app, name="link")
app.add_typer(log_app, name="log")
app.add_typer(field_app, name="field")
app.add_typer(import_app, name="import")

# Top-level commands: init, show, find, due, history, undo, export, export-json
app.command()(init)
app.command()(show)
app.command()(find)
app.command()(due)
app.command()(history)
app.command()(undo)
app.command()(export)
app.command()(export_json)
