import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { buildApp } from '../src/app.ts';
import { loadConfig } from '../src/config.ts';
import { Store } from '../src/db/store.ts';

const TOKEN = 'test-token-0123456789abcdef';
/** Docs-shaped AskUserQuestion PreToolUse payload (not a live capture). */
const askPre = JSON.parse(
  readFileSync(
    new URL(
      '../../../packages/integrations/claude-code/fixtures/ask-user-question.from-docs.json',
      import.meta.url,
    ),
    'utf8',
  ),
) as Record<string, unknown>;
/** The same question as the PermissionRequest the answer hook holds (ADR-042): no tool_use_id. */
const ask: Record<string, unknown> = { ...askPre, hook_event_name: 'PermissionRequest' };
delete ask.tool_use_id;
const KEY = 'claude-code:11111111-2222-3333-4444-555555555555';
const remote = { remoteAddress: '192.168.1.50', headers: { authorization: `Bearer ${TOKEN}` } };

let store: Store;
let app: Awaited<ReturnType<typeof buildApp>>;

async function setup(answerWindowSeconds = 5) {
  store = new Store(':memory:');
  app = await buildApp({ store, config: { deviceToken: TOKEN, answerWindowSeconds } });
}
beforeEach(() => setup());
afterEach(async () => {
  await app.close();
  store.close();
});

/** Fire the hook (held open) and wait until its question is listed. */
async function hold() {
  const hook = app.inject({ method: 'POST', url: '/hooks/claude-code/ask', payload: ask });
  for (let i = 0; i < 100; i++) {
    const list = (await app.inject({ url: '/api/questions' })).json();
    if (list.length) return { hook, id: list[0].id as string };
    await new Promise((r) => setTimeout(r, 5));
  }
  throw new Error('question never opened');
}

describe('agent questions (ADR-015)', () => {
  it('keeps a session with an open question on the device even after dismissal (ADR-034)', async () => {
    await app.close();
    store.close();
    let clock = new Date('2026-12-19T10:00:00Z');
    store = new Store(':memory:');
    app = await buildApp({
      store,
      config: { deviceToken: TOKEN, answerWindowSeconds: 3600 },
      now: () => clock,
    });
    const { hook } = await hold();
    await app.inject({ method: 'POST', url: `/api/sessions/${encodeURIComponent(KEY)}/dismiss` });
    clock = new Date(clock.getTime() + 20 * 60_000);
    const summary = (await app.inject({ url: '/api/device/summary', ...remote })).json();
    expect(summary.sessions.map((s: { k: string }) => s.k)).toEqual([KEY]);
    expect(summary.sessions[0]).toMatchObject({ att: null });
    expect(summary.sessions[0].q).toBeTruthy();
    await app.inject({ method: 'POST', url: `/api/questions/${summary.sessions[0].q}/release` });
    await hook;
  });

  it('answers AskUserQuestion from the device with the documented hook body', async () => {
    const { hook, id } = await hold();

    const summary = (await app.inject({ url: '/api/device/summary', ...remote })).json();
    expect(summary.questions).toBe(1);
    expect(summary.sessions[0]).toMatchObject({ k: KEY, att: 'input', q: id });
    // Seconds left to answer, so the K10 can show it on Home.
    expect(summary.sessions[0].qe).toBeGreaterThan(0);
    expect(summary.sessions[0].qe).toBeLessThanOrEqual(5); // setup() default window

    const view = (await app.inject({ url: `/api/questions/${id}`, ...remote })).json();
    expect(view).toMatchObject({ sessionKey: KEY, project: 'demo' });
    expect(view.questions[0].options.map((o: { label: string }) => o.label)).toEqual([
      'React',
      'Vue',
    ]);

    const bad = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: { answers: [{ option: 5 }, { option: 0 }] },
      ...remote,
    });
    expect(bad.statusCode).toBe(400);

    const body = { answers: [{ option: 1 }, { options: [0, 1] }], source: 'k10' };
    const ok = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: body,
      ...remote,
    });
    expect(ok.json()).toEqual({ status: 'answered', duplicate: false });

    const res = await hook;
    expect(res.statusCode).toBe(200);
    expect(res.json()).toMatchObject({
      hookSpecificOutput: {
        hookEventName: 'PermissionRequest',
        decision: {
          behavior: 'allow',
          updatedInput: { answers: { 'Which framework?': 'Vue', 'Which extras?': 'Tests, Lint' } },
        },
      },
    });

    // Idempotent resend (e.g. K10 retry) vs a conflicting late answer.
    const again = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: body,
      ...remote,
    });
    expect(again.json()).toEqual({ status: 'answered', duplicate: true });
    const other = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: { answers: [{ option: 0 }, { option: 0 }] },
    });
    expect(other.statusCode).toBe(409);

    // Audit event without the answer text.
    const events = (await app.inject({ url: `/api/events?session=${KEY}` })).json();
    const audit = events.find((e: { id: string }) => e.id.startsWith('vibeos:question:'));
    expect(audit.payload).toEqual({
      kind: 'question.answered',
      summary: 'Answered from k10',
      source: 'k10',
    });
    expect(JSON.stringify(events)).not.toContain('Vue');
    expect((await app.inject({ url: '/api/questions' })).json()).toEqual([]);
  });

  it('accepts free text from the dashboard', async () => {
    const { hook, id } = await hold();
    await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: { answers: [{ text: 'Svelte' }, { option: 1 }] },
    });
    expect((await hook).json().hookSpecificOutput.decision.updatedInput.answers).toEqual({
      'Which framework?': 'Svelte',
      'Which extras?': 'Lint',
    });
  });

  it('never holds a PreToolUse from an older install: the dialog waits for it (ADR-042)', async () => {
    const res = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/ask',
      payload: askPre,
    });
    expect(res.statusCode).toBe(204);
    expect(res.body).toBe('');
    expect((await app.inject({ url: '/api/questions' })).json()).toEqual([]);
    // Still ingested as input attention.
    expect((await app.inject({ url: `/api/sessions/${KEY}` })).json().session.attention.kind).toBe(
      'input',
    );
  });

  it("lets go when Claude's own dialog answered first, or the turn ended (ADR-042)", async () => {
    const { hook, id } = await hold();
    const post = {
      session_id: ask.session_id,
      cwd: ask.cwd,
      hook_event_name: 'PostToolUse',
      tool_name: 'AskUserQuestion',
      tool_use_id: 'toolu_01AskFromDocs000000000000',
      tool_input: { ...(ask.tool_input as object), answers: { 'Which framework?': 'React' } },
      tool_response: {},
    };
    const seen = await app.inject({ method: 'POST', url: '/hooks/claude-code', payload: post });
    expect(seen.statusCode).toBe(204);
    const res = await hook;
    expect(res.statusCode).toBe(204);
    expect(res.body).toBe('');
    const late = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: { answers: [{ option: 0 }, { option: 0 }] },
    });
    expect(late.statusCode).toBe(409);

    const again = await hold();
    const stop = { session_id: ask.session_id, cwd: ask.cwd, hook_event_name: 'Stop' };
    await app.inject({ method: 'POST', url: '/hooks/claude-code', payload: stop });
    expect((await again.hook).statusCode).toBe(204);
  });

  it('releases to the terminal with an empty 204 (no decision)', async () => {
    const { hook, id } = await hold();
    const rel = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/release`,
      ...remote,
    });
    expect(rel.json()).toEqual({ status: 'released' });
    const res = await hook;
    expect(res.statusCode).toBe(204);
    expect(res.body).toBe('');
    const late = await app.inject({
      method: 'POST',
      url: `/api/questions/${id}/answer`,
      payload: { answers: [{ option: 0 }, { option: 0 }] },
    });
    expect(late.statusCode).toBe(409);
    expect(
      (await app.inject({ method: 'POST', url: `/api/questions/${id}/release` })).statusCode,
    ).toBe(409);
    expect(
      (await app.inject({ method: 'POST', url: '/api/questions/q_nope/release' })).statusCode,
    ).toBe(404);
  });

  it('falls back to 204 when the window expires, and on shutdown', async () => {
    await app.close();
    store.close();
    await setup(0.05);
    const { hook } = await hold();
    expect((await hook).statusCode).toBe(204);
    expect((await app.inject({ url: '/api/questions' })).json()).toEqual([]);

    await app.close();
    store.close();
    await setup(60);
    const held = await hold();
    await app.close();
    expect((await held.hook).statusCode).toBe(204);
    await setup(); // afterEach closes this one
  });

  it('never holds when disabled, for other tools, or for non-loopback callers', async () => {
    await app.close();
    store.close();
    await setup(0);
    const off = await app.inject({ method: 'POST', url: '/hooks/claude-code/ask', payload: ask });
    expect(off.statusCode).toBe(204);
    // Still ingested as input attention.
    expect((await app.inject({ url: `/api/sessions/${KEY}` })).json().session.attention.kind).toBe(
      'input',
    );

    const bash = { ...ask, tool_name: 'Bash', tool_input: { command: 'ls' } };
    const other = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/ask',
      payload: bash,
    });
    expect(other.statusCode).toBe(204);
    expect(other.body).toBe('');

    const lan = await app.inject({
      method: 'POST',
      url: '/hooks/claude-code/ask',
      payload: ask,
      ...remote,
    });
    expect(lan.statusCode).toBe(403);
  });

  it('requires the token for question APIs from the LAN', async () => {
    const lan = { remoteAddress: '192.168.1.50' };
    expect((await app.inject({ url: '/api/questions', ...lan })).statusCode).toBe(401);
    expect(
      (
        await app.inject({
          method: 'POST',
          url: '/api/questions/q_x/answer',
          payload: { answers: [{ option: 0 }] },
          ...lan,
        })
      ).statusCode,
    ).toBe(401);
  });
});

describe('answer window config', () => {
  it('defaults to 60 s, clamps to 280 s, rejects garbage', () => {
    expect(loadConfig({}).answerWindowSeconds).toBe(60);
    expect(loadConfig({ VIBEOS_ANSWER_WINDOW_SECONDS: '0' }).answerWindowSeconds).toBe(0);
    expect(loadConfig({ VIBEOS_ANSWER_WINDOW_SECONDS: '999' }).answerWindowSeconds).toBe(280);
    expect(() => loadConfig({ VIBEOS_ANSWER_WINDOW_SECONDS: 'x' })).toThrow();
  });
});
