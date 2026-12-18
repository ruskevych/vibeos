-- Unified tasks (ADR-018). `data` is the Task JSON; status columns are duplicated for queries.
CREATE TABLE tasks (
  id               TEXT PRIMARY KEY,
  dedup_key        TEXT NOT NULL,
  approval_status  TEXT NOT NULL,
  execution_status TEXT NOT NULL,
  data             TEXT NOT NULL,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);
CREATE INDEX tasks_dedup ON tasks (dedup_key);
CREATE INDEX tasks_updated ON tasks (updated_at);

-- Execute-level actions awaiting/after user confirmation (ADR-017). `data` is the PendingAction JSON.
CREATE TABLE actions (
  id         TEXT PRIMARY KEY,
  capability TEXT NOT NULL,
  status     TEXT NOT NULL,
  data       TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX actions_created ON actions (created_at);

-- Append-only audit log of every action transition.
CREATE TABLE action_log (
  seq       INTEGER PRIMARY KEY AUTOINCREMENT,
  action_id TEXT NOT NULL,
  status    TEXT NOT NULL,
  actor     TEXT NOT NULL,
  detail    TEXT,
  at        TEXT NOT NULL
);
CREATE INDEX action_log_action ON action_log (action_id, seq);

-- Small key/value state (e.g. Slack last-checked time). Never secrets.
CREATE TABLE kv (
  key        TEXT PRIMARY KEY,
  value      TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
