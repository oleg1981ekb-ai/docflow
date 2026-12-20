---
name: docflow-full-report
description: Mandatory for STOP, BLOCKED, FIX or architect request. Produces full structured report of state, mismatch evidence, and required actions for architect review.
---
# docflow-full-report

Вход: статус (STOP / BLOCKED / FIX), ветка feat/<slug>, причина остановки, 증거.

## Полный отчёт
1. git branch --show-current — текущая ветка
2. git status --short — состояние рабочего дерева
3. git log --oneline -5 — последние коммиты
4. git rev-parse HEAD — текущий HEAD sha
5. sha256sum docs/SPEC.md | cut -c1-16 — SHA SPEC
6. Описание остановки: шаг §0, ожидаемое vs полученное значение
7. Кодекс: коммит не делать до разрешения архитектора

## STOP / BLOCKED / FIX
- Сообщить архитектору полным отчётом (этот скилл)
- Не исправлять состояние в рабочем дереве без запроса архитектора
- Оставить рабочее дерево без изменений (half-done changes запрещены)

## Конец задачи
Последнее сообщение — одна строка R-LINE-CI (docs/instructions/00-report.md).
