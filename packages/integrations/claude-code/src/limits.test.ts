import { describe, expect, it } from 'vitest';
import {
  installStatusLine,
  limitsFromStatusLine,
  limitsFromStreamEvent,
  statusLineText,
  uninstallHooks,
} from './index.ts';

const url = 'http://127.0.0.1:7420/hooks/claude-code';

describe('Claude usage limits (ADR-028)', () => {
  it('reads the documented status line input', () => {
    // Shape from the status line docs (code.claude.com/docs/en/statusline), values made up.
    const input = {
      session_id: 's',
      cwd: '/private/path',
      rate_limits: {
        five_hour: { used_percentage: 23.5, resets_at: 1738425600 },
        seven_day: { used_percentage: 41.2, resets_at: 1738857600 },
      },
    };
    expect(limitsFromStatusLine(input)).toEqual({
      fiveHour: { pct: 24, resetsAt: 1738425600 },
      sevenDay: { pct: 41, resetsAt: 1738857600 },
    });
    const one = { rate_limits: { seven_day: { used_percentage: 120, resets_at: 5 } } };
    expect(limitsFromStatusLine(one)).toEqual({ sevenDay: { pct: 100, resetsAt: 5 } });
    for (const bad of [null, {}, { rate_limits: {} }, { rate_limits: { five_hour: {} } }, 'x']) {
      expect(limitsFromStatusLine(bad)).toBeNull();
    }
  });

  it('reads the stream-json rate_limit_event', () => {
    // Captured from `claude -p --output-format stream-json` (Claude Code 2.1.337), ids replaced.
    const event = {
      type: 'rate_limit_event',
      rate_limit_info: {
        status: 'allowed',
        resetsAt: 1797643200,
        rateLimitType: 'five_hour',
        unifiedWindows: {
          five_hour: { utilization: 0.48, resetsAt: 1797643200, status: 'allowed' },
          seven_day: { utilization: 0.31, resetsAt: 1798120800, status: 'allowed' },
        },
      },
      session_id: 'demo',
    };
    expect(limitsFromStreamEvent(event)).toEqual({
      fiveHour: { pct: 48, resetsAt: 1797643200 },
      sevenDay: { pct: 31, resetsAt: 1798120800 },
    });
    expect(limitsFromStreamEvent({ type: 'rate_limit_event', rate_limit_info: {} })).toBeNull();
    expect(limitsFromStreamEvent({ type: 'result' })).toBeNull();
  });

  it('prints a short status line', () => {
    expect(
      statusLineText({ fiveHour: { pct: 48, resetsAt: 1 }, sevenDay: { pct: 31, resetsAt: 1 } }),
    ).toBe('5h 48% · 7d 31%');
    expect(statusLineText({ sevenDay: { pct: 9, resetsAt: 1 } })).toBe('7d 9%');
    expect(statusLineText(null)).toBe('');
  });

  it('installs its status line only where the user has none, and removes only its own', () => {
    const { settings, installed } = installStatusLine({ model: 'x' }, url);
    expect(installed).toBe(true);
    expect(settings.statusLine).toEqual({
      type: 'command',
      command: `curl -s -m 1 -H 'Content-Type: application/json' --data-binary @- ${url}/status`,
    });
    expect(installStatusLine(settings, url)).toEqual({ settings, installed: true });
    expect(uninstallHooks(settings)).toEqual({ model: 'x' });
    const own = { statusLine: { type: 'command', command: '~/.claude/line.sh' } };
    expect(installStatusLine(own, url)).toEqual({ settings: own, installed: false });
    expect(uninstallHooks(own)).toEqual(own);
  });
});
