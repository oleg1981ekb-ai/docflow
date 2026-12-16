# ADR-0003: Date engine and recalculation

## Context

SPEC §5.1/§5.2 define calendar-day dependencies and duration; §5.3 defines
recalculation and user confirmation for earlier movement. Recalculation is an
operation over a pure date engine and the persisted graph.

## Decisions

- Date parsing accepts ISO and Russian day-first dates; calculations use `datetime.date`.
- A leaf's effective end is its planned end, its done date, or its start date when excluded.
- A group uses the latest active leaf end; when no active leaf exists, it uses excluded leaf starts.
- Recalculation walks `core.graph.topological_order`; equal-priority nodes follow numeric schedule numbers.
- Groups, done nodes, and `manual_override=1` nodes are not changed by
  recalculation; a fixed node whose calculated start is later receives a warning.
- Baselines are not recalculated; revision remains a separate operation with a reason.
- Cycles fail with `CYCLE_DETECTED` before backup or writes.

## Effective_end

| State | Effective end |
|---|---|
| Active leaf | `end_date` |
| Done node | `done_date` |
| Excluded leaf | `start_date` |
| Group with active leaves | Maximum active leaf `effective_end` |
| Group with no active leaves but excluded leaves | Maximum excluded `start_date` (SPEC §5.2 pass-through) |
| Group with no leaf descendants | `None`; warning and successor is skipped |

## Max-rule and recalc semantics

`new_start = max(current_start, computed_start)`; duration is preserved and
recalculation only pushes dates later. Earlier changes require a separate
confirmation workflow; no `confirm_pull_earlier` parameter is added here.
Excluded leaves retain duration but expose `start_date` as their effective end.
Manual fixation is only changed by explicit `node_update(manual_override=...)`;
date edits alone do not set it. A fixed node is skipped entirely, while the
max-rule preserves later dates as reserve by default.

## Backup and undo

`dry_run=True` and a no-op do not create backup or audit records. For an
applicable non-empty diff, `create_backup` runs before updates; this interprets
SPEC §10 as backup before applying recalculation changes (SPEC is silent on
dry-run/no-op). Changes requiring a backup are rejected while an external
transaction is open because its uncommitted state cannot be safely backed up.
Updates and `node.recalc` audit are one transaction. Undo restores each
changed node's prior start/end from `payload.changes`.

## SPEC coverage

| SPEC | Implementation |
|---|---|
| §4.1 groups have no own dates | Recalc skips groups; effective ends aggregate descendants |
| §4.2 date fixation | Explicit `manual_override`; fixed nodes are skipped |
| §5.1 calendar days and duration | Pure date helpers; duration preserved |
| §5.2 dependencies, lags, done and excluded | Graph loader and effective-end rules |
| §5.3 reserve, fixed/done nodes, topological order | Max-rule, conflict warnings and ordered calculation |
| §6 undo | `node.recalc` inverse from audit payload |
| §10 backup | Backup before applying a non-empty diff |
| §11 acceptance | Cycle rejection, duration, exclusion and undo tests |
| §13 calendar exclusion | No workday calendar |

## Out of scope

CLI, JSON pack, XLSX, working-day calendar, database schema/migrations,
core graph/model changes, and earlier-date confirmation UI.
