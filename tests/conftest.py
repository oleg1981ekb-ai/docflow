"""Запрет пропущенных тестов (AGENTS.md: 0 skipped)."""

from __future__ import annotations

import os
from typing import Any

SKIP_MESSAGE: str = "Пропущенные тесты запрещены (AGENTS.md: 0 skipped)"

_skipped_seen: bool = False


def pytest_runtest_logreport(report: Any) -> None:
    """Отметить пропуск теста, если он был."""
    global _skipped_seen
    if getattr(report, "skipped", False):
        _skipped_seen = True


def pytest_sessionfinish(session: Any, exitstatus: Any) -> None:
    """Если есть skipped и DOCFLOW_ALLOW_SKIP != 1, напечатать предупреждение и выйти с кодом 1."""
    global _skipped_seen
    if os.environ.get("DOCFLOW_ALLOW_SKIP") == "1":
        _skipped_seen = False
        return
    if _skipped_seen:
        terminal = session.config.pluginmanager.get_plugin("terminalreporter")
        if terminal is not None:
            terminal.write_line(SKIP_MESSAGE)
        else:
            print(SKIP_MESSAGE)
        session.exitstatus = 1
        _skipped_seen = False
