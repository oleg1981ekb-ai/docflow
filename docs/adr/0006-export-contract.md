---
owner: architect
updated: 2026-12-18
status: Accepted
---
# ADR-0006: Export contract and traffic-light marker

## Context
SPEC §7.2 defines XLSX export, §9 defines CLI surface, §10 defines node numbering.
The export command must support `--object <номер>` or `--all`, with `--out`, `--hide-done`,
`--traffic-light`, and `--title` (for `--all`). JSON package export moves to `export-json <фile>`
at the top level; `--object` accepts a node number (not internal ID except via `--id` advanced).
The old `export export-json` alias is removed. XLSX date values remain date type;
traffic-light uses cell fill + numeric marker; columns A–F only. ADR-0007 (TASK 6) fixes
display verification; unresolved issues become Superseded-by in ADR-0006.

## Decisions

- **D1**: `export` = команда XLSX по §9: `--object <номер>` или `--all` (ровно одно из двух),
  `--out`, `--hide-done`, `--traffic-light`, `--title` (для `--all`).
  Object number is the node number from the chart (e.g., `5`, `5#1`), not the database ID.
  `--id` advanced — прямой ID внутри пакета, внешние ссылки — номера.

- **D2**: JSON-пакет переносится в `export-json <файл>` на верхнем уровне CLI; аргумент
  `--object` принимает номер узла (§10). Внутренний ID передаётся только через
  advanced `--id`. Устаревший вызов `export export-json` удаляется без алиаса.

- **D3**: В XLSX значение «Даты окончания» остаётся датой (TEXT ISO); светофор = заливка
  ячейки + маркер в числовом формате (0=красный, 1=желтый, 2=зелёный). Столбцов
  сверх A–F нет. Легенда и текстовый статус вне A–F — запасной вариант при ошибке
  проверки, фиксируется в ADR-0007.

- **D4**: Набор маркеров и вердикт отображения (LibreOffice, Excel если доступен) фиксируется
  в ADR-0007 (TASK 6). Если проверка не прошла, запасной вариант: легенда и текстовый
  статус вне A–F, ADR-0006 как Superseded-by.

- **D5**: Спецификация §8.2 JSON-формат pack_v1.json не изменена; export-json — новая
  CLI-команда. Реализация в TASK 6.1; библиотека XLSX (TASK 6) от CLI не зависит.

## Consequences
- Ломающее изменение CLI TASK 5 (2 теста test_subcommands.py:105, test_structure.py:42
  правятся в TASK 6.1).
- Экспорт не зависит от библиотеки XLSX; выносится в TASK 6.1.
- Если вердикт проверки не пройден — ADR-0006 заменяется Superseded-by ADR-0007.

## SPEC coverage
| Требование | Реализация |
|---|---|
| §7.2 XLSX export | --object / --all, --out, --hide-done, --traffic-light |
| §9 CLI surface | --object номер, --id advanced |
| §10 Node numbering | Номер узла, а не internal ID |
| §8.2 JSON pack | pack_v1.json без изменений |