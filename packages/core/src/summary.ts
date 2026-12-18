import type { AttentionKind, Session } from './model.ts';
import { truncate } from './model.ts';

/** Sessions with no activity for this long are treated as inactive (agent likely crashed). */
export const STALE_AFTER_MS = 2 * 60 * 60 * 1000;

const ATTENTION_PRIORITY: Record<AttentionKind, number> = {
  approval: 1,
  input: 2,
  error: 3,
  review: 4,
};

export function isActive(session: Session, now: Date): boolean {
  if (session.endedAt) return false;
  return now.getTime() - Date.parse(session.lastActivityAt) < STALE_AFTER_MS;
}

/** Sessions needing the user, most urgent first; ties broken by oldest first. */
export function attentionQueue(sessions: Session[]): Session[] {
  return sessions
    .filter((s) => s.attention !== null)
    .sort((a, b) => {
      const pa = ATTENTION_PRIORITY[a.attention!.kind];
      const pb = ATTENTION_PRIORITY[b.attention!.kind];
      return pa - pb || a.attention!.since.localeCompare(b.attention!.since);
    });
}

/** Hardware-independent indicator level. Interfaces map it to colors/sounds. */
export type Indicator = 'error' | 'attention' | 'working' | 'ok' | 'idle';

export function indicator(sessions: Session[], now: Date): Indicator {
  const active = sessions.filter((s) => isActive(s, now));
  if (sessions.some((s) => s.attention?.kind === 'error')) return 'error';
  if (sessions.some((s) => s.attention)) return 'attention';
  if (active.some((s) => s.status === 'working' || s.status === 'starting')) return 'working';
  if (active.length > 0) return 'ok';
  return 'idle';
}

export interface Overview {
  activeSessions: number;
  activeAgents: string[];
  attentionCount: number;
  completedCount: number;
  failedCount: number;
  indicator: Indicator;
}

export function overview(sessions: Session[], now: Date): Overview {
  const active = sessions.filter((s) => isActive(s, now));
  return {
    activeSessions: active.length,
    activeAgents: [...new Set(active.map((s) => s.agent))].sort(),
    attentionCount: sessions.filter((s) => s.attention).length,
    completedCount: sessions.filter((s) => s.status === 'completed').length,
    failedCount: sessions.filter((s) => s.status === 'failed').length,
    indicator: indicator(sessions, now),
  };
}

/**
 * Compact snapshot for constrained devices (K10). Short keys and truncated strings keep the
 * JSON small enough to parse comfortably in MicroPython.
 */
export interface DeviceSummary {
  v: 1;
  ts: string;
  active: number;
  attention: number;
  indicator: Indicator;
  sessions: Array<{
    k: string;
    a: string;
    p: string;
    s: string;
    t: string;
    att: AttentionKind | null;
    why: string;
    ago: number;
  }>;
}

export function deviceSummary(sessions: Session[], now: Date, limit = 12): DeviceSummary {
  const queue = attentionQueue(sessions);
  const rest = sessions
    .filter((s) => !s.attention && isActive(s, now))
    .sort((a, b) => b.lastActivityAt.localeCompare(a.lastActivityAt));
  const ov = overview(sessions, now);
  return {
    v: 1,
    ts: now.toISOString(),
    active: ov.activeSessions,
    attention: ov.attentionCount,
    indicator: ov.indicator,
    sessions: [...queue, ...rest].slice(0, limit).map((s) => ({
      k: s.key,
      a: s.agent,
      p: truncate(s.project, 24),
      s: s.status,
      t: truncate(s.currentTask ?? s.lastAction ?? '', 80),
      att: s.attention?.kind ?? null,
      why: truncate(s.attention?.reason ?? '', 60),
      ago: Math.max(0, Math.round((now.getTime() - Date.parse(s.lastActivityAt)) / 1000)),
    })),
  };
}
