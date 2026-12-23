---
owner: architect
updated: 2026-12-23
---
# 18-architect-facts: ACK для архитектора без доступа к git

Когда: у нового архитектора нет командной строки и доступа к репозиторию (обычный чат). Факты для ARCHITECT-ACK тогда собирает исполнитель, а тексты документов архитектор получает отдельно.

## Порядок
1. Архитектор просит владельца запустить блок ARCHITECT-FACTS (ниже) у исполнителя в новом чате.
2. Владелец возвращает архитектору один блок KEY:value и строку R-LINE-CI.
3. Тексты документов архитектор получает одним способом: читает по ссылке raw.githubusercontent.com (если умеет ходить в интернет); владелец прикладывает архив (git archive --format=zip -o docflow.zip HEAD); исполнитель печатает нужный файл в base64.
4. ARCHITECT-ACK заполняется из блока; поля из блока помечаются «получено от исполнителя», остальное «не проверено».
5. До ACK задания не выдаются.

## Блок ARCHITECT-FACTS (для исполнителя)
TASK ARCHITECT-FACTS-FIX: факты для ARCHITECT-ACK (read-only)
Mode: FIX / read-only. Ничего не менять в репозитории: без коммитов, push, merge, тегов, веток. Новый чат. Вместо python использовать .venv/bin/python.
Перед сбором: git fetch origin --prune --tags ; git checkout main && git pull --ff-only
Вывести ОДИН блок KEY:value (одна строка на ключ, без блока кода, без ===, значения до 200 символов), затем последним сообщением строку R-LINE-CI.
repo: git remote get-url origin
branch: git branch --show-current
HEAD: git rev-parse HEAD
HEAD_ORIGIN: git ls-remote origin refs/heads/main
WORKTREE: число строк git status --short
SPEC_sha: первые 8 знаков sha256 файла docs/SPEC.md
HANDOFF_MAIN: первый токен после "- main:" в docs/HANDOFF.md
ancestor_check: TRUE или FALSE (git merge-base --is-ancestor <HANDOFF_MAIN> HEAD)
MERGES_BEHIND: git rev-list --merges --count <HANDOFF_MAIN>..HEAD (если ancestor TRUE)
pytest_tail: python -m pytest -q -p no:cacheprovider | tail -1
RUFF: ruff check | tail -1 ; ruff format --check | tail -1
MYPY: python -m mypy | tail -1
STATE_CHECK: python scripts/gen_state.py --check, код возврата
NEXT_TASK: первый пункт раздела Next в docs/HANDOFF.md (до 200 символов)
PRS_OPEN: gh pr list --state open --json number,headRefName, либо none
CI_MAIN_LAST: gh run list --branch main --limit 1 --json status,conclusion,headSha
REMOTE_BRANCHES: git ls-remote --heads origin, имена через запятую
TAGS_LAST3: git for-each-ref --sort=-creatordate --format='%(refname:short)=%(objecttype)' refs/tags | head -3
PROTECTION: gh api repos/oleg1981ekb-ai/docflow/branches/main/protection --jq '{contexts:.required_status_checks.contexts,strict:.required_status_checks.strict,admins:.enforce_admins.enabled}' ; при ошибке первая строка ошибки
Последнее сообщение, ТОЛЬКО строка: R: <DONE|PARTIAL|BLOCKED> | main | <HEAD полностью> | PR #none | ci: <success|failure|pending по CI_MAIN_LAST> | dev: <расхождения или none>