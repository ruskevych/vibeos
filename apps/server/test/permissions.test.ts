import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { request } from 'node:http';
import type { AddressInfo } from 'node:net';
import { buildApp } from '../src/app.ts';
import { Store } from '../src/db/store.ts';
import { PERMISSION_DETAIL_MAX } from '@vibeos/claude-code';

const TOKEN = 'test-token-0123456789abcdef';
const fixture = (name: string) => {
  const raw = JSON.parse(
    readFileSync(
      new URL(`../../../packages/integrations/claude-code/fixtures/${name}`, import.meta.url),
      'utf8',
    ),
  ) as Record<string, unknown>;
  delete raw._note;
  return raw;
};
/** Real (sanitized) PermissionRequest from an interactive CLI session. */
const cli = fixture('permission-request.cli.json');
/** Real (sanitized) PermissionRequest from a desktop-app session. */
const desktop = fixture('permission-request.desktop.json');
const KEY = `claude-code:${cli.session_id as string}`;
const remote = { remoteAddress: '192.168.1.50', headers: { authorization: `Bearer ${TOKEN}` } };

let store: Store;
let app: Awaited<ReturnType<typeof buildApp>>;

async function setup(approvalWindowSeconds = 5) {
  store = new Store(':memory:');
  app = await buildApp({ store, config: { deviceToken: TOKEN, approvalWindowSeconds } });
}
beforeEach(() => setup());
afterEach(async () => {
  await app.close();
  store.close();
});

/** Fire the permission hook (held open) and wait until its prompt is listed. */
async function hold(payload: Record<string, unknown> = cli) {
  const hook = app.inject({ method: 'POST', url: '/hooks/claude-code/permission', payload });
  for (let i = 0; i < 100; i++) {
    const list = (await app.inject({ url: '/api/permissions' })).json();
    if (list.length) return { hook, id: list[0].id as string };
    await new Promise((r) => setTimeout(r, 5));
  }
  throw new Error('permission prompt never opened');
}

const decide = (id: string, behavior: unknown, opts: object = remote) =>
  app.inject({
    method: 'POST',
    url: `/api/permissions/${id}/decide`,
    payload: { behavior },
    ...opts,
  });

describe('Claude permission prompts (ADR-040)', () => {
  it('allows from the K10 with exactly the documented body and audits it', async () => {
    const { hook, id } = await hold();

    const summary = (await app.inject({ url: '/api/device/summary', ...remote })).json();
    expect(summary.sessions[0]).toMatchObject({ k: KEY, att: 'approval', pa: id });
    expect(summary.sessions[0].pe).toBeGreaterThan(0);
    expect(summary.sessions[0].pe).toBeLessThanOrEqual(5);

    const view = (await app.inject({ url: `/api/permissions/${id}`, ...remote })).json();
    expect(view).toMatchObject({
      sessionKey: KEY,
      project: 'proj',
      tool: 'Bash',
      detail: 'touch six.txt', // The command, not Claude's description of it.
      complete: true,
      preview: 'Bash: touch six.txt',
    });

    expect((await decide(id, 'allow')).json()).toEqual({ status: 'allowed', duplicate: false });
    const res = await hook;
    expect(res.statusCode).toBe(200);
    // Nothing but the behaviour: no updatedInput, updatedPermissions, setMode or interrupt.
    expect(res.json()).toEqual({
      hookSpecificOutput: { hookEventName: 'PermissionRequest', decision: { behavior: 'allow' } },
    });

    const events = (await app.inject({ url: `/api/events?session=${KEY}` })).json();
    const audit = (events.events ?? events).find(
      (e: { id: string }) => e.id === `vibeos:permission:${id}:decided`,
    );
    expect(audit.payload).toMatchObject({
      kind: 'permission.decided',
      summary: 'Allowed from k10: Bash: touch six.txt',
      decision: 'allow',
      source: 'k10',
      tool: 'Bash',
    });

    // Idempotent resend vs a conflicting late decision.
    expect((await decide(id, 'allow')).json()).toEqual({ status: 'allowed', duplicate: true });
    expect((await decide(id, 'deny')).statusCode).toBe(409);
    const after = (await app.inject({ url: '/api/device/summary', ...remote })).json();
    expect(after.sessions[0].pa).toBeUndefined();
  });

  it('denies from the dashboard with a message and records the loopback surface', async () => {
    const { hook, id } = await hold(desktop);
    // The surface comes from the connection, not from anything in the body.
    const res = await app.inject({
      method: 'POST',
      url: `/api/permissions/${id}/decide`,
      payload: { behavior: 'deny', source: 'k10' },
    });
    expect(res.json()).toEqual({ status: 'denied', duplicate: false });
    expect((await hook).json()).toEqual({
      hookSpecificOutput: {
        hookEventName: 'PermissionRequest',
        decision: { behavior: 'deny', message: 'Denied by the user in VibeOS' },
      },
    });
    const events = (
      await app.inject({ url: `/api/events?session=claude-code:${desktop.session_id as string}` })
    ).json();
    const audit = (events.events ?? events).find((e: { id: string }) => e.id.endsWith(':decided'));
    expect(audit.payload).toMatchObject({ decision: 'deny', source: 'dashboard' });
    expect(audit.payload.summary).toMatch(/^Denied from dashboard: Bash: sed -n 96,130p/);
  });

  it('rejects bad decisions, unknown ids, missing auth and cross-origin posts', async () => {
    const { hook, id } = await hold();
    expect((await decide(id, 'always')).statusCode).toBe(400);
    expect((await decide(id, undefined)).statusCode).toBe(400);
    expect((await decide('p_nope', 'allow')).statusCode).toBe(404);
    const noToken = await app.inject({
      method: 'POST',
      url: `/api/permissions/${id}/decide`,
      payload: { behavior: 'allow' },
      remoteAddress: '192.168.1.50',
    });
    expect(noToken.statusCode).toBe(401);
    const crossSite = await decide(id, 'allow', { headers: { origin: 'https://evil.example' } });
    expect(crossSite.statusCode).toBe(403);
    // The prompt is still open after all of that.
    expect((await app.inject({ url: '/api/permissions' })).json()).toHaveLength(1);
    expect((await decide(id, 'deny')).statusCode).toBe(200);
    await hook;
  });

  it('times out to "no decision", never to an allow', async () => {
    await app.close();
    store.close();
    await setup(0.05);
    const { hook } = await hold();
    const res = await hook;
    expect(res.statusCode).toBe(204);
    expect(res.body).toBe('');
  });

  it('never holds or decides AskUserQuestion, ExitPlanMode or other payloads', async () => {
    for (const tool_name of ['AskUserQuestion', 'ExitPlanMode']) {
      const res = await app.inject({
        method: 'POST',
        url: '/hooks/claude-code/permission',
        payload: { ...cli, tool_name, tool_input: { questions: [], plan: 'x' } },
      });
      expect(res.statusCode).toBe(204);
    }
    const other = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/permission',
      payload: { ...cli, hook_event_name: 'PreToolUse' },
    });
    expect(other.statusCode).toBe(204);
    expect((await app.inject({ url: '/api/permissions' })).json()).toEqual([]);
  });

  it('is loopback-only and holds nothing when the window is 0', async () => {
    const res = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/permission',
      payload: cli,
      ...remote,
    });
    expect(res.statusCode).toBe(403);
    await app.close();
    store.close();
    await setup(0);
    const off = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/permission',
      payload: cli,
    });
    expect(off.statusCode).toBe(204);
  });

  it('releases when the terminal answered first (same call ran) or the turn ended', async () => {
    const { hook, id } = await hold();
    // A different call finishing in parallel does not release it.
    await app.inject({
      method: 'POST',
      url: '/hooks/claude-code',
      payload: {
        ...cli,
        hook_event_name: 'PostToolUse',
        tool_name: 'Read',
        tool_input: { file_path: '/x' },
        tool_use_id: 'toolu_1',
      },
    });
    expect((await app.inject({ url: '/api/permissions' })).json()).toHaveLength(1);
    // Terminal "Yes": PostToolUse for this call (key order differs; still the same call).
    await app.inject({
      method: 'POST',
      url: '/hooks/claude-code',
      payload: {
        session_id: cli.session_id,
        hook_event_name: 'PostToolUse',
        tool_name: 'Bash',
        tool_input: { description: 'Create an empty file named six.txt', command: 'touch six.txt' },
        tool_use_id: 'toolu_2',
        tool_response: { stdout: '' },
      },
    });
    expect((await hook).statusCode).toBe(204);
    expect((await decide(id, 'allow')).statusCode).toBe(409);

    const second = await hold();
    await app.inject({
      method: 'POST',
      url: '/hooks/claude-code',
      payload: { session_id: cli.session_id, hook_event_name: 'Stop' },
    });
    expect((await second.hook).statusCode).toBe(204);
  });

  it('releases when Claude closes the hook connection (terminal "No")', async () => {
    await app.listen({ port: 0, host: '127.0.0.1' });
    const { port } = app.server.address() as AddressInfo;
    const req = request({
      host: '127.0.0.1',
      port,
      method: 'POST',
      path: '/hooks/claude-code/permission',
      headers: { 'content-type': 'application/json' },
    });
    req.on('error', () => {});
    req.end(JSON.stringify(cli));
    let id = '';
    for (let i = 0; i < 100 && !id; i++) {
      id = (await app.inject({ url: '/api/permissions' })).json()[0]?.id ?? '';
      await new Promise((r) => setTimeout(r, 5));
    }
    expect(id).not.toBe('');
    req.destroy();
    for (let i = 0; i < 100; i++) {
      if (!(await app.inject({ url: '/api/permissions' })).json().length) break;
      await new Promise((r) => setTimeout(r, 5));
    }
    expect((await app.inject({ url: '/api/permissions' })).json()).toEqual([]);
    expect((await decide(id, 'allow')).statusCode).toBe(409);
  });

  it('server shutdown releases with no decision', async () => {
    const { hook } = await hold();
    await app.close();
    expect((await hook).statusCode).toBe(204);
    await setup();
  });

  it('only lets a person deny a call too long to show in full', async () => {
    const long = { ...cli, tool_input: { command: `echo ${'a'.repeat(PERMISSION_DETAIL_MAX)}` } };
    const { hook, id } = await hold(long);
    const view = (await app.inject({ url: `/api/permissions/${id}` })).json();
    expect(view.complete).toBe(false);
    expect(view.detail.length).toBe(PERMISSION_DETAIL_MAX);
    const allow = await decide(id, 'allow');
    expect(allow.statusCode).toBe(409);
    expect(allow.json().error).toMatch(/terminal/);
    expect((await decide(id, 'deny')).statusCode).toBe(200);
    expect((await hook).json().hookSpecificOutput.decision.behavior).toBe('deny');
  });

  it('masks NAME=value secrets in what it shows', async () => {
    const secret = { ...cli, tool_input: { command: 'API_TOKEN=abc123 pnpm deploy' } };
    const { hook, id } = await hold(secret);
    const view = (await app.inject({ url: `/api/permissions/${id}` })).json();
    expect(view.detail).toBe('API_TOKEN=*** pnpm deploy');
    expect(JSON.stringify(view)).not.toContain('abc123');
    await decide(id, 'deny');
    await hook;
  });
});
