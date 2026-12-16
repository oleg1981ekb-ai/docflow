-- SPEC §4.2: начальная схема базы данных.
CREATE TABLE nodes (
    id               TEXT PRIMARY KEY,
    parent_id        TEXT REFERENCES nodes(id),
    node_type        TEXT NOT NULL CHECK (node_type IN
                       ('stage', 'document', 'sheet', 'decision')),
    number           TEXT,
    name             TEXT NOT NULL,
    sort_order       INTEGER NOT NULL DEFAULT 0,
    is_excluded      INTEGER NOT NULL DEFAULT 0 CHECK (is_excluded IN (0, 1)),
    manual_override  INTEGER NOT NULL DEFAULT 0 CHECK (manual_override IN (0, 1)),
    executor         TEXT,
    internal_note    TEXT,
    start_date       TEXT,
    end_date         TEXT,
    baseline_start   TEXT,
    baseline_end     TEXT,
    done_date        TEXT,
    confirmation     TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE INDEX idx_nodes_parent ON nodes(parent_id);

CREATE TABLE dependencies (
    id          TEXT PRIMARY KEY,
    pred_id     TEXT NOT NULL REFERENCES nodes(id),
    succ_id     TEXT NOT NULL REFERENCES nodes(id),
    lag_days    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    CHECK (pred_id <> succ_id)
);

CREATE INDEX idx_dependencies_pred ON dependencies(pred_id);
CREATE INDEX idx_dependencies_succ ON dependencies(succ_id);

CREATE TABLE progress_log (
    id          TEXT PRIMARY KEY,
    node_id     TEXT NOT NULL REFERENCES nodes(id),
    created_at  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    text        TEXT NOT NULL
);

CREATE INDEX idx_progress_log_node ON progress_log(node_id);

CREATE TABLE custom_fields (
    id          TEXT PRIMARY KEY,
    node_id     TEXT NOT NULL REFERENCES nodes(id),
    field_name  TEXT NOT NULL,
    field_type  TEXT NOT NULL DEFAULT 'text'
                CHECK (field_type IN ('text', 'number', 'date', 'bool')),
    value       TEXT,
    UNIQUE (node_id, field_name)
);

CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id   TEXT,
    payload     TEXT
);

CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_log_created_at ON audit_log(created_at);

-- SPEC §6, §12: журнал аудита append-only.
CREATE TRIGGER audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
