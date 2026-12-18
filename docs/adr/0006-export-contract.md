---
owner: architect
updated: 2026-12-18
status: Accepted
---
# ADR-0006: Export contract and traffic-light marker

## Context
SPEC §7.2 defines XLSX export, §9 defines CLI surface, §10 defines node numbering.
The export command supports `--object <номер>` or `--all`, with `--out`, `--hide-done`,
`--traffic-light`, and `--title` (для `--all`). Object number is the node number from
the chart per §10, not the database ID. JSON package export moves
to `export-json <файл>` на верхнем уровне; `--object` accepts a node number.
Устаревший вызов `export export-json` удаляется без алиаса.

## Decisions

- **D1**: `export` = команда XLSX по §9: ровно одно из `--object <номер>` / `--all`;
  опции `--out`, `--hide-done`, `--traffic-light`, `--title` (только с `--all`).
- **D2**: JSON-пакет переносится в `export-json <файл>` на верхнем уровне; аргумент
  `--object` принимает номер узла. Внутренний ID передаётся только через advanced
  `--id`.
- **D3**: прежний вызов `export export-json` удаляется без алиаса (до v1.0.0).
- **D4**: в XLSX «Дата окончания» остаётся значением типа дата (не текст); светофор =
  заливка + маркер в числовом формате ячейки; столбцов сверх A–F нет.
- **D5**: набор маркеров и вердикт отображения (LibreOffice, Excel если доступен)
  фиксируются в ADR-0007 (TASK 6); если проверка не пройдена, запасной вариант:
  легенда и текстовый статус вне A–F, а ADR-0006 получает Superseded-by.

## Consequences
- Ломающее изменение CLI TASK 5 (2 теста: test_subcommands.py:105,
  test_structure.py:42 правятся в TASK 6.1).
- Реализация в TASK 6.1; библиотека XLSX (TASK 6) от CLI не зависит.

## Refs
SPEC §7.2, §9, §10; ADR-0004, ADR-0005 (ссылки без цитат).