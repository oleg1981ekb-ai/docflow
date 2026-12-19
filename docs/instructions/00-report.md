---
owner: architect
applies_to: all-tasks
updated: 2026-12-19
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

## R-LINE (по умолчанию, одна строка, пока нет CI)
R: <DONE|PARTIAL|BLOCKED> | <ветка> | <полный sha HEAD> | PR #<N> | pytest: <tail -1> | mypy: <tail -1> | ruff: <check>/<format> | dev: <none или кратко>

## R-LINE-CI (после merge CI-ACTIONS)
R: <DONE|PARTIAL|BLOCKED> | <ветка> | <полный sha HEAD> | PR #<N> | dev: <none или кратко>

## Правила R-LINE
- DONE только после коммита, push и PR (если задача их требует).
- Любая правка вне Allowed, лишний коммит, расхождение с заданием идут в dev.
- «none» только при их отсутствии.
- В последнем сообщении только эта строка, без вступления и заключения.

## Полный отчёт (KEY:value, реальные выводы)
Только в трёх случаях:
1. STOP / BLOCKED
2. FIX-цикл
3. Архитектор явно запросил.

Старый длинный шаблон остаётся для этих случаев; дубли полей между разделами убрать.
Многострочный Verification: блок после ключа, каждая строка с отступом 2 пробела.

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