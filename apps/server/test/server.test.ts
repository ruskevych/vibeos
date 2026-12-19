import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { WebSocket } from 'ws';
import type { AgentEvent } from '@vibeos/core';
import { buildApp } from '../src/app.ts';
import { loadConfig } from '../src/config.ts';
import { Store } from '../src/db/store.ts';

const TOKEN = 'test-token-0123456789abcdef';
const fixture = JSON.parse(
  readFileSync(
    new URL(
      '../../../packages/integrations/claude-code/fixtures/headless-session.json',
      import.meta.url,
    ),
    'utf8',
  ),
) as Record<string, unknown>[];

function event(overrides: Partial<AgentEvent> = {}): AgentEvent {
  return {
    id: 'evt-1',
    agent: 'codex',
    sessionId: 'thr_1',
    project: 'vibeos',
    eventType: 'approval.requested',
    timestamp: '2026-01-01T00:00:00.000Z',
    payload: { summary: 'Run: rm -rf dist' },
    ...overrides,
  };
}

let store: Store;
let app: Awaited<ReturnType<typeof buildApp>>;

beforeEach(async () => {
  store = new Store(':memory:');
  app = await buildApp({ store, config: { deviceToken: TOKEN } });
});
afterEach(async () => {
  await app.close();
  store.close();
});

describe('server', () => {
  it('reports health', async () => {
    const res = await app.inject({ url: '/health' });
    expect(res.statusCode).toBe(200);
    expect(res.json()).toMatchObject({ status: 'ok', version: '0.2.0' });
  });

  it('serves the dashboard modules from a fixed allowlist', async () => {
    const page = await app.inject({ url: '/' });
    expect(page.statusCode).toBe(200);
    expect(page.headers['content-security-policy']).toContain("default-src 'self'");
    // Every module the dashboard imports must be on the allowlist.
    for (const file of ['app.js', 'dom.js', 'panels.js', 'question.js', 'robot.js']) {
      const res = await app.inject({ url: `/${file}` });
      expect(res.statusCode, file).toBe(200);
      expect(res.headers['content-type']).toMatch(/^text\/javascript/);
      for (const [, dep] of res.body.matchAll(/from '\.\/([\w-]+\.js)'/g))
        expect((await app.inject({ url: `/${dep}` })).statusCode, dep).toBe(200);
      // JSON imports (robot art) resolve against /<file>, i.e. to the site root.
      for (const [, json] of res.body.matchAll(/from '((?:\.\.\/)+[\w/-]+\.json)'/g)) {
        const url = new URL(json ?? '', `http://x/${file}`).pathname;
        const dep = await app.inject({ url });
        expect(dep.statusCode, url).toBe(200);
        expect(dep.headers['content-type'], url).toBe('application/json');
      }
    }
    expect((await app.inject({ url: '/styles.css' })).statusCode).toBe(200);
    const head = await app.inject({ url: '/assets/robot/head.webp' });
    expect(head.statusCode).toBe(200);
    expect(head.headers['content-type']).toBe('image/webp');
    expect(head.rawPayload.subarray(8, 12).toString()).toBe('WEBP');
    expect((await app.inject({ url: '/assets/robot/build_robot.py' })).statusCode).toBe(404);
    expect((await app.inject({ url: '/assets/robot/idle.webp' })).statusCode).toBe(404);
    expect((await app.inject({ url: '/package.json' })).statusCode).toBe(404);
    expect((await app.inject({ url: '/..%2Fpackage.json' })).statusCode).toBe(404);
  });

  it('ingests, deduplicates and exposes normalized events', async () => {
    const first = await app.inject({ method: 'POST', url: '/api/events', payload: event() });
    expect(first.statusCode).toBe(202);
    expect(first.json()).toEqual({ duplicate: false, seq: 1 });
    const again = await app.inject({ method: 'POST', url: '/api/events', payload: event() });
    expect(again.json()).toEqual({ duplicate: true });

    const ov = (await app.inject({ url: '/api/overview' })).json();
    expect(ov.overview).toMatchObject({ attentionCount: 1, indicator: 'attention' });
    expect(ov.attention[0]).toMatchObject({ key: 'codex:thr_1', status: 'waiting_for_approval' });
    expect(ov.recent).toHaveLength(1);

    const detail = (await app.inject({ url: '/api/sessions/codex%3Athr_1' })).json();
    expect(detail.events[0].seq).toBe(1);

    const dismissed = await app.inject({
      method: 'POST',
      url: '/api/sessions/codex%3Athr_1/dismiss',
    });
    expect(dismissed.json().session.attention).toBeNull();
    expect((await app.inject({ url: '/api/attention' })).json()).toEqual([]);
  });

  it('rejects invalid events', async () => {
    const res = await app.inject({
      method: 'POST',
      url: '/api/events',
      payload: event({ eventType: 'nope' as never }),
    });
    expect(res.statusCode).toBe(400);
  });

  it('accepts real Claude Code hook payloads with an empty 204 response', async () => {
    for (const payload of fixture) {
      const res = await app.inject({ method: 'POST', url: '/hooks/claude-code', payload });
      expect(res.statusCode).toBe(204);
      expect(res.body).toBe('');
    }
    // Garbage must never produce a non-2xx that Claude Code would surface as a hook error.
    expect(
      (await app.inject({ method: 'POST', url: '/hooks/claude-code', payload: { x: 1 } }))
        .statusCode,
    ).toBe(204);
    const [session] = (await app.inject({ url: '/api/sessions' })).json();
    expect(session).toMatchObject({
      agent: 'claude-code',
      project: 'demo',
      status: 'completed',
      eventCount: 5,
    });
  });

  it('passes a valid inbox socket from the Claude hook to the driver (ADR-027)', async () => {
    const calls: string[] = [];
    const a = await buildApp({
      store: new Store(':memory:'),
      config: { deviceToken: TOKEN },
      claudeInbox: {
        noteInbox: (id, path) => void calls.push(`note ${id} ${path}`),
        forgetInbox: (id, path) => void calls.push(`forget ${id} ${path}`),
      },
    });
    // Shaped like Claude's per-user socket directory, which is all the path check accepts.
    const dir = `/tmp/cc-socks-${process.pid}9`;
    const sock = join(dir, '9.sock');
    mkdirSync(dir, { recursive: true });
    const srv = createServer();
    await new Promise((r) => srv.listen(sock, () => r(null)));
    try {
      const post = (payload: unknown, socket: string) =>
        a.inject({
          method: 'POST',
          url: '/hooks/claude-code',
          payload: payload as object,
          headers: { 'x-claude-messaging-socket': socket },
        });
      const [prompt, , , , end] = fixture;
      expect((await post(prompt, sock)).statusCode).toBe(204);
      await post(prompt, '/tmp/elsewhere.sock'); // rejected: not Claude's socket directory
      await post(prompt, ''); // the variable was empty: nothing to note
      expect((await post(end, sock)).body).toBe('');
      const id = '11111111-2222-3333-4444-555555555555';
      expect(calls).toEqual([`note ${id} ${sock}`, `forget ${id} ${sock}`]);
    } finally {
      await new Promise((r) => srv.close(() => r(null)));
      rmSync(dir, { recursive: true, force: true });
      await a.close();
    }
  });

  it('keeps Claude usage limits from the status line for the K10 (ADR-028)', async () => {
    let clock = new Date('2026-12-19T00:00:00.000Z');
    const t0 = clock.getTime() / 1000;
    const a = await buildApp({
      store: new Store(':memory:'),
      config: { deviceToken: TOKEN },
      now: () => clock,
    });
    try {
      const status = (body: unknown, remoteAddress = '127.0.0.1') =>
        a.inject({
          method: 'POST',
          url: '/hooks/claude-code/status',
          payload: body as object,
          remoteAddress,
        });
      const summary = async () => (await a.inject({ url: '/api/device/summary' })).json().lim;
      expect(await summary()).toBeNull();
      expect((await status({ cwd: '/x' })).body).toBe('');
      const res = await status({
        cwd: '/private',
        rate_limits: {
          five_hour: { used_percentage: 48.4, resets_at: t0 + 3600 },
          seven_day: { used_percentage: 31, resets_at: t0 + 86400 },
        },
      });
      expect(res.statusCode).toBe(200);
      expect(res.headers['content-type']).toContain('text/plain');
      expect(res.body).toBe('5h 48% · 7d 31%');
      expect(await summary()).toEqual({ h5: 48, h5r: 3600, d7: 31, d7r: 86400 });
      // Later input without limits keeps the last reading.
      expect((await status({ cwd: '/x' })).body).toBe('5h 48% · 7d 31%');
      expect((await status({ rate_limits: {} }, '10.0.0.5')).statusCode).toBe(403);
      // A window drops once it resets; everything drops after 6 hours without a reading.
      clock = new Date(clock.getTime() + 3600_000);
      expect(await summary()).toEqual({ d7: 31, d7r: 82800 });
      clock = new Date(clock.getTime() + 5 * 3600_000 + 1000);
      expect(await summary()).toBeNull();
    } finally {
      await a.close();
    }
  });

  it('ingests Codex hook payloads (docs-shaped) with an empty 204, loopback only', async () => {
    const { payloads } = JSON.parse(
      readFileSync(
        new URL(
          '../../../packages/integrations/codex/fixtures/hooks-from-docs.json',
          import.meta.url,
        ),
        'utf8',
      ),
    ) as { payloads: unknown[] };
    for (const payload of payloads.slice(0, 6)) {
      const res = await app.inject({
        method: 'POST',
        url: '/hooks/codex',
        payload: payload as object,
      });
      expect(res.statusCode).toBe(204);
      expect(res.body).toBe('');
    }
    expect(
      (await app.inject({ method: 'POST', url: '/hooks/codex', payload: { x: 1 } })).statusCode,
    ).toBe(204);
    const [session] = (await app.inject({ url: '/api/sessions' })).json();
    expect(session).toMatchObject({ agent: 'codex', project: 'demo', status: 'completed' });
    const remote = await app.inject({
      method: 'POST',
      url: '/hooks/codex',
      payload: payloads[0] as object,
      remoteAddress: '192.168.1.50',
      headers: { authorization: `Bearer ${TOKEN}` },
    });
    expect(remote.statusCode).toBe(403);
  });

  it('requires a token for non-local requests and blocks DNS rebinding', async () => {
    const remote = { remoteAddress: '192.168.1.50' };
    expect((await app.inject({ url: '/api/device/summary', ...remote })).statusCode).toBe(401);
    const ok = await app.inject({
      url: '/api/device/summary',
      ...remote,
      headers: { authorization: `Bearer ${TOKEN}`, 'x-device-id': 'k10-1' },
    });
    expect(ok.statusCode).toBe(200);
    expect(ok.json()).toMatchObject({ v: 1, active: 0, indicator: 'idle' });
    expect((await app.inject({ url: '/api/system' })).json().devices[0]).toMatchObject({
      id: 'k10-1',
    });

    expect(
      (await app.inject({ url: '/api/sessions', headers: { host: 'evil.example:7420' } }))
        .statusCode,
    ).toBe(401);
    const hook = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code',
      payload: fixture[0],
      ...remote,
      headers: { authorization: `Bearer ${TOKEN}` },
    });
    expect(hook.statusCode).toBe(403);
  });

  it('answers voice intents and transcripts without touching agent state', async () => {
    await app.inject({ method: 'POST', url: '/api/events', payload: event() });
    const byIntent = await app.inject({
      method: 'POST',
      url: '/api/voice/intent',
      payload: { intent: 'GET_ATTENTION_QUEUE' },
    });
    expect(byIntent.json()).toMatchObject({
      understood: true,
      speech: 'Codex on vibeos wants approval.',
      deviceAction: { type: 'show_attention' },
    });
    const byText = await app.inject({
      method: 'POST',
      url: '/api/voice/intent',
      payload: { text: 'tell codex to approve it' },
    });
    expect(byText.json()).toMatchObject({ supported: false, requiresConfirmation: true });
    expect(store.getSession('codex:thr_1')?.status).toBe('waiting_for_approval');
    const unknown = await app.inject({
      method: 'POST',
      url: '/api/voice/intent',
      payload: { text: 'hmm' },
    });
    expect(unknown.json()).toEqual({ understood: false, speech: "Sorry, I didn't get that." });
    const bad = await app.inject({
      method: 'POST',
      url: '/api/voice/intent',
      payload: { intent: 'APPROVE' },
    });
    expect(bad.statusCode).toBe(400);
    const remote = await app.inject({
      method: 'POST',
      url: '/api/voice/intent',
      payload: { intent: 'GET_AGENT_STATUS' },
      remoteAddress: '192.168.1.50',
    });
    expect(remote.statusCode).toBe(401);
  });

  it('pushes events over WebSocket', async () => {
    await app.listen({ host: '127.0.0.1', port: 0 });
    const { port } = app.server.address() as { port: number };
    const ws = new WebSocket(`ws://127.0.0.1:${port}/ws`);
    const messages: { type: string }[] = [];
    const gotEvent = new Promise<void>((resolve) => {
      ws.on('message', (data) => {
        const msg = JSON.parse(String(data));
        messages.push(msg);
        if (msg.type === 'hello')
          void app.inject({ method: 'POST', url: '/api/events', payload: event({ id: 'ws-1' }) });
        if (msg.type === 'event') resolve();
      });
    });
    await gotEvent;
    ws.close();
    expect(messages.map((m) => m.type)).toEqual(['hello', 'event']);
    expect(messages[1]).toMatchObject({
      event: { id: 'ws-1', seq: 1 },
      session: { key: 'codex:thr_1' },
    });
  });
});

describe('raw capture', () => {
  it('appends raw hook payloads when captureDir is set', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'vibeos-capture-'));
    const s = new Store(':memory:');
    const a = await buildApp({ store: s, config: { deviceToken: TOKEN, captureDir: dir } });
    await a.inject({ method: 'POST', url: '/hooks/claude-code', payload: fixture[0] });
    const lines = readFileSync(join(dir, 'claude-code.jsonl'), 'utf8').trim().split('\n');
    expect(JSON.parse(lines[0]!)).toEqual(fixture[0]);
    await a.close();
    s.close();
  });
});

describe('config', () => {
  it('refuses to bind a LAN interface without a strong token', () => {
    expect(() => loadConfig({ VIBEOS_HOST: '0.0.0.0' })).toThrow(/VIBEOS_DEVICE_TOKEN/);
    expect(() =>
      loadConfig({ VIBEOS_HOST: '0.0.0.0', VIBEOS_DEVICE_TOKEN: 'change-me' }),
    ).toThrow();
    expect(loadConfig({ VIBEOS_HOST: '0.0.0.0', VIBEOS_DEVICE_TOKEN: TOKEN }).host).toBe('0.0.0.0');
    expect(loadConfig({}).host).toBe('127.0.0.1');
  });
});
