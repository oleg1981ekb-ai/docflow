# docflow: закон проекта для агентов

CLI-утилита учёта сроков и документов по объектам капстроительства (Python 3.11+, Typer, SQLite, openpyxl).
Единственный источник требований: docs/SPEC.md. Роли и процедуры: docs/instructions/.

## Старт работы
1. Прочитай docs/HANDOFF.md и разделы docs/SPEC.md, указанные в задании.
2. Выполни §0 START из задания (ветка от main, проверка sha, чистый status).
3. Не совпало с заданием или HANDOFF → STOP и сообщи архитектору. До подтверждения код не писать.

## Команды
ruff check · ruff format --check · python -m mypy · python -m pytest -q -p no:cacheprovider
Уровни LIGHT/NORMAL/HEAVY: docs/instructions/10-verification.md. Те же проверки выполняет CI (job `ci`).

## Границы
- Без согласия владельца не менять: AGENTS.md, CLAUDE.md, docs/SPEC.md, README.md, pyproject.toml, .gitignore.
- Менять только файлы из раздела Allowed задания; нужен другой путь → STOP.
- Секреты не хранить. `# type: ignore` только с письменной причиной.
- docs/provenance/ — архив, не источник требований, открывать только по прямому запросу.
- Копии SPEC под другими именами запрещены.

## Git
- Ветка от актуального main; по умолчанию один коммит на задачу (больше — объяснить в dev).
- Прямые коммиты в main и --force запрещены. Merge и теги только по заданию MERGE с ожидаемым head sha (скилл docflow-merge).

## Законы проекта
- Изменения кода и базы покрываются тестами.
- Расчёт сроков только в src/docflow/core/ (date_engine.py и соседние); правила сроков из SPEC сохраняются.
- Миграции только в src/docflow/db/migrations/; резервная копия до миграции.
- Журнал аудита: код не удаляет записи.
- Команды чтения поддерживают флаг --json.

## Отчёт
Последнее сообщение задачи — только одна строка R-LINE-CI по docs/instructions/00-report.md, без блока кода, сводков и пояснений. DONE только после коммита, push и PR; sha в строке — нового коммита, не main. Полный отчёт только при STOP, BLOCKED, FIX или по запросу архитектора. «PASS» и «пройдено» без реального вывода запрещены. BLOCKED — со ссылкой на раздел SPEC.

## Инструкции
Отчёт 00-report.md · верификация 10-verification.md · шаблон TASK 11-task-template.md · экономия токенов 12-token-economy.md · архитектор 13-architect.md · процесс 14-process.md · настройки репозитория 15-repo-settings.md · индекс README.md · скилл handoff .kilo/skills/docflow-handoff/SKILL.md · скиллы docflow-start · docflow-merge · docflow-full-report .kilo/skills/

Изменения этого файла только с согласия владельца, отдельным PR.
