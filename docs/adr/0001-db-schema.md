# ADR-0001: Начальная схема БД и политика миграций

## Контекст

SPEC §4.2 задаёт пять таблиц и `PRAGMA user_version`, но не DDL. Схема должна хранить даты, связи, пользовательские поля и аудит; до миграции создаётся проверяемая резервная копия.

## Решения

- D1: идентификаторы и API на английском `snake_case`; docstrings и сообщения на русском.
- D2: только `nodes`, `dependencies`, `progress_log`, `custom_fields`, `audit_log`; без `schema_migrations`.
- D3: даты — ISO `TEXT`; идентификаторы узлов и связей — `TEXT`; типы узлов и полей ограничены `CHECK`. `manual_override`, `executor`, `internal_note` хранят поля SPEC §4.2.
- D4: внешние ключи используют `NO ACTION`; удаление и связанные проверки выполняются операциями TASK 3.
- D5: `NNN_slug.sql`, forward-only; runner применяет каждую миграцию отдельной транзакцией и обновляет `user_version` в той же транзакции. SQL разбирается через `sqlite3.complete_statement`, не `executescript`.
- D6: backup через `Connection.backup()`, проверка `integrity_check`, retention 20.
- D7: путь БД соответствует SPEC §2 на macOS; соединение включает foreign keys и не меняет режим журнала.
- D8: публичные функции подключения, backup и миграционного runner описаны в коде; неизвестная более новая версия вызывает `SchemaVersionTooNew`.
- D9: JSON-схема, CLI-команды, date engine, CI и lock-файл не входят в эту задачу.

## SPEC coverage

| Требование | Реализация |
|---|---|
| §4.2 номер/мероприятие/исполнитель/тип | `nodes.number/name/executor/node_type` |
| §4.2 даты/базовый план | `nodes.start_date/end_date/baseline_start/baseline_end` |
| §4.2 статус/исполнение/фиксация | `nodes.is_excluded/done_date/confirmation/manual_override` |
| §4.2 ход выполнения | `progress_log.*` |
| §4.2 внутренняя заметка | `nodes.internal_note` |
| §4.2 пользовательские поля | `custom_fields.*` |
| §4.2/§6/§12 журнал | `audit_log.*`, append-only triggers |
| §5.1 даты и календарные дни | `nodes.*_date`; расчёт — core/TASK 3 |
| §5.2 связи и лаг | `dependencies.*`; отрицательный лаг разрешён |
| §6 исполнение/исключение/undo | поля `nodes` и `audit_log`; операции — TASK 3 |
| §8.2 JSON-пакет | хранимые сущности предусмотрены; schema/import — TASK 2 |
| §10 backup | D6; до миграций выполняется при наличии pending |
| §12 транзакции и аудит | транзакции миграций, append-only triggers |
| §15 порядок | схема, миграция и backup предшествуют операциям |

## Последствия

- TASK 3 учитывает RESTRICT-поведение внешних ключей при удалении.
- TASK 2 не добавляет таблицу `schema_migrations`.
- Для backup обязателен SQLite backup API; raw file copy не используется.

## Что не входит

JSON-схема относится к TASK 2; date engine — к core. WAL остаётся возможной будущей оптимизацией.
