# STATE (сгенерировано)
Файл собирает scripts/gen_state.py из файлов репозитория. Руками не править.
Обновить: python scripts/gen_state.py. Проверка: python scripts/gen_state.py --check.

## SPEC
- файл: docs/SPEC.md
- sha256 (8): 0dcef8aa
- строк: 283

## HANDOFF
- main (точка сверки): 4dace32800c54b8a9f461c4800924b96037246cf
- Next:
  - TEST-GUARDS-2 (покрытие с порогом 78 %, pytest-cov в dev, короткий вывод pytest в CI; согласие владельца на pyproject.toml получено 2026-12-22) → CORE-TIMEDELTA-FIX (расчёт срока из import_export/serializers.py в core/, убрать 2 записи allowlist) → TASK 6 (XLSX, без CLI) → TASK 6.1 (export по §9, init --template, правка двух тестов, LibreOffice) → v1.0.0
  - Необязательно: сверка с DeepWiki (индексация подтверждена владельцем 2026-12-22); DOCS-SYNC-AGENT и бейдж DeepWiki в README (с согласия владельца) после v1.0.0

## ADR
| № | Название | Статус | Дата |
| 0001 | Начальная схема БД и политика миграций | Accepted | 2026-12-16 |
| 0002 | Операции, аудит и undo | Accepted | 2026-12-16 |
| 0003 | Date engine and recalculation | Accepted | 2026-12-16 |
| 0004 | Versioned JSON pack import/export | Accepted | 2026-12-17 |
| 0005 | CLI Surface (Typer + Questionary) | Accepted | 2026-12-18 |
| 0006 | Export contract and traffic-light marker | Accepted | 2026-12-18 |
| 0008 | Рабочий процесс | Accepted | 2026-12-21 |
- файлов ADR: 7

## Инструкции (docs/instructions)
- 00-report.md: updated 2026-12-19
- 10-verification.md: updated 2026-12-17
- 11-task-template.md: updated 2026-12-22
- 12-token-economy.md: updated 2026-12-23
- 13-architect.md: updated 2026-12-23
- 14-process.md: updated 2026-12-22
- 15-repo-settings.md: updated 2026-12-22
- 16-rehearsal.md: updated 2026-12-22
- 17-owner-agreement.md: updated 2026-12-23
- 18-architect-facts.md: updated 2026-12-23
- README.md: updated 2026-12-23

## Скиллы (.kilo/skills и .claude/skills)
- docflow-full-report: копии идентичны: да
- docflow-handoff: копии идентичны: да
- docflow-merge: копии идентичны: да
- docflow-start: копии идентичны: да

## Проверки CI
- ruff check
- ruff format --check
- python -m mypy
- python -m pytest -q -p no:cacheprovider

## Защищённые файлы
- AGENTS.md, CLAUDE.md, docs/SPEC.md, README.md, pyproject.toml, .gitignore
