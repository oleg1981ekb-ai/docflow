---
owner: architect
updated: 2026-12-21
---
# 14-process: глоссарий и цикл

Причины правил: docs/adr/0008-process.md. Здесь: что значат слова и как идёт задача.

## Роли
| Роль | Кто | Делает | Не делает |
|---|---|---|---|
| Владелец | человек | решает, согласует защищённые файлы, передаёт сообщения | |
| Архитектор | любая система с доступом к репозиторию | читает, выдаёт TASK, принимает работу, даёт команду merge, ведёт HANDOFF и ADR | не пишет код |
| Исполнитель | Kilo | ветка, правки, проверки, коммит, push, PR, строка отчёта | не мерджит без команды, не правит вне Allowed |

## Глоссарий
- **TASK**: задание исполнителю одним блоком. Уровни: LIGHT (только документы), NORMAL (код), HEAVY (сначала pre-discovery). Шаблон: 11-task-template.md.
- **§0 START**: стартовый блок TASK (ветка от main, проверка sha, чистый status). Скилл docflow-start.
- **Allowed / Forbidden**: пути, которые можно и нельзя менять в задаче. Нужен другой путь → STOP.
- **STOP**: остановка при любом несовпадении. Ничего не «чинить» молча, отправить полный отчёт.
- **HANDOFF**: docs/HANDOFF.md, состояние проекта и очередь работ.
- **ARCHITECT-ACK**: первый ответ архитектора до любых действий: repo, branch, HEAD, pytest_tail, SPEC_sha, next_task, stop_conditions, ancestor_check. У исполнителя аналог HANDOFF-ACK (скилл docflow-handoff).
- **ancestor-check**: git merge-base --is-ancestor <HANDOFF.main> HEAD. TRUE: HANDOFF отстаёт на N merge, это нормально. FALSE: STOP.
- **R-LINE-CI**: одна строка отчёта: R: <DONE|PARTIAL|BLOCKED> | ветка | полный sha | PR #N | ci: <success|failure|pending> | dev: <none или кратко>. В dev идёт любое расхождение с заданием; none только если расхождений нет.
- **Полный отчёт**: KEY:value при STOP, BLOCKED, FIX или по запросу. Доставка: комментарий к PR и строка R-LINE-CI в чат (скилл docflow-full-report).
- **APPROVE / REFINE / BLOCKED**: решение архитектора. REFINE: правки тем же PR одним дополнительным коммитом; повторное ревью по git diff <последний проверенный sha>..HEAD.
- **FIX**: read-only верификация без коммитов либо цикл исправления после REFINE.
- **MERGE-задание**: отдельное задание на merge с номером PR и ожидаемым head sha. Скилл docflow-merge.
- **Защищённые файлы**: AGENTS.md, CLAUDE.md, docs/SPEC.md, README.md, pyproject.toml, .gitignore. Только с согласия владельца, отдельным PR.
- **docs-sync**: короткая задача на границе этапа, обновляет State, Done и Next в HANDOFF.
- **ci**: проверка GitHub Actions: ruff check, ruff format --check, mypy, pytest.

## Цикл задачи
  архитектор → владелец → исполнитель:  TASK (один блок)
  исполнитель:  §0 START → правки → проверки → коммит → push → PR → ждёт ci → строка R-LINE-CI
  владелец → архитектор:  строка R-LINE-CI
  архитектор:  git fetch, diff --stat, diff от последнего проверенного sha → APPROVE | REFINE | BLOCKED
  REFINE:  новое задание на правки, цикл повторяется
  APPROVE:  MERGE-задание (PR, ожидаемый head sha) → исполнитель проверяет sha и ci, мерджит, проверяет main → строка R-LINE-CI
  архитектор:  сверка main; на границе этапа docs-sync

## Что проверяет архитектор после R-LINE-CI
1. Head ветки на origin совпадает с sha из строки.
2. git diff --name-only: только файлы из Allowed; защищённые пути без изменений.
3. Содержимое по diff; новый файл при первом ревью читается целиком.
4. ci берётся из строки; перед merge gh pr checks проверяет исполнитель.
5. Каждая запись в dev разобрана.

## Новый архитектор
Стартовый промпт: начало 13-architect.md.
## STATE.md
docs/STATE.md показывает проверяемые факты о проекте. Читай его сразу после HANDOFF. Файл генерируется, руками не правится.
Обновлять командой python scripts/gen_state.py, когда меняется любой из входов: docs/SPEC.md, раздел State или Next в HANDOFF, реестр ADR или файлы ADR, docs/instructions/*, скиллы в .kilo/.claude, .github/workflows/ci.yml, строка защищённых файлов в AGENTS.md. Генерация всегда последний шаг перед коммитом. Устаревший файл ломает тест свежести в CI.
Решения, причины и правила в STATE.md не попадают: их источник ADR-0008 и инструкции.
