# ADR Registry

| № | Title | Status | Date |
|---|---|---|---|
| 0001 | Начальная схема БД и политика миграций | Accepted | 2026-12-16 |
| 0002 | Операции, аудит и undo | Accepted | 2026-12-16 |
| 0003 | Date engine and recalculation | Accepted | 2026-12-16 |
| 0004 | Versioned JSON pack import/export | Accepted | 2026-12-17 |
| 0005 | CLI Surface (Typer + Questionary) | Accepted | 2026-12-18 |
| 0006 | Export contract and traffic-light marker | Accepted | 2026-12-18 |
| 0007 | Traffic-light marker in XLSX number format | Accepted | 2026-12-24 |
| 0008 | Рабочий процесс | Accepted | 2026-12-21 |

## Правила реестра

- Не удалять ADR. Замена = новый ADR со статусом **Superseded** и ссылкой на заменяемый.
- Статусы: `Proposed` → `Accepted` / `Rejected` / `Superseded`.
- Новый ADR: создайте файл `NNNN-slug.md` с frontmatter (`owner: architect`, `updated: YYYY-MM-DD`, `status: Proposed`).
- После согласования обновите `status: Accepted` и добавьте строку в таблицу выше.
- Номер 0007 зарезервирован за TASK 6 (маркер светофора); ADR-0008 принят раньше.
