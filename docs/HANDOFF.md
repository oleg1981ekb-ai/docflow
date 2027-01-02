---
owner: architect
updated: 2026-12-30
---
# HANDOFF — docflow

## State
- Repo: /Users/test/code/docflow
- main: 60ce52272d757b1dcad507f7597fce7c4d61501d последняя точка сверки HANDOFF с реальностью, обновляется только на границе этапа
- Tag: t14-onboarding-pack → 916a7477 (annotated)
- SPEC sha256: 0dcef8aa6c7a9606 (docs/SPEC.md, не менялся)
- worktree: clean

## Done (last)
Ранее выполненное: docs/HANDOFF-ARCHIVE.md.
- TEST-GUARDS-1B MERGE: PR #30 влит (main 0328e33d); тестов 305
- TEST-GUARDS-2: pytest-cov в dev, порог покрытия 78 % и --tb=short в CI (pyproject.toml и ci.yml с согласия владельца, 2026-12-22)
- TEST-GUARDS-2 MERGE: PR #31 влит (main 106e360d); тестов 308; покрытие 79,22 %, порог 78 %
- CORE-TIMEDELTA-FIX: расчёт срока и знаковая разница дней вынесены в core (add_days, days_until); allowlist законов пуст
- ARCHITECT-CHANGE: новый архитектор DeepSeek принял проект после merge CORE-TIMEDELTA-FIX (PR #32, main d14af202); ARCHITECT-ACK, DOCS-SYNC-3
- TASK 6: XLSX-библиотека отчёта (SPEC §7.1–7.2), ADR-0007; CLI не менялся
- TASK 6 MERGE: PR #34 влит (main ccf720b0); тестов 356; покрытие 81,22 %; шесть раундов приёмки, PR на 2223 строки
- ARCHITECT-CHANGE-2: архитектором снова Claude (2026-12-27)
- DOCS-SYNC-4: лёгкий старт (4 файла), шпаргалка архитектора, правило размера NORMAL, архив Done
- DOCS-SYNC-4 MERGE: PR #35 влит (main d344e219); тестов 356; покрытие 81,22 %
- PR-AUDIT: scripts/pr_audit.py (карточка PR по одному Git), строка ALLOWED в описании PR, самопроверка исполнителя перед отчётом
- PR-AUDIT-FIX: исправлены разбор защищённых путей (точка после .gitignore), счёт коммитов, шапка карточки; замечания принял ревьюер Muse Ember (пилот)
- PR-AUDIT-FIX MERGE: PR #37 влит (main 60ce5227); тестов 378; баг защиты .gitignore, найденный ревьюером, закрыт
- REVIEWER-DOC: docs/instructions/19-reviewer.md; ревьюер OpenCode (Muse Ember 1.1 Free) основной и единственный в MVP, запасной вне MVP; пилот A, B, C пройден
- DOCS-LIMITS: лимит вывода 20 строк и правило деления в AGENTS.md; стоп после двух раундов REFINE; ESCALATE у ревьюера
- TASK 6.1a: команда export (XLSX), export-json перенесён на верхний уровень; PR #40 влит (main 69e77587)
- TASK 6.1b: порядок номеров show/find/link list (SPEC §7.2), ядро core/ordering.py; PR #42 открыт (OPEN), merge не выполнен; тестов 400
- DOCS-SPLIT: правила дробления и приёмки текстов в 13-architect.md

## Next
- TASK 6.1b MERGE: PR #42 (feat/t6-1b-node-order) — после APPROVE; ожидаемый head sha фиксирует архитектор в MERGE-задании
- TASK 6.1c: init --template и шаблон в export
- TASK 6.1d: проверка в LibreOffice, тег v1.0.0
- Необязательно: сверка с DeepWiki (индексация подтверждена владельцем 2026-12-22); запасной ревьюер (вне MVP); RTK у Kilo на пробу; DOCS-SYNC-AGENT и бейдж DeepWiki в README (с согласия владельца) после v1.0.0

## Allowed
- Только пути из раздела Allowed текущего TASK; постоянного списка в HANDOFF нет.

## Forbidden
- Без согласия владельца, отдельным PR: docs/SPEC.md, AGENTS.md, CLAUDE.md, README.md, pyproject.toml, .gitignore
- merge и теги только по заданию MERGE с ожидаемым head sha

## Журнал согласий владельца
- 2026-12-21: CLAUDE.md становится указателем на 13-architect.md; правило CI: архитектор верит ci: из R-LINE-CI, gh pr checks перед merge делает исполнитель
- 2026-12-21: DeepWiki как необязательный справочник по коду; ONBOARDING-PACK (scripts/gen_state.py, только стандартная библиотека, STATE.md)
- 2026-12-22: две фразы в AGENTS.md про merge/теги и формат отчёта; удаление смерженных веток feat/3-core-skeleton и feat/4-scheduling-core; индексация docflow на deepwiki.com подтверждена; pytest-cov в dev-зависимости pyproject.toml и порог покрытия 78 % отдельным PR (TEST-GUARDS-2)
- 2026-12-23: CORE-TIMEDELTA-FIX перед TASK 6; обновление 12-token-economy.md и 17-owner-agreement.md; смена чата архитектора после merge DOCS-SYNC-2
- 2026-12-23: блок ARCHITECT-FACTS (ACK без доступа к git) отдельным документным PR перед сменой архитектора
- 2026-12-24: смена архитектора на DeepSeek после merge CORE-TIMEDELTA-FIX, перед TASK 6, с контролем первых приёмок
- 2026-12-27: план снижения расхода токенов (сжатие памяти проекта, лёгкий старт, PR-AUDIT, ветка meta, ревьюер PR, RTK у Kilo на пробу, TASK 6.1 по частям); архитектором снова Claude
- 2026-12-29: ревьюер OpenCode на Muse Ember основной и единственный в MVP, запасной вне MVP; ветка meta со статусом пропущена как избыточная
- 2026-12-30: две строки в AGENTS.md (лимит вывода команд, деление заданий), DOCS-LIMITS

## Open decisions
- D-1: контракт export (XLSX) — разрешено; смотри ADR-0006.
- D-2: маркер светофора — разрешено; смотри ADR-0006.
- Статус: Resolved. ADR-0006 → Accepted.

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
- mypy: 0 ошибок (chore закрыт в PR #16; проверено 2026-12-22 в .venv исполнителя и в CI); прежние «8 ошибок» в окружении исполнителя не воспроизводятся, причина не установлена
- тесты справки CLI: в CI вывод цветной, ANSI убирать через re; click не импортировать (не ставится вместе с typer)
- системный промпт Kilo ограничивает ответ четырьмя строками, поэтому форма отчёта — одна строка
- окружение исполнителя: python вне PATH, использовать .venv/bin/python (3.15.2, mypy 2.4.1, ruff 0.17.4, pytest 9.2.0); версию Python в CI смотреть в .github/workflows/ci.yml
- merge и теги только отдельным заданием MERGE с ожидаемым head sha (ADR-0008 D6); PR #23 влит с аккаунта владельца на зелёном head cb57778, тег поставлен минутой позже вне процесса; проверено задним числом
- отчёт исполнителя: последнее сообщение только одна строка R-LINE-CI, без сводок и блоков кода
- размер NORMAL-задания: более 600 строк делить (TASK 6 дал PR на 2223 строки и шесть раундов приёмки)

## Verify before work
1. git branch --show-current  # main (или feat/* для своей задачи)
2. git status --short         # clean
3. git log --oneline -1       # main или его потомок в feature-ветке
4. pytest -q | tail -3  # все passed, 0 skipped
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
