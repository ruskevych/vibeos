import { describe, expect, it } from 'vitest';
import { loadConfig } from '../src/config.ts';
import { LimitsProbe, LimitsStore } from '../src/limits.ts';

const MIN = 60_000;

describe('limits probe scheduling (ADR-028)', () => {
  it('probes only while a K10 polls and no fresh reading exists, once per interval', async () => {
    const store = new LimitsStore();
    let runs = 0;
    let fail = false;
    const probe = new LimitsProbe(
      store,
      async () => {
        runs++;
        if (fail) throw new Error('claude missing');
      },
      15,
    );
    const t0 = Date.parse('2026-12-19T01:00:00Z');
    const at = (min: number) => new Date(t0 + min * MIN);

    expect(await probe.tick(at(0), null)).toBe(false); // no K10
    expect(await probe.tick(at(0), t0 - 6 * MIN)).toBe(false); // K10 went quiet
    expect(await probe.tick(at(0), t0)).toBe(true);
    expect(await probe.tick(at(5), t0 + 5 * MIN)).toBe(false); // within the interval
    // A status line reading arrives: no probe until it is 15 minutes old.
    store.update({ fiveHour: { pct: 10, resetsAt: t0 / 1000 + 3600 } }, at(14));
    expect(await probe.tick(at(20), t0 + 20 * MIN)).toBe(false);
    expect(await probe.tick(at(29), t0 + 29 * MIN)).toBe(true);
    // A failed probe waits a full interval too.
    fail = true;
    expect(await probe.tick(at(45), t0 + 45 * MIN)).toBe(true);
    expect(await probe.tick(at(50), t0 + 50 * MIN)).toBe(false);
    expect(runs).toBe(3);
  });

  it('never runs two probes at once, and 0 minutes turns it off', async () => {
    const store = new LimitsStore();
    let release = () => {};
    const slow = new LimitsProbe(store, () => new Promise<void>((r) => (release = r)), 1);
    const now = new Date();
    const first = slow.tick(now, now.getTime());
    expect(await slow.tick(new Date(now.getTime() + 5 * MIN), now.getTime())).toBe(false);
    release();
    expect(await first).toBe(true);
    const off = new LimitsProbe(store, async () => {}, 0);
    expect(await off.tick(now, now.getTime())).toBe(false);
  });

  it('defaults to every 15 minutes and rejects bad values', () => {
    const base = { VIBEOS_DB_PATH: ':memory:' };
    expect(loadConfig(base).limitsProbeMinutes).toBe(15);
    expect(loadConfig({ ...base, VIBEOS_LIMITS_PROBE_MINUTES: '0' }).limitsProbeMinutes).toBe(0);
    expect(() => loadConfig({ ...base, VIBEOS_LIMITS_PROBE_MINUTES: '-1' })).toThrow();
  });
});
