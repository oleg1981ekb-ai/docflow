---
owner: architect
updated: 2026-12-30
---
# Verification tiers
## Tier LIGHT — docs-only, без кода/DDL
Applies when: only .md/.txt/.yml/.rst; no src/**, tests/**, DDL, migrations, API changes. At most 8 files, otherwise split the task (AGENTS.md).
Soft signal: >400 lines → add `large_light: yes` to R-REPORT for reviewer attention.

Verify:
  PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest -q -p no:cacheprovider | tail -1
  git diff --stat main
  sha256sum docs/SPEC.md | cut -c1-8
  git diff main -- AGENTS.md | head -20  # if AGENTS.md changed

R-REPORT: KEY:value, ≤12 строк (+ `large_light: yes` if applicable), без FIX-цикла.
## Tier NORMAL — code + tests
Verify:
  pytest -q | tail -3
  .venv/bin/ruff check . | tail -1
  .venv/bin/ruff format --check . | tail -1
  .venv/bin/mypy | tail -1
  sha256sum docs/SPEC.md | cut -c1-16
  git diff --stat main -- <protected paths>   # empty
  git ls-remote origin main                   # not touched
  CI выполняет те же проверки NORMAL tier (см. .github/workflows/ci.yml).

R-REPORT: R-LINE-CI per docs/instructions/00-report.md.

## Tier HEAVY — SPEC conflict possible
Process:
  1. Pre-discovery round (read-only, cite SPEC §, identify conflicts)
  2. Then NORMAL TASK with resolved decisions

## Rules (all tiers)
- "PASS"/"пройдено" forbidden — real tail only
- Truncation → base64 (fold -w 0) or KEY:value
- Hashes: cut -c1-8 (LIGHT) / cut -c1-16 (NORMAL)
- pytest tail: -1 LIGHT, -3 NORMAL
- Do not verify unchanged files
- ls-remote: feat + main only
