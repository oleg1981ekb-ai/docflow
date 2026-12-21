---
name: docflow-merge
description: Use only in a MERGE task that states the PR number and the expected head sha. Verifies head sha and CI, merges the PR, checks main afterwards. Without an expected head sha the task is invalid.
---
# docflow-merge

Вход: из задания берутся <N> (номер PR) и <head> (ожидаемый полный head sha PR).
Нет <head> в задании → STOP, merge не выполнять.

## Шаги
1. gh pr view <N> --json state,headRefOid,mergeable,baseRefName
   - state = OPEN, baseRefName = main, mergeable = MERGEABLE, иначе STOP
   - headRefOid равен <head> полностью, иначе STOP (в PR пришёл другой коммит)
2. gh pr checks <N>   → проверка ci = pass, иначе STOP (pending — ждать, fail — STOP)
3. gh pr merge <N> --merge --delete-branch --match-head-commit <head>
4. git fetch origin ; git checkout main && git pull --ff-only
5. git rev-parse HEAD   → sha merge-коммита; git status --short → пусто
6. python -m pytest -q -p no:cacheprovider | tail -1 ; ruff check | tail -1 ;
   ruff format --check | tail -1 ; python -m mypy | tail -1
7. Тег, только если задание его требует: git tag -a <tag> -m "<tag>" ;
   git push origin <tag> ; тег должен указывать на main (deref = main).

## Запрещено
- Файлы не править, коммитов не делать, --force не использовать.
- Merge без <head> или при расхождении sha.

## Отчёт
Одна строка R-LINE-CI: ветка = main, sha = merge-коммит, PR #<N>, ci = итог
проверки на main после merge. Полный отчёт — только по docflow-full-report.
