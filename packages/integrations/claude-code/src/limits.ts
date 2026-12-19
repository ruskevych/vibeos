/**
 * Claude subscription usage limits (ADR-028): the rolling 5-hour and weekly windows. They are per
 * account, so a reading from any session is valid for all. Two sources, both from Claude Code:
 *
 * - Status line input (documented): `rate_limits.{five_hour,seven_day}.{used_percentage 0–100,
 *   resets_at epoch s}`. Present only for Pro/Max subscribers, after the first API response.
 * - `claude -p --output-format stream-json`: `{"type":"rate_limit_event","rate_limit_info":
 *   {"unifiedWindows":{"five_hour":{"utilization":0.48,"resetsAt":…},…}}}` (observed with Claude
 *   Code 2.1.337; not documented, so parsed defensively).
 */

export interface LimitWindow {
  /** Percent used, 0–100 (rounded). */
  pct: number;
  /** When the window resets, epoch seconds. */
  resetsAt: number;
}

export interface ClaudeLimits {
  fiveHour?: LimitWindow;
  sevenDay?: LimitWindow;
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj | undefined =>
  v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : undefined;
const num = (v: unknown): number | undefined =>
  typeof v === 'number' && Number.isFinite(v) ? v : undefined;

function window(pct: number | undefined, resetsAt: number | undefined): LimitWindow | undefined {
  if (pct === undefined || resetsAt === undefined || resetsAt <= 0) return undefined;
  return { pct: Math.round(Math.min(100, Math.max(0, pct))), resetsAt: Math.round(resetsAt) };
}

function result(fiveHour?: LimitWindow, sevenDay?: LimitWindow): ClaudeLimits | null {
  if (!fiveHour && !sevenDay) return null;
  return { ...(fiveHour && { fiveHour }), ...(sevenDay && { sevenDay }) };
}

/** Limits from the JSON a status line command receives, or null if it carries none. */
export function limitsFromStatusLine(input: unknown): ClaudeLimits | null {
  const rl = obj(obj(input)?.rate_limits);
  const w = (key: string) => {
    const o = obj(rl?.[key]);
    return window(num(o?.used_percentage), num(o?.resets_at));
  };
  return result(w('five_hour'), w('seven_day'));
}

/** Limits from a stream-json `rate_limit_event` line, or null. */
export function limitsFromStreamEvent(msg: unknown): ClaudeLimits | null {
  const m = obj(msg);
  if (m?.type !== 'rate_limit_event') return null;
  const windows = obj(obj(m.rate_limit_info)?.unifiedWindows);
  const w = (key: string) => {
    const o = obj(windows?.[key]);
    const u = num(o?.utilization);
    return window(u === undefined ? undefined : u * 100, num(o?.resetsAt));
  };
  return result(w('five_hour'), w('seven_day'));
}

/** What the status line prints, e.g. "5h 48% · 7d 31%". Empty when nothing is known. */
export function statusLineText(limits: ClaudeLimits | null): string {
  if (!limits) return '';
  const parts: string[] = [];
  if (limits.fiveHour) parts.push(`5h ${limits.fiveHour.pct}%`);
  if (limits.sevenDay) parts.push(`7d ${limits.sevenDay.pct}%`);
  return parts.join(' · ');
}
