import { describe, expect, it } from 'vitest';
import type { Session, StoredEvent } from '../../../packages/core/src/model.ts';
import { resumeCommand } from '../../dashboard/public/panels.js';

const session = (over: Partial<Session> = {}) =>
  ({ agent: 'claude-code', sessionId: 'abc-123', project: 'web', ...over }) as Session;
const ev = (payload: Record<string, unknown>) => ({ payload }) as unknown as StoredEvent;

describe('dashboard resume command', () => {
  it('uses the newest recorded folder', () => {
    const events = [ev({ cwd: '/Users/dev/old' }), ev({ cwd: '/Users/dev/web' }), ev({})];
    expect(resumeCommand(session(), events)).toEqual({
      command: 'cd /Users/dev/web && claude --resume abc-123',
      cwd: '/Users/dev/web',
    });
    expect(resumeCommand(session({ agent: 'codex' }), events)?.command).toBe(
      'cd /Users/dev/web && codex resume abc-123',
    );
  });

  it('quotes folders with spaces or quotes', () => {
    const r = resumeCommand(session(), [ev({ cwd: "/Users/dev/my app's" })]);
    expect(r?.command).toBe("cd '/Users/dev/my app'\\''s' && claude --resume abc-123");
  });

  it('falls back to the bare command without a folder', () => {
    expect(resumeCommand(session(), [ev({ cwd: 'relative' })])).toEqual({
      command: 'claude --resume abc-123',
      cwd: null,
    });
    expect(resumeCommand(session(), null)?.cwd).toBeNull();
  });

  it('offers nothing for unknown agents or unsafe ids', () => {
    expect(resumeCommand(session({ agent: 'other' }), [])).toBeNull();
    expect(resumeCommand(session({ sessionId: 'x; rm -rf ~' }), [])).toBeNull();
    expect(resumeCommand(session({ sessionId: '$(id)' }), [])).toBeNull();
  });
});
