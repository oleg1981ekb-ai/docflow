---
owner: architect
updated: 2026-12-27
---
# HANDOFF-ARCHIVE: ранее выполненное

Строки перенесены без изменений из раздела Done файла docs/HANDOFF.md. Актуальное состояние: docs/HANDOFF.md и docs/STATE.md.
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
