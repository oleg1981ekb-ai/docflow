---
name: docflow-handoff
description: Mandatory at start/resume of any docflow task. Reads HANDOFF,
  verifies state, cites SPEC before code, stops on conflict. Use when
  entering the repo, resuming after a break, or unclear next step.
---
# docflow-handoff

## Steps
1. Return HANDOFF-ACK first (no code):
   repo, branch, HEAD, pytest_tail, SPEC_sha, next_task, stop_conditions.
2. Read: AGENTS.md → docs/HANDOFF.md → docs/SPEC.md (только §next_task)
   → docs/instructions/00-report.md → docs/instructions/10-verification.md.
3. Verify state:
   git branch --show-current; git status --short; git log --oneline -1;
   pytest -q -p no:cacheprovider | tail -1;
   sha256sum docs/SPEC.md | cut -c1-8;
   git merge-base --is-ancestor <HANDOFF.main> HEAD
4. Compare with HANDOFF:
   - ancestor FALSE → STOP, not fix.
   - ancestor TRUE, HEAD != HANDOFF.main → «HANDOFF stale by N merges»,
     ок, продолжаем.
5. Take next_task from HANDOFF. Do not invent tasks.
6. Pre-flight: read relevant SPEC §. DEVIATION → STOP + citation.
   SPEC silent → proceed per TASK, note "SPEC silent".
7. Code only in Allowed paths (HANDOFF).
8. Verify per tier (docs/instructions/10-verification.md).
9. Report per docs/instructions/00-report.md.

## Stop conditions
- branch/HEAD/SPEC_sha mismatch HANDOFF (ancestor FALSE)
- pytest fails
- SPEC contradicts TASK
- need path outside Allowed
- context low → stop after atomic commit, update HANDOFF

## Low-context rule
Остановись после атомарного коммита, обнови docs/HANDOFF.md
(State/Done/Next/known traps), не оставляй half-done в worktree.
