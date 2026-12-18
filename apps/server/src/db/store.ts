import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import type { AgentEvent, Session, StoredEvent } from '@vibeos/core';
import { applyEvent, sessionKey } from '@vibeos/core';
import { migrate } from './migrate.ts';

interface EventRow {
  seq: number;
  id: string;
  agent: string;
  session_id: string;
  project: string;
  event_type: string;
  timestamp: string;
  payload: string;
}

function toEvent(r: EventRow): StoredEvent {
  return {
    seq: r.seq,
    id: r.id,
    agent: r.agent,
    sessionId: r.session_id,
    project: r.project,
    eventType: r.event_type as StoredEvent['eventType'],
    timestamp: r.timestamp,
    payload: JSON.parse(r.payload) as Record<string, unknown>,
  };
}

export type IngestResult =
  { duplicate: true } | { duplicate: false; event: StoredEvent; session: Session };

/** SQLite-backed event log + session state. Synchronous (node:sqlite), single writer. */
export class Store {
  readonly db: DatabaseSync;

  constructor(path: string) {
    if (path !== ':memory:') mkdirSync(dirname(path), { recursive: true });
    this.db = new DatabaseSync(path);
    this.db.exec('PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON;');
    migrate(this.db);
  }

  /** Insert an event (idempotent on event.id) and update its session in one transaction. */
  ingest(event: AgentEvent, receivedAt = new Date()): IngestResult {
    const key = sessionKey(event.agent, event.sessionId);
    this.db.exec('BEGIN');
    try {
      const res = this.db
        .prepare(
          `INSERT OR IGNORE INTO events
           (id, agent, session_key, session_id, project, event_type, timestamp, payload, received_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        )
        .run(
          event.id,
          event.agent,
          key,
          event.sessionId,
          event.project,
          event.eventType,
          event.timestamp,
          JSON.stringify(event.payload),
          receivedAt.toISOString(),
        );
      if (res.changes === 0) {
        this.db.exec('COMMIT');
        return { duplicate: true };
      }
      const session = applyEvent(this.getSession(key), event);
      this.saveSession(session);
      this.db.exec('COMMIT');
      return { duplicate: false, event: { ...event, seq: Number(res.lastInsertRowid) }, session };
    } catch (err) {
      this.db.exec('ROLLBACK');
      throw err;
    }
  }

  private saveSession(s: Session): void {
    this.db
      .prepare(
        `INSERT INTO sessions (key, agent, data, last_activity_at) VALUES (?, ?, ?, ?)
         ON CONFLICT(key) DO UPDATE SET data = excluded.data, last_activity_at = excluded.last_activity_at`,
      )
      .run(s.key, s.agent, JSON.stringify(s), s.lastActivityAt);
  }

  getSession(key: string): Session | undefined {
    const row = this.db.prepare('SELECT data FROM sessions WHERE key = ?').get(key) as
      { data: string } | undefined;
    return row ? (JSON.parse(row.data) as Session) : undefined;
  }

  /** Most recently active first. */
  listSessions(limit = 200): Session[] {
    const rows = this.db
      .prepare('SELECT data FROM sessions ORDER BY last_activity_at DESC LIMIT ?')
      .all(limit) as { data: string }[];
    return rows.map((r) => JSON.parse(r.data) as Session);
  }

  /** Clear a session's attention flag (user acknowledged it). Returns the updated session. */
  dismissAttention(key: string): Session | undefined {
    const s = this.getSession(key);
    if (!s) return undefined;
    const next = { ...s, attention: null };
    this.saveSession(next);
    return next;
  }

  /** Events after `sinceSeq` (ascending), or the latest `limit` events when sinceSeq is omitted. */
  listEvents(opts: { sinceSeq?: number; limit?: number; sessionKey?: string } = {}): StoredEvent[] {
    const limit = Math.min(Math.max(opts.limit ?? 100, 1), 1000);
    const where: string[] = [];
    const args: (string | number)[] = [];
    if (opts.sessionKey) {
      where.push('session_key = ?');
      args.push(opts.sessionKey);
    }
    if (opts.sinceSeq !== undefined) {
      where.push('seq > ?');
      args.push(opts.sinceSeq);
    }
    const clause = where.length ? `WHERE ${where.join(' AND ')}` : '';
    const order = opts.sinceSeq !== undefined ? 'ASC' : 'DESC';
    const rows = this.db
      .prepare(`SELECT * FROM events ${clause} ORDER BY seq ${order} LIMIT ?`)
      .all(...args, limit) as unknown as EventRow[];
    const events = rows.map(toEvent);
    return order === 'DESC' ? events.reverse() : events;
  }

  stats(): { events: number; sessions: number; lastEventAt: string | null } {
    const e = this.db
      .prepare('SELECT COUNT(*) AS n, MAX(received_at) AS last FROM events')
      .get() as {
      n: number;
      last: string | null;
    };
    const s = this.db.prepare('SELECT COUNT(*) AS n FROM sessions').get() as { n: number };
    return { events: e.n, sessions: s.n, lastEventAt: e.last };
  }

  ping(): boolean {
    return (this.db.prepare('SELECT 1 AS ok').get() as { ok: number }).ok === 1;
  }

  close(): void {
    this.db.close();
  }
}
