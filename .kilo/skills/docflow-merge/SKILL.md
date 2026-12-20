---
name: docflow-merge
description: Mandatory before merge operations. Verifies expected head sha and merge conditions, stops on mismatch to prevent integration errors.
---
# docflow-merge

Вход: из задания берутся <slug> (ветка feat/<slug>) и <sha> (ожидаемый HEAD sha main до merge).

## §0 MERGE
1. git fetch origin ; git checkout main && git pull --ff-only
2. git rev-parse HEAD   → начинается с <sha>, иначе STOP
3. git status --short   → наличие незакоммиченных изменений → STOP
4. git ls-remote --heads origin feat/<slug>   → 존재 안 함, иначе STOP
5. git merge-base --is-ancestor feat/<slug> main && echo "merge OK"

## После MERGE
- Коммит только в эту ветку; по умолчанию один коммит.
- Менять только файлы из раздела Allowed задания; нужный путь → STOP.
- Состояние и законы: AGENTS.md → docs/HANDOFF.md → разделы SPEC из задания.

## STOP
Любое несовпадение в шагах 2–4: не исправлять, не продолжать. Сообщить архитектору полным отчётом (скилл docflow-full-report).

## Конец задачи
Последнее сообщение — одна строка R-LINE-CI (docs/instructions/00-report.md).
