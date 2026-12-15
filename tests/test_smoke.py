"""Базовые проверки пакета docflow."""

import re

from typer.testing import CliRunner

from docflow import __version__, cli, core, db, domain, import_export
from docflow.cli.main import app


def test_version_has_semver_shape() -> None:
    assert __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_subpackages_import() -> None:
    assert all((cli, core, db, domain, import_export))


def test_version_option() -> None:
    result = CliRunner().invoke(app, ["--version"])

    assert result.exit_code == 0
    assert f"docflow {__version__}" in result.output
