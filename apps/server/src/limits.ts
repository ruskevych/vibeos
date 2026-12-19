import type { ClaudeLimits, LimitWindow } from '@vibeos/claude-code';

/** A reading older than this is not shown: nothing has refreshed it for a long while. */
export const LIMITS_MAX_AGE_MS = 6 * 60 * 60 * 1000;

interface Seen extends LimitWindow {
  at: number;
}

/** Device summary shape: percent used and seconds until reset, per window. */
export interface DeviceLimits {
  h5?: number;
  h5r?: number;
  d7?: number;
  d7r?: number;
}

/**
 * The latest Claude usage limits (ADR-028), in memory only. Each window keeps its own reading
 * and is dropped once it resets or goes stale.
 */
export class LimitsStore {
  #fiveHour?: Seen;
  #sevenDay?: Seen;

  update(limits: ClaudeLimits, now: Date): void {
    const at = now.getTime();
    if (limits.fiveHour) this.#fiveHour = { ...limits.fiveHour, at };
    if (limits.sevenDay) this.#sevenDay = { ...limits.sevenDay, at };
  }

  current(now: Date): ClaudeLimits | null {
    const t = now.getTime();
    const live = (w?: Seen): LimitWindow | undefined =>
      w && t - w.at <= LIMITS_MAX_AGE_MS && w.resetsAt * 1000 > t
        ? { pct: w.pct, resetsAt: w.resetsAt }
        : undefined;
    const fiveHour = live(this.#fiveHour);
    const sevenDay = live(this.#sevenDay);
    if (!fiveHour && !sevenDay) return null;
    return { ...(fiveHour && { fiveHour }), ...(sevenDay && { sevenDay }) };
  }

  forDevice(now: Date): DeviceLimits | null {
    const c = this.current(now);
    if (!c) return null;
    const left = (w: LimitWindow) => Math.max(0, Math.round(w.resetsAt - now.getTime() / 1000));
    return {
      ...(c.fiveHour && { h5: c.fiveHour.pct, h5r: left(c.fiveHour) }),
      ...(c.sevenDay && { d7: c.sevenDay.pct, d7r: left(c.sevenDay) }),
    };
  }
}
