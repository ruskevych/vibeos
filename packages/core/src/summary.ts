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

/** A finished or quiet session stays on the device this long after its last event (ADR-034). */
export const QUIET_VISIBLE_MS = 15 * 60 * 1000;
/** A running session silent this long has likely died without SessionEnd (ADR-034). */
export const SILENT_WORK_VISIBLE_MS = 30 * 60 * 1000;

const RUNNING_STATUSES = new Set<string>(['starting', 'working']);

/**
 * Whether a session belongs on the device (ADR-034). Anything needing the person, or listed in
 * `keep` (e.g. it has an open question), always does. Otherwise: not ended, and a running
 * session heard from within 30 min, any other within 15 min.
 */
export function isRelevant(
  session: Session,
  now: Date,
  keep: ReadonlySet<string> = new Set(),
): boolean {
  if (session.attention || keep.has(session.key)) return true;
  if (session.endedAt) return false;
  const quiet = now.getTime() - Date.parse(session.lastActivityAt);
  return quiet < (RUNNING_STATUSES.has(session.status) ? SILENT_WORK_VISIBLE_MS : QUIET_VISIBLE_MS);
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
    /** Last tool or notification, e.g. `Bash: pnpm test`. */
    la: string;
    /** Seconds from session start to its last activity (or end). */
    run: number;
    /** Events seen in the session. */
    n: number;
    /** Suggested next prompt (ADR-036); only present when there is one. */
    nx?: string;
  }>;
}

const INJECTED = /<(system-reminder|task-notification)>[\s\S]*?<\/\1>/g;

/**
 * Task text without blocks Claude Code injects into prompts. Tasks stored before the hook
 * stripped them may be cut off mid-block: an unclosed leading block leaves nothing.
 */
export function cleanTask(text: string | null): string {
  const rest = (text ?? '').replace(INJECTED, '').trim();
  return /^<(system-reminder|task-notification)>/.test(rest) ? '' : rest;
}

const seconds = (from: string, to: number) =>
  Math.max(0, Math.round((to - Date.parse(from)) / 1000));

/**
 * Lists only relevant sessions (ADR-034); the counts and indicator describe the same set, so the
 * device's session count matches its list. `keep`: session keys that must stay listed even
 * without attention (open questions); they follow the attention queue.
 */
export function deviceSummary(
  sessions: Session[],
  now: Date,
  limit = 12,
  keep: ReadonlySet<string> = new Set(),
): DeviceSummary {
  const shown = sessions.filter((s) => isRelevant(s, now, keep));
  const queue = attentionQueue(shown);
  const rest = shown
    .filter((s) => !s.attention)
    .sort(
      (a, b) =>
        Number(keep.has(b.key)) - Number(keep.has(a.key)) ||
        b.lastActivityAt.localeCompare(a.lastActivityAt),
    );
  const ov = overview(shown, now);
  return {
    v: 1,
    ts: now.toISOString(),
    active: ov.activeSessions,
    attention: ov.attentionCount,
    indicator: ov.indicator,
    sessions: [...queue, ...rest].slice(0, limit).map((s) => ({
      k: s.key,
      a: s.agent,
      p: truncate(s.project, 200),
      s: s.status,
      t: truncate(cleanTask(s.currentTask) || s.lastAction || '', 200),
      att: s.attention?.kind ?? null,
      why: truncate(s.attention?.reason ?? '', 240),
      ago: seconds(s.lastActivityAt, now.getTime()),
      la: truncate(s.lastAction ?? '', 200),
      run: seconds(s.startedAt, Date.parse(s.endedAt ?? s.lastActivityAt)),
      n: s.eventCount,
      ...(s.suggestion ? { nx: truncate(s.suggestion, 200) } : {}),
    })),
  };
}
