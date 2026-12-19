---
owner: architect
updated: 2026-12-17
---
# Token economy
## Measured (TASK 1–4.6)
- Rounds per TASK: 8–11
- TASK size: 60–80 lines (~2000 tok)
- R-REPORT: 30–50 lines (~1200 tok)
- FIX loops: 1–2 per TASK (3000–6000 tok each)

## Waste sources
1. SPEC quotes in TASK (200–500 tok each)
2. DDL/API duplicated (in ADR)
3. Boilerplate PRE/VERIFY/DON'T (40% of TASK)
4. FIX rounds (1–2 per TASK, should be 0–1)
5. Full 64-char hashes (8-char enough)
6. pytest tail -3 for LIGHT (use -1)
7. Verify unchanged files
## Rules
1. Reference SPEC §, do not quote
2. Reference ADR path, do not inline
3. TASK per 11-task-template.md (LIGHT/NORMAL)
4. Verification per 10-verification.md tier
5. R-REPORT: KEY:value for LIGHT, full for NORMAL
6. Hashes: cut -c1-8 (LIGHT) / cut -c1-16 (NORMAL)
7. No FIX for LIGHT; 1 max for NORMAL
8. ls-remote: feat + main only
9. LIGHT vs NORMAL = content (docs-only vs code), not file count;
   large LIGHT (>8 files or >400 lines) → `large_light: yes` in R-REPORT.
## Expected savings
- TASK size −40%
- R-REPORT −30%
- Rounds per TASK −40%
- Total: ~50–60% fewer tokens per cycle

## architect data
Архитектор берет данные сам из репозитория (sha256, Untouched, ancestor, HEAD^1/HEAD^2, ls-remote, список файлов, spec sha). Исполнитель не присылает: sha256, Untouched, ancestor, HEAD^1/HEAD^2, ls-remote, список файлов, spec sha.
