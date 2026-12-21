---
owner: architect
updated: 2026-12-17
---
# Инструкции проекта

Библиотека правил для агента. Каталог — в AGENTS.md (корень).
Один файл = одна тема. Читать по ссылке, когда релевантно.

| Файл | Когда читать | Владелец |
|---|---|---|
| 00-report.md | в конце каждой задачи | архитектор |
| 10-verification.md | перед verify | архитектор |
| 11-task-template.md | при выдаче TASK | архитектор |
| 12-token-economy.md | при экономии контекста | архитектор |
| .kilo/skills/docflow-handoff/ | при старте/resume | архитектор |
| .kilo/skills/docflow-start/ | при старте любого TASK (§0 START) | архитектор |
| .kilo/skills/docflow-merge/ | в задании MERGE, только с ожидаемым head sha | архитектор |
| .kilo/skills/docflow-full-report/ | при STOP, BLOCKED, FIX или запросе архитектора | архитектор |
| 13-architect.md | для архитектора (стартовый промпт) | архитектор |
| 14-process.md | глоссарий и цикл задачи | архитектор |
| 15-repo-settings.md | настройки GitHub (защита main, проверка ci) | архитектор |

Добавление новой инструкции:
1. Файл `NN-topic.md` в этой папке, с frontmatter (owner, updated).
2. Строка в таблице выше.
3. Ссылка в AGENTS.md §Инструкции (одной строкой).
4. PR — ревью архитектора.
