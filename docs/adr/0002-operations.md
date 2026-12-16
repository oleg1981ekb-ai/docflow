# ADR-0002: Операции, аудит и undo

## Контекст

SPEC §15 ставит операции после ядра и базы; §6 задаёт правила узлов и undo,
§12 требует транзакций и записи изменений в `audit_log`.

## Решения

- D1: публичный API — `docflow.operations`; actor по умолчанию `user`, агент передаёт `agent`.
- D2: каждая мутация и audit-запись атомарны; последовательные вызовы составляют batch.
- D3: операции не пересчитывают сроки; backup выполняется для batch import/recalc, не здесь.
- D4: группа — `stage` с детьми; leaf-stage преобразуется только после preview и подтверждения.
- D5: входящие связи группы переносятся или удаляются; исходящие сохраняются.
- D6: number создаётся автоматически; отдельный `node_renumber` не меняет внутренние ID и связи.
- D7: цикл связей проверяет recursive CTE; группа раскрывается на листовые этапы.
- D8: удаление охватывает поддерево и запрещено при наличии исполненных узлов.
- D9: даты хранятся в ISO; date engine, recalc, CLI, backup и миграции вне TASK 2.
- D10: `audit_log` append-only; схема БД TASK 1 не меняется.

## Undo-модель

Undo выбирает последнюю неотменённую запись по `audit_log.id DESC`; `op.undone` пропускаются.
Каждая отмена добавляет `op.undone`; redo не реализуется.

| Action | Обратное действие |
|---|---|
| `node.create` | Удалить узел, если нет детей/связей |
| `node.update`, `node.baseline_revise` | Восстановить `payload.old` |
| `node.done`, `node.undone` | Восстановить поля исполнения из `payload.old` |
| `node.exclude`, `node.include` | Восстановить старый статус |
| `node.renumber`, `node.group_form` | Восстановить номера / parent, удалить child, вернуть связи |
| `link.create`, `progress.added` | Удалить созданную строку |
| `link.delete` | Восстановить dependency из `payload.old` |
| `node.delete` | Восстановить полный snapshot поддерева |
| `op.undone` | Не отменяется; если кандидатов нет — `NOTHING_TO_UNDO` |

`node.delete` хранит `nodes`, `dependencies`, `progress_log`, `custom_fields` в snapshot;
restore одной транзакцией вставляет nodes от родителей к детям, затем остальные строки.
Рост payload может потребовать сжатия или внешнего файла; это вне TASK 2.

## audit_log shape

`action`: `node.*`, `link.*`, `progress.*`, `op.undone`; `entity_type`: `node`, `link`,
`progress`, `audit`; `payload`: JSON со старыми/новыми значениями, причиной или snapshot.

## Границы

Нет миграций, CLI, импорта/экспорта, backup, batch API, date engine или recalc.

## SPEC coverage

| Операция / правило | SPEC |
|---|---|
| Номер, группа и preview | §4.1 |
| Поля узла, прогресс | §4.2 |
| Baseline только с причиной | §5.1 |
| Связи, лаг, циклы | §5.2 |
| Исполнение, исключение, удаление, undo | §6 |
| Actor агента, машиночитаемые ошибки | §8.2 |
| Транзакции и append-only аудит | §12 |
| Порядок реализации | §15 |
