---
owner: architect
updated: 2026-12-17
---
owner: architect
updated: 2026-12-18
---
# HANDOFF — docflow

## State
- Repo: /Users/test/code/docflow
- main: d603cf04edb44002f12b3f63fe05c9ffbacfd25b
- Tag: t12-cli → d603cf04 (annotated)
- pytest: 259 passed (2026-12-18)
- SPEC sha256: 0dcef8aa6c7a9606 (docs/SPEC.md, не менялся)
- worktree: clean

## Done (last)
- TASK 5: CLI — Typer + Questionary (SPEC §9)
- TASK 5 MERGE + 5-MERGE-FIX2: tag t12-cli → d603cf04

## Next
- TASK 6 — XLSX (SPEC §7.1, §7.2) → v1.0.0 (после merge)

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
- ruff format вне ревью — требует approve в PR; commit d603cf0 (style) сделан вне
  ревью без merge-gate; не повторять без approve (Known deviation, TASK 6)

## Verify before work
1. git branch --show-current  # main (или feat/* для своей задачи)
2. git status --short         # clean
3. git log --oneline -1       # main или его потомок в feature-ветке
4. pytest -q | tail -3        # 225 passed, 0 skipped
5. sha256sum docs/SPEC.md | cut -c1-16  # 0dcef8aa6c7a9606
6. git merge-base --is-ancestor $(awk '/^- main:/{print $3}' docs/HANDOFF.md) HEAD
   # TRUE = HEAD равен HANDOFF.main или отстаёт на N merge — OK
   # FALSE = HANDOFF разошёлся → STOP
7. Если HEAD != HANDOFF.main (но ancestor TRUE) →
   «HANDOFF stale by N merges — ok, обновится в следующем docs-sync»

Если что-то не совпало — STOP, напиши архитектору, не «исправляй».

## Process
- Старт задачи: прочитай AGENTS.md → HANDOFF.md → docs/SPEC.md
  (разделы про next_task) → docs/instructions/00-report.md.
- Конец задачи: R-REPORT per docs/instructions/00-report.md.
- После merge TASK — обновить State (main=новый merge-sha, tag).
  Проверка состояния — ancestor-check (см. Verify before work).
