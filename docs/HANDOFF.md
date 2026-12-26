---
owner: architect
updated: 2026-12-24
---
# HANDOFF — docflow

## State
- Repo: /Users/test/code/docflow
- main: 276fef3b548d13a6defbd0049b81fad99abf2b91 последняя точка сверки HANDOFF с реальностью, обновляется только на границе этапа
- Tag: t14-onboarding-pack → 916a7477 (annotated)
- SPEC sha256: 0dcef8aa6c7a9606 (docs/SPEC.md, не менялся)
- worktree: clean

## Done (last)
- TASK 5: CLI — Typer + Questionary (SPEC §9)
- TASK 5 MERGE + 5-MERGE-FIX2: tag t12-cli → d603cf04
- TASK 6.5: подготовка передачи архитектору Claude (PR #12, feat/claude-architect)
- PR #12 (feat/claude-architect): документы для архитектора Claude
- REPORT-LEAN: R-LINE, diff-only review, standard task start (docs/instructions/00-report.md, 11-task-template.md, 12-token-economy.md, 13-architect.md)
- CI-ACTIONS: GitHub Actions workflow + R-LINE-CI default, docs updated (00-report, 10-verification, 11-task-template, 12-token-economy, 13-architect, HANDOFF)
- DOCS-PROCESS: approved AGENTS.md, document process, PR template
- SKILLS-PACK: скиллы docflow-start, docflow-merge, docflow-full-report (.kilo и .claude), фикс «R» в PR-шаблоне
- AGENTS-SKILLS-LINE: ссылка на скиллы docflow-start, docflow-merge, docflow-full-report в AGENTS.md (§Инструкции)
- ARCHITECT-ONBOARDING: ADR-0008, 14-process.md, 15-repo-settings.md, стартовый промпт в 13-architect.md, очередь и frontmatter HANDOFF
- CLAUDE-AGENTS-POINTERS: CLAUDE.md стал указателем на 13-architect.md; ссылки на 14-process.md и 15-repo-settings.md в AGENTS.md; порядок чтения в 13-architect.md
- ONBOARDING-PACK: scripts/gen_state.py, docs/STATE.md (генерируется), тест свежести, раздел про STATE в 14-process.md
- AGENTS-PROCESS-LINE: в AGENTS.md усилены правила merge/тегов (только по заданию MERGE с head sha) и формата отчёта (только строка R-LINE-CI)
- ONBOARDING-PACK MERGE: PR #23 влит (head cb57778, ci success), tag t14-onboarding-pack → main (916a7477); тестов 283
- STATUS-SYNC: фактические настройки main получены через gh api, внесены в 15-repo-settings.md
- DOCS-SYNC-1: HANDOFF State, правило смены чата (ADR-0008 D13, 14-process.md, 11-task-template.md), 15-repo-settings.md
- ONBOARDING-REHEARSAL: пройдена 2026-12-22 (Claude Code в чистом клоне и новый чат Kilo); 5 пробелов исправлены в REHEARSAL-FIXES (16-rehearsal.md); сверка DeepWiki отложена
- TEST-GUARDS-1: тесты законов AGENTS.md, проверка документов, запрет skipped (tests/conftest.py), .pre-commit-config.yaml
- TEST-GUARDS-1 MERGE: PR #27 влит (main 81439d39); тестов 294; два исключения timedelta в allowlist (serializers.py:5 и :215), исправляет CORE-TIMEDELTA-FIX
- DOCS-SYNC-2: 12-token-economy.md обновлён, 17-owner-agreement.md, чек-лист отклонений исполнителя в 13-architect.md, журнал согласий владельца
- DOCS-SYNC-2 MERGE: PR #28 влит (main 4dace328); тестов 294
- ARCHITECT-FACTS: docs/instructions/18-architect-facts.md (ACK для архитектора без доступа к git), раздел в 13-architect.md
- TEST-GUARDS-1B: починены вакуумные проверки законов (ROOT, цикл *.sql, тесты на подставленном нарушении), убрана лазейка DOCFLOW_ALLOW_SKIP
- TEST-GUARDS-1B MERGE: PR #30 влит (main 0328e33d); тестов 305
- TEST-GUARDS-2: pytest-cov в dev, порог покрытия 78 % и --tb=short в CI (pyproject.toml и ci.yml с согласия владельца, 2026-12-22)
- TEST-GUARDS-2 MERGE: PR #31 влит (main 106e360d); тестов 308; покрытие 79,22 %, порог 78 %
- CORE-TIMEDELTA-FIX: расчёт срока и знаковая разница дней вынесены в core (add_days, days_until); allowlist законов пуст
- ARCHITECT-CHANGE: новый архитектор DeepSeek принял проект после merge CORE-TIMEDELTA-FIX (PR #32, main d14af202); ARCHITECT-ACK, DOCS-SYNC-3
- TASK 6: XLSX-библиотека отчёта (SPEC §7.1–7.2), ADR-0007; CLI не менялся

## Next
- TASK 6.1 (export по §9, init --template, правка двух тестов, LibreOffice) → v1.0.0
- Необязательно: сверка с DeepWiki (индексация подтверждена владельцем 2026-12-22); DOCS-SYNC-AGENT и бейдж DeepWiki в README (с согласия владельца) после v1.0.0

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
- export сейчас = группа с export-json, ID вместо номера
- системный промпт Kilo ограничивает ответ четырьмя строками, поэтому форма отчёта — одна строка
- окружение исполнителя: python вне PATH, использовать .venv/bin/python (3.15.2, mypy 2.4.1, ruff 0.17.4, pytest 9.2.0); версию Python в CI смотреть в .github/workflows/ci.yml
- merge и теги только отдельным заданием MERGE с ожидаемым head sha (ADR-0008 D6); PR #23 влит с аккаунта владельца на зелёном head cb57778, тег поставлен минутой позже вне процесса; проверено задним числом
- отчёт исполнителя: последнее сообщение только одна строка R-LINE-CI, без сводок и блоков кода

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
