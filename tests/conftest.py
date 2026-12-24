"""Запрет пропущенных тестов (AGENTS.md: 0 skipped)."""

from __future__ import annotations

from typing import Any

SKIP_MESSAGE: str = "Пропущенные тесты запрещены (AGENTS.md: 0 skipped)"

_skipped_seen: bool = False


def pytest_runtest_logreport(report: Any) -> None:
    """Отметить пропуск теста, если он был."""
    global _skipped_seen
    if getattr(report, "skipped", False):
        _skipped_seen = True


def pytest_sessionfinish(session: Any, exitstatus: Any) -> None:
    """Если есть skipped, выйти с кодом 1 (закон «0 skipped» без исключений)."""
    global _skipped_seen
    if _skipped_seen:
        terminal = session.config.pluginmanager.get_plugin("terminalreporter")
        if terminal is not None:
            terminal.write_line(SKIP_MESSAGE)
        else:
            print(SKIP_MESSAGE)
        session.exitstatus = 1
        _skipped_seen = False
