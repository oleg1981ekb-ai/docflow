---
owner: architect
updated: 2026-12-17
---
# HANDOFF — docflow

## State
- Repo: /Users/test/code/docflow
- main: 0ac61e1c529c7a41bd35129b2c096075ff76c7bc
- Tag: t9-instructions
- pytest: 225 passed, 0 skipped
- SPEC sha256: 0dcef8aa6c7a9606 (docs/SPEC.md, не менялся)
- worktree: clean

## Done (last)
- TASK 4.5: docs/instructions/ + R-REPORT шаблон + AGENTS.md §Инструкции/§R-REPORT

## Next
- TASK 5 — CLI (Typer + Questionary, SPEC §9)
  Backend готов: operations/, import_export/, core/date_engine.
  Только обёртки в src/docflow/cli/ + tests/cli/ + docs/adr/0005-cli.md.
- After: TASK 6 — XLSX export (SPEC §7.1/§7.2)

## Allowed for TASK 5
- src/docflow/cli/
- tests/cli/
- docs/adr/0005-cli.md

## Forbidden
- src/docflow/core/, src/docflow/db/, src/docflow/operations/,
  src/docflow/import_export/, src/docflow/domain/
- docs/SPEC.md, AGENTS.md, README.md, pyproject.toml, .gitignore
  (правки только через архитектора)
- merge в main без approve (PR → ждём approve)

## Known traps
- длинные выводы команд в чате обрезаются → base64 (fold -w 0) или
  KEY:value чек-лист, без ``` и ===
- «PASS» / «пройдено» запрещены — только реальный вывод команд (tail)
- node адресуется по number (SPEC §9), не по id; --id — advanced
- XLSX export — TASK 6, не TASK 5; export --json (данные) — TASK 5
- read-only верификация = R-REPORT <N>-FIX, без коммитов
- при нехватке контекста/токенов — stop + обновить HANDOFF, не
  оставлять half-done changes в рабочем дереве

## Verify before work
1. git branch --show-current  # main (или feat/* для своей задачи)
2. git status --short         # clean
3. git log --oneline -1       # см. State
4. pytest -q | tail -3        # 225 passed, 0 skipped
5. sha256sum docs/SPEC.md | cut -c1-16  # 0dcef8aa6c7a9606

Если что-то не совпало — STOP, напиши архитектору, не «исправляй».

## Process
- Старт задачи: прочитай AGENTS.md → HANDOFF.md → docs/SPEC.md
  (разделы про next_task) → docs/instructions/00-report.md.
- Конец задачи: R-REPORT per docs/instructions/00-report.md.
- После merge: обнови HANDOFF.md (State + Done + Next).
