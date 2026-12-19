import type { ClaudeLimits, LimitWindow } from '@vibeos/claude-code';

/** A reading older than this is not shown: nothing has refreshed it for a long while. */
export const LIMITS_MAX_AGE_MS = 6 * 60 * 60 * 1000;

interface Seen extends LimitWindow {
  at: number;
}

/** A K10 counts as watching if it polled this recently. */
export const PROBE_DEVICE_WINDOW_MS = 5 * 60 * 1000;

/**
 * Decides when to spend a tiny Claude call on fresh limits (ADR-028): only while a K10 is
 * polling, only if no reading (status line or VibeOS run) arrived within the interval, never two
 * at once, and at most once per interval even when probes fail.
 */
export class LimitsProbe {
  readonly #store: LimitsStore;
  readonly #probe: () => Promise<unknown>;
  readonly #everyMs: number;
  #running = false;
  #lastRun = -Infinity;

  constructor(store: LimitsStore, probe: () => Promise<unknown>, everyMinutes: number) {
    this.#store = store;
    this.#probe = probe;
    this.#everyMs = everyMinutes * 60 * 1000;
  }

  /** Starts a probe if one is due; resolves true once it ran. */
  async tick(now: Date, deviceSeenAt: number | null): Promise<boolean> {
    const t = now.getTime();
    if (this.#everyMs <= 0 || this.#running) return false;
    if (deviceSeenAt === null || t - deviceSeenAt > PROBE_DEVICE_WINDOW_MS) return false;
    const last = this.#store.lastReadingAt();
    if (last !== null && t - last < this.#everyMs) return false;
    if (t - this.#lastRun < this.#everyMs) return false;
    this.#running = true;
    this.#lastRun = t;
    try {
      await this.#probe();
    } catch {
      // A failed probe waits for the next interval.
    } finally {
      this.#running = false;
    }
    return true;
  }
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

  /** When the newest reading arrived (ms), or null. */
  lastReadingAt(): number | null {
    const at = [this.#fiveHour?.at, this.#sevenDay?.at].filter((v) => v !== undefined);
    return at.length ? Math.max(...at) : null;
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
