---
name: docflow-start
description: Mandatory at the start of every docflow TASK. Runs the §0 START block (branch from main, sha check, clean status) and stops on any mismatch. Use when a task gives a branch slug and an expected main sha.
---
# docflow-start

Вход: из задания берутся <slug> (ветка feat/<slug>) и <sha> (начало main HEAD).

## §0 START
1. git fetch origin ; git checkout main && git pull --ff-only
2. git rev-parse HEAD   → начинается с <sha>, иначе STOP
3. git status --short   → пусто, иначе STOP
4. git ls-remote --heads origin feat/<slug>   → пусто, иначе STOP
5. git checkout -b feat/<slug> main ; git branch --show-current

## После START
- Коммит только в эту ветку; по умолчанию один коммит.
- Менять только файлы из раздела Allowed задания; нужен другой путь → STOP.
- Состояние и законы: AGENTS.md → docs/HANDOFF.md → разделы SPEC из задания.

## STOP
Любое несовпадение в шагах 2–4: не исправлять, не продолжать. Сообщить архитектору полным отчётом (скилл docflow-full-report).

## Конец задачи
Последнее сообщение — одна строка R-LINE-CI (docs/instructions/00-report.md).
