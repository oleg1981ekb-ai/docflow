---
owner: architect
updated: 2026-12-27
---
# TASK template
CHAT: новый чат для каждого задания (ADR-0008 D13).

§0 START:
 1. git fetch origin ; git checkout main && git pull --ff-only
 2. git rev-parse HEAD   → начинается с <sha>, иначе STOP
 3. git status --short   → пусто, иначе STOP
 4. git ls-remote --heads origin feat/<slug>   → пусто, иначе STOP
 5. git checkout -b feat/<slug> main ; git branch --show-current
Коммитить только в эту ветку; один коммит.

## LIGHT (docs-only) — ≤25 lines
TASK <id>: <short>
Ветка: feat/<slug>; main HEAD: <sha>; Mode: docs-only (LIGHT).
FILES: <list>
CHANGES: <1 line per file>
STOP: <preconditions, 1 line>
VERIFY: LIGHT tier (10-verification.md)
COMMIT: <message>
REPORT: R-LINE-CI per docs/instructions/00-report.md
# >8 files or >400 lines → large_light: yes in R-REPORT
## DoD: если задача приняла архитектурное решение, ADR и HANDOFF обновлены.

## NORMAL — ≤50 lines (указывать ожидаемый размер; более 600 строк кода и тестов делить на части)
TASK <id>: <short>
Ветка: feat/<slug>; main HEAD: <sha>; Mode: normal.

CONTEXT (refs only, no quotes):
- SPEC: docs/SPEC.md §<N>.<M> / §<N>.<M> (read them)
- ADR: docs/adr/<NNN>-<topic>.md
- Prior: TASK <id> (docs/HANDOFF.md)
§1 PRE-FLIGHT: read SPEC §; DEVIATION → STOP + citation.
§2 DESIGN: D1–D5 short, refs to existing code.
§3 FILES
§4 TESTS: ≥N new, ≥<total> passed / 0 skipped
§5 VERIFY: NORMAL tier
§6 COMMIT+PUSH+PR (no merge)
DON'T: <5 bullets max>
§0 START (см. выше)

REPORT: R-LINE-CI per docs/instructions/00-report.md

## HEAVY
TASK <id>: <short> — HEAVY. §0 START (см. выше) Pre-discovery first (10-verification.md),
then NORMAL TASK.
PR и отчёт: в описании PR две строки (R-LINE-CI и «ALLOWED: <пути из FILES>»); перед отчётом выполнить python scripts/pr_audit.py --base origin/main --head HEAD --allowed "<FILES через запятую>": нарушений должно быть 0, итоговую строку «ИТОГ: …» привести в поле dev.
