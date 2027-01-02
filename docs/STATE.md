# STATE (сгенерировано)
Файл собирает scripts/gen_state.py из файлов репозитория. Руками не править.
Обновить: python scripts/gen_state.py. Проверка: python scripts/gen_state.py --check.

## SPEC
- файл: docs/SPEC.md
- sha256 (8): 0dcef8aa
- строк: 283

## HANDOFF
- main (точка сверки): 60ce52272d757b1dcad507f7597fce7c4d61501d
- Next:
  - TASK 6.1b MERGE: PR #42 (feat/t6-1b-node-order) — после APPROVE; ожидаемый head sha фиксирует архитектор в MERGE-задании
  - TASK 6.1c: init --template и шаблон в export
  - TASK 6.1d: проверка в LibreOffice, тег v1.0.0
  - Необязательно: сверка с DeepWiki (индексация подтверждена владельцем 2026-12-22); запасной ревьюер (вне MVP); RTK у Kilo на пробу; DOCS-SYNC-AGENT и бейдж DeepWiki в README (с согласия владельца) после v1.0.0

## ADR
| № | Название | Статус | Дата |
| 0001 | Начальная схема БД и политика миграций | Accepted | 2026-12-16 |
| 0002 | Операции, аудит и undo | Accepted | 2026-12-16 |
| 0003 | Date engine and recalculation | Accepted | 2026-12-16 |
| 0004 | Versioned JSON pack import/export | Accepted | 2026-12-17 |
| 0005 | CLI Surface (Typer + Questionary) | Accepted | 2026-12-18 |
| 0006 | Export contract and traffic-light marker | Accepted | 2026-12-18 |
| 0007 | Traffic-light marker in XLSX number format | Accepted | 2026-12-24 |
| 0008 | Рабочий процесс | Accepted | 2026-12-21 |
- файлов ADR: 8

## Инструкции (docs/instructions)
- 00-report.md: updated 2026-12-19
- 10-verification.md: updated 2026-12-30
- 11-task-template.md: updated 2026-12-27
- 12-token-economy.md: updated 2026-12-30
- 13-architect.md: updated 2026-12-30
- 14-process.md: updated 2026-12-29
- 15-repo-settings.md: updated 2026-12-24
- 16-rehearsal.md: updated 2026-12-22
- 17-owner-agreement.md: updated 2026-12-23
- 18-architect-facts.md: updated 2026-12-23
- 19-reviewer.md: updated 2026-12-30
- README.md: updated 2026-12-29

## Скиллы (.kilo/skills и .claude/skills)
- docflow-full-report: копии идентичны: да
- docflow-handoff: копии идентичны: да
- docflow-merge: копии идентичны: да
- docflow-start: копии идентичны: да

## Проверки CI
- ruff check
- ruff format --check
- python -m mypy
- python -m pytest -q -p no:cacheprovider --tb=short --cov=src/docflow --cov-report=term:skip-covered --cov-fail-under=78

## Защищённые файлы
- AGENTS.md, CLAUDE.md, docs/SPEC.md, README.md, pyproject.toml, .gitignore
