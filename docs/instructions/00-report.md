---
owner: architect
applies_to: all-tasks
updated: 2026-12-17
---
# R-REPORT — обязательный формат отчёта

## Правила
- Каждая задача заканчивается отчётом R-REPORT.
- Запрещено: «PASS», «пройдено», «успешно», «все проверки прошли».
  Только реальный вывод команд (tail'ы).
- Пропуск обязательного поля = Status: PARTIAL (задача не выполнена).
- Read-only верификация — R-REPORT <N>-FIX, без коммитов.
- BLOCKED — обязательна цитата из docs/SPEC.md.
- Если транспорт обрезает длинные блоки — используй base64 (одной
  строкой) и/или KEY:value чек-лист (см. R-REPORT 4-FIX2).
- Формат-поля: Status / Spec Match / Summary / TIME_MIN / Branch /
  HEAD / Changes (sha256) / Verification (tail'ы) / Git (commit,
  ls-remote feat, ls-remote main, PR url) / Deviations / Next Step.

## Базовая форма (main TASK)

R-REPORT: [TASK <id>] <branch> — <1-line summary>
Status: DONE | PARTIAL | BLOCKED
Spec Match: MATCH | DEVIATION
Summary: <1–2 строки>
TIME_MIN: <число>
Branch: pre=<branch>, post=<branch>
HEAD: <sha pre> → <sha post>

Changes
  <sha256 новых/изменённых файлов>
  Untouched: <список, подтверждённый diff'ом>

Verification
  PRE: <реальные выводы>
  pytest: <tail 3 строки>
  ruff: <tail 1>
  ruff format --check: <tail 1>
  mypy: <tail 1>
  SPEC sha256: 0dcef8aa… (не менялся)
  git diff --stat main -- <protected paths>: пусто / <реальное>

Git
  commit: <sha>
  ls-remote feat/<branch>: <sha>
  ls-remote origin main: <sha> (не тронут)
  PR: <url> (OPEN, не мерджен, mergeable)

Deviations: None | <...>
Next Step: <рекомендация>
Architect Input: <1–3 пункта, если нужно>

## Read-only верификация (без коммитов)

R-REPORT <N>-FIX: <purpose> (READ-ONLY, 0 коммитов)
Status / Section / HEAD
=== PRE === / === HASHES === / === PYTEST/LINT === / === UNTOUCHED ===
=== <domain-specific run> ===
Deviations: None
Ready for merge: YES | NO — <1 строка>

## Merge TASK

R-REPORT: [TASK <id> MERGE] <branch> → main + tag <tag>
Status / Spec Match / Summary / TIME_MIN / Merge method
Changes: main merge-commit <sha>, tag <tag> → <sha> (annotated, deref),
         branch pre→post, PR state=MERGED
Verification: PRE/POST/pytest/ruff/mypy/push
Deviations: None
