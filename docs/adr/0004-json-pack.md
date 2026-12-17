# ADR-0004: Versioned JSON pack import/export

## Context

SPEC §§4.1, 4.2, 5.1, 5.2 and 8.2 define the hierarchy, dates, dependencies,
and agent-facing package format. The initial SQLite schema remains unchanged.

## Decisions

- D1: The v1 wire format is described by `docs/schemas/pack_v1.json`. It has a
  `version` and `nodes`; `links`, `progress_log`, and `custom_fields` default to
  empty arrays. `start` and `end` map to the database's `start_date` and
  `end_date`. `node_type` defaults to `stage` to accept the SPEC §8.2 example.
- D2: A package key is a unique temporary reference for a node in that package.
  `parent` can be a package key, an existing node number, or `null`. Link
  `from`/`to`, progress `node`, and custom-field `node` references resolve to
  package keys or existing numbers as applicable. They are never database IDs.
- D3: Import validates the complete package before writes, including duplicate
  keys, parent references, node and field types, dates, completion state,
  references, self-links, and graph cycles. The validation precedence is
  structure/version, key uniqueness, parent references, node types, required
  fields, stage date rules, date format/range, completion, custom-field type,
  references, self-links, then cycles.
- D4: A leaf stage requires `start` and `end`. Its baseline uses explicit
  `baseline_start`/`baseline_end` when present and otherwise copies `start` and
  `end`, as required by SPEC §5.1. A group stage has no own planned or baseline
  dates; its period and baseline are derived from descendants. Non-stage
  baseline values remain optional and follow `node_create` (no implicit
  baseline). The shared `_compute_baseline` helper in `operations.node` is used
  by both node creation and import. Export includes every non-null baseline so
  revised values survive round trips.
- D5: `dry_run=True` runs the same validation and returns proposed IDs without
  writes or backup. A non-empty apply rejects an already-open transaction,
  creates a verified SQLite backup, then inserts nodes, links, progress, custom
  fields, and audit entries atomically. An empty package is a no-op. Every
  audit entry uses the supplied actor; agent callers pass `agent`. Failed
  writes roll back data and audit entries while leaving the pre-write backup.
- D6: Import writes entity audit events and one `pack.imported` summary.
  `audit_log` stays append-only. Progress rows use the importing actor, not an
  actor supplied inside the package.
- D7: Export uses deterministic breadth-first traversal ordered by
  `sort_order` and ID. References within the selection use generated package
  keys; a selected node's external parent uses its existing number. Only links
  whose endpoints are both selected are exported.
- D8: Read-only JSON serializers expose node/object, find, due, link, progress,
  log, and history payloads without changing the database.

## Error behavior

`PackError.to_dict()` emits a flat object with `code`, `message`, optional
`node` and `field`, and `exit_code`. Validation errors use exit code 2;
cycle/self-link/transaction-state errors use 3; operation and unexpected
failures use 1.

## Consequences

- No schema migration is required. Internal database IDs are generated on
  import and are never package references.
- The package schema documents field shapes; hierarchy-dependent leaf/group
  rules are enforced by Python validation and focused tests.
- Import does not run date recalculation. Package validation rejects cycles
  before backup or mutation.
- CLI wiring and XLSX import/export are outside this decision.

## SPEC coverage

| Rule | Implementation |
|---|---|
| Hierarchy and groups | Parent-key resolution and group date validation |
| Required stage dates and baselines | Leaf checks and `_normalize_node` |
| Dependencies, lag, and cycles | Link normalization and core graph validation |
| Agent actor and machine-readable errors | Import actor and `PackError` |
| Atomic package import and backup | `import_pack` |
| JSON read commands | Read-only serializers |
