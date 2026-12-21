---
name: docflow-full-report
description: Use when a docflow task ends in STOP, BLOCKED or FIX, or when the architect asks for a full report. Builds the full KEY:value report, posts it as a PR comment and returns one R-LINE-CI line in chat.
---
# docflow-full-report

Формат полного отчёта — раздел «Полный отчёт» и «Базовая форма» в
docs/instructions/00-report.md. Здесь только правила доставки.

## Когда
1. STOP или BLOCKED.
2. FIX-цикл (read-only верификация, без коммитов).
3. Архитектор явно запросил.
В остальных случаях полный отчёт не писать, только R-LINE-CI.

## Содержание
- KEY:value по 00-report.md; в Verification только реальный вывод команд.
- «PASS», «пройдено», «успешно» запрещены.
- BLOCKED: цитата из docs/SPEC.md с номером раздела.
- STOP: какое условие сработало, фактические значения и ожидаемые.
- Многострочные значения — с отступом 2 пробела; без блоков кода и без ===.

## Доставка
1. Сохранить отчёт во временный файл вне репозитория (например /tmp/report.md).
2. gh pr comment <N> --body-file /tmp/report.md
3. В чат — одна строка R-LINE-CI, в поле dev: "full report in PR #<N> comment" и причина (STOP / BLOCKED / FIX).
4. Если PR ещё нет (STOP на старте): полный отчёт в чат одним KEY:value блоком, затем строка R-LINE-CI с dev: "no PR, report in chat".

## Запрещено
- Менять файлы репозитория ради отчёта; коммитить отчёт.
