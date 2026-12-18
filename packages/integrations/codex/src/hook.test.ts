import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import type { Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import {
  CODEX_HOOK_EVENTS,
  forwarderCommand,
  hasCodexHooks,
  installCodexHooks,
  normalizeCodexHook,
  uninstallCodexHooks,
} from './index.ts';

const at = new Date('2026-01-01T00:00:00.000Z');
// Docs-shaped, NOT captured (see the fixture's _note).
const { payloads } = JSON.parse(
  readFileSync(new URL('../fixtures/hooks-from-docs.json', import.meta.url), 'utf8'),
) as { payloads: unknown[] };

describe('normalizeCodexHook (docs-shaped payloads)', () => {
  it('maps the documented lifecycle', () => {
    const events = payloads.map((p) => normalizeCodexHook(p, at));
    expect(events.map((e) => e?.eventType)).toEqual([
      'session.started',
      'prompt.submitted',
      'tool.started',
      'approval.requested',
      'tool.completed',
      'turn.completed',
      'session.ended',
    ]);
    expect(events[0]).toMatchObject({ agent: 'codex', project: 'demo' });
    expect(events[1]?.payload.text).toBe('Run the tests with API_KEY=***');
    expect(events[2]?.payload.summary).toBe('Bash: pnpm test');
    expect(new Set(events.map((e) => e?.id)).size).toBe(events.length);
  });

  it('reduces to an approval wait, then completion', () => {
    const events = payloads.map((p) => normalizeCodexHook(p, at)!);
    const waiting = events.slice(0, 4).reduce<Session | undefined>(applyEvent, undefined)!;
    expect(waiting).toMatchObject({
      status: 'waiting_for_approval',
      attention: { kind: 'approval' },
    });
    const done = events.slice(0, 6).reduce<Session | undefined>(applyEvent, undefined)!;
    expect(done).toMatchObject({ status: 'completed', attention: { kind: 'review' } });
  });

  it('uses stable ids for redelivered payloads and rejects invalid input', () => {
    expect(normalizeCodexHook(payloads[2], at)?.id).toBe(normalizeCodexHook(payloads[2], at)?.id);
    expect(normalizeCodexHook({ hook_event_name: 'Stop' }, at)).toBeNull();
    expect(normalizeCodexHook('nope', at)).toBeNull();
    expect(
      normalizeCodexHook({ hook_event_name: 'PreCompact', session_id: 's', trigger: 'auto' }, at),
    ).toBeNull();
  });

  it('maps Interrupt to turn.interrupted', () => {
    const e = normalizeCodexHook(
      { hook_event_name: 'Interrupt', session_id: 's', turn_id: 't' },
      at,
    );
    expect(e?.eventType).toBe('turn.interrupted');
  });
});

describe('hooks.json merge', () => {
  const url = 'http://127.0.0.1:7420/hooks/codex';

  it('builds a silent, never-failing loopback forwarder', () => {
    const cmd = forwarderCommand(url);
    expect(cmd).toContain('-o /dev/null');
    expect(cmd).toContain('--data-binary @-');
    expect(cmd.endsWith('|| true')).toBe(true);
    expect(() => forwarderCommand('http://example.com/hooks/codex')).toThrow();
    expect(() => forwarderCommand('http://127.0.0.1:7420/other')).toThrow();
  });

  it('installs idempotently and keeps user hooks', () => {
    const user = {
      description: 'mine',
      hooks: { PostToolUse: [{ matcher: 'Bash', hooks: [{ type: 'command', command: 'lint' }] }] },
    };
    const once = installCodexHooks(user, url);
    const twice = installCodexHooks(once, url);
    expect(twice).toEqual(once);
    expect(hasCodexHooks(once)).toBe(true);
    const hooks = once.hooks as Record<string, { hooks: { async?: boolean }[] }[]>;
    expect(Object.keys(hooks).sort()).toEqual([...CODEX_HOOK_EVENTS].sort());
    expect(hooks.PostToolUse).toHaveLength(2);
    expect(hooks.SessionEnd?.[0]?.hooks[0]?.async).toBe(false);
    expect(hooks.Stop?.[0]?.hooks[0]?.async).toBe(true);
    expect(uninstallCodexHooks(once)).toEqual(user);
    expect(uninstallCodexHooks({})).toEqual({});
  });
});

describe('normalizeCodexHook (real codex exec capture, failed turn)', () => {
  const real = (
    JSON.parse(
      readFileSync(new URL('../fixtures/hooks-exec-failed-turn.json', import.meta.url), 'utf8'),
    ) as { payloads: unknown[] }
  ).payloads;

  it('maps live payloads and surfaces the failure that Stop never reports', () => {
    const events = real.map((p) => normalizeCodexHook(p, at));
    expect(events.map((e) => e?.eventType ?? null)).toEqual([
      'session.started',
      'prompt.submitted',
      null, // PreModelRequest: not mapped
      'error',
      'error',
      'session.ended',
    ]);
    expect(events[1]).toMatchObject({ project: 'demo', payload: { text: 'Say hi' } });
    expect(events[1]?.payload.cwd).toMatch(/\/demo$/);
    const mapped = events.filter((e) => e !== null);
    expect(new Set(mapped.map((e) => e.id)).size).toBe(mapped.length);
    const beforeEnd = mapped.slice(0, -1).reduce<Session | undefined>(applyEvent, undefined)!;
    expect(beforeEnd).toMatchObject({ status: 'failed', attention: { kind: 'error' } });
    expect(beforeEnd.attention?.reason).toMatch(/401 Unauthorized/);
  });
});
