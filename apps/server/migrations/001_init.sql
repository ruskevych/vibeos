-- Normalized event log. `id` is the adapter-provided idempotency key (dedup).
CREATE TABLE events (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  id          TEXT NOT NULL UNIQUE,
  agent       TEXT NOT NULL,
  session_key TEXT NOT NULL,
  session_id  TEXT NOT NULL,
  project     TEXT NOT NULL,
  event_type  TEXT NOT NULL,
  timestamp   TEXT NOT NULL,
  payload     TEXT NOT NULL,
  received_at TEXT NOT NULL
);
CREATE INDEX events_session_seq ON events (session_key, seq);

-- Current state per session, derived by @vibeos/core applyEvent(). `data` is the Session JSON.
CREATE TABLE sessions (
  key              TEXT PRIMARY KEY,
  agent            TEXT NOT NULL,
  data             TEXT NOT NULL,
  last_activity_at TEXT NOT NULL
);
CREATE INDEX sessions_last_activity ON sessions (last_activity_at);
