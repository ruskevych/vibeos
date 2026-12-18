import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import type { Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import {
  describeTool,
  hasHooks,
  installHooks,
  normalizeHook,
  redact,
  uninstallHooks,
  HOOK_EVENTS,
} from './index.ts';

/** Real payloads captured from `claude -p` (Claude Code 2.1.170), paths/ids sanitized. */
const fixture = JSON.parse(
  readFileSync(new URL('../fixtures/headless-session.json', import.meta.url), 'utf8'),
) as Record<string, unknown>[];
const at = new Date('2026-01-01T00:00:00.000Z');

describe('normalizeHook', () => {
  it('maps a real headless session end to end', () => {
    const events = fixture.map((raw) => normalizeHook(raw, at)!);
    expect(events.map((e) => e.eventType)).toEqual([
      'prompt.submitted',
      'tool.started',
      'tool.completed',
      'turn.completed',
      'session.ended',
    ]);
    expect(events[0]).toMatchObject({ agent: 'claude-code', project: 'demo' });
    expect(events[1]?.payload.summary).toBe('Bash: echo vibeos-hello');
    expect(events[1]?.id).toContain('toolu_');
    expect(events[1]?.id).not.toBe(events[2]?.id);

    const session = events.reduce<Session | undefined>(applyEvent, undefined)!;
    expect(session.currentTask).toMatch(/^Run the shell command/);
    expect(session.status).toBe('completed');
    expect(session.endedAt).not.toBeNull();
  });

  it('produces stable ids for identical payloads (dedup)', () => {
    expect(normalizeHook(fixture[0], at)!.id).toBe(normalizeHook(fixture[0], new Date())!.id);
  });

  it('maps attention-relevant hooks', () => {
    const base = { session_id: 's', cwd: '/x/proj' };
    const perm = normalizeHook(
      {
        ...base,
        hook_event_name: 'PermissionRequest',
        tool_name: 'Bash',
        tool_input: { command: 'rm -rf build' },
      },
      at,
    );
    expect(perm).toMatchObject({
      eventType: 'approval.requested',
      payload: { summary: 'Bash: rm -rf build' },
    });
    const ask = normalizeHook(
      {
        ...base,
        hook_event_name: 'Notification',
        notification_type: 'elicitation_dialog',
        message: 'Pick one',
      },
      at,
    );
    expect(ask?.eventType).toBe('input.requested');
    const idle = normalizeHook(
      {
        ...base,
        hook_event_name: 'Notification',
        notification_type: 'idle_prompt',
        message: 'waiting',
      },
      at,
    );
    expect(idle?.eventType).toBe('notification');
    const fail = normalizeHook(
      { ...base, hook_event_name: 'StopFailure', error: 'rate_limit' },
      at,
    );
    expect(fail).toMatchObject({ eventType: 'turn.failed', payload: { summary: 'rate_limit' } });
    const intr = normalizeHook(
      {
        ...base,
        hook_event_name: 'PostToolUseFailure',
        tool_name: 'Bash',
        is_interrupt: true,
        tool_use_id: 't1',
      },
      at,
    );
    expect(intr?.eventType).toBe('turn.interrupted');
  });

  it('rejects invalid input and redacts secrets', () => {
    expect(normalizeHook({ hook_event_name: 'Stop' }, at)).toBeNull();
    expect(normalizeHook('nope', at)).toBeNull();
    expect(redact('API_KEY=abc123 GITHUB_TOKEN=xyz ok=1')).toBe(
      'API_KEY=*** GITHUB_TOKEN=*** ok=1',
    );
    expect(describeTool('Bash', { command: 'export OPENAI_API_KEY=sk-1' })).toBe(
      'Bash: export OPENAI_API_KEY=***',
    );
  });
});

describe('settings merge', () => {
  const url = 'http://127.0.0.1:7420/hooks/claude-code';
  const existing = {
    model: 'opus',
    hooks: {
      PreToolUse: [{ matcher: 'Agent', hooks: [{ type: 'command', command: 'other-tool pre' }] }],
    },
  };

  it('adds hooks without touching existing config, idempotently', () => {
    const once = installHooks(existing, url);
    const twice = installHooks(once, url);
    expect(twice).toEqual(once);
    expect(once.model).toBe('opus');
    const hooks = once.hooks as Record<string, unknown[]>;
    expect(Object.keys(hooks).sort()).toEqual([...HOOK_EVENTS].sort());
    expect(hooks.PreToolUse).toHaveLength(2);
    expect(hooks.PreToolUse?.[0]).toEqual(existing.hooks.PreToolUse[0]);
    expect(hasHooks(once)).toBe(true);
  });

  it('updates the url and uninstalls cleanly', () => {
    const moved = installHooks(
      installHooks(existing, url),
      'http://127.0.0.1:9999/hooks/claude-code',
    );
    expect(JSON.stringify(moved)).not.toContain(':7420');
    expect(uninstallHooks(moved)).toEqual(existing);
    expect(uninstallHooks(installHooks({}, url))).toEqual({});
    expect(hasHooks(existing)).toBe(false);
  });
});
