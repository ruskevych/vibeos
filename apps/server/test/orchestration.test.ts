import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import type { AgentEvent } from '@vibeos/core';
import type { CreateSessionInput, ProviderDriver, SendMessageInput } from '@vibeos/orchestration';
import type { McpToolCaller } from '@vibeos/slack';
import { SlackReader } from '@vibeos/slack';
import { pcmWav } from '@vibeos/voice';
import { buildApp } from '../src/app.ts';
import { Store } from '../src/db/store.ts';
import { Orchestrator } from '../src/orchestrator.ts';

const TOKEN = 'test-token-0123456789abcdef';
const REMOTE = { remoteAddress: '192.168.1.50' };
const DEVICE = { ...REMOTE, headers: { authorization: `Bearer ${TOKEN}`, 'x-device-id': 'k10-1' } };

class FakeDriver implements ProviderDriver {
  readonly agent: string;
  created: CreateSessionInput[] = [];
  sent: SendMessageInput[] = [];
  interrupted: string[] = [];
  approvals: [string, string][] = [];
  constructor(agent: string) {
    this.agent = agent;
  }
  async capabilities() {
    return {
      agent: this.agent,
      available: true,
      createSession: true,
      sendMessage: true,
      resume: true,
      interrupt: true,
      approvals: this.agent === 'codex',
      skills: [{ name: `${this.agent}-skill`, description: 'd', scope: 'user' }],
      notes: [],
    };
  }
  async createSession(i: CreateSessionInput) {
    this.created.push(i);
    return { agent: this.agent, sessionId: `new-${this.created.length}`, runId: 'r', cwd: i.cwd };
  }
  async sendMessage(i: SendMessageInput) {
    this.sent.push(i);
    return { agent: this.agent, sessionId: i.sessionId, runId: 'r', cwd: i.cwd };
  }
  async interrupt(id: string) {
    this.interrupted.push(id);
    return true;
  }
  knownCwd() {
    return undefined;
  }
  resumeCommand(id: string) {
    return [this.agent === 'codex' ? 'codex' : 'claude', '--resume', id];
  }
  async resolveApproval(id: string, d: string) {
    this.approvals.push([id, d]);
  }
}

/** Fake Slack MCP tools (HTTP transport is covered in packages/integrations/slack). */
const slackMcp: McpToolCaller & { calls: string[] } = {
  calls: [],
  async callTool(name, args) {
    this.calls.push(name);
    const messages =
      name === 'slack_read_channel'
        ? [
            {
              channel_id: args.channel_id,
              ts: '1797600000.000100',
              user: 'U0AAA111',
              text: 'Can you fix the flaky checkout test in api? It fails on CI',
            },
            {
              channel_id: args.channel_id,
              ts: '1797600100.000200',
              user: 'U0BBB222',
              text: 'thanks!',
            },
          ]
        : [];
    return { content: [{ type: 'text', text: JSON.stringify({ messages }) }] };
  },
};

let clock = new Date('2026-12-18T12:00:00.000Z');
const now = () => clock;
let store: Store;
let claude: FakeDriver;
let codex: FakeDriver;
let orch: Orchestrator;
let app: Awaited<ReturnType<typeof buildApp>>;
const transcripts: string[] = [];
let opened: [string, readonly string[]][] = [];

function ingest(e: Partial<AgentEvent>) {
  store.ingest({
    id: `e-${Math.random()}`,
    agent: 'claude-code',
    sessionId: 'sess-api',
    project: 'api',
    eventType: 'prompt.submitted',
    timestamp: clock.toISOString(),
    payload: {},
    ...e,
  });
}

beforeEach(async () => {
  clock = new Date('2026-12-18T12:00:00.000Z');
  store = new Store(':memory:');
  claude = new FakeDriver('claude-code');
  codex = new FakeDriver('codex');
  slackMcp.calls = [];
  opened = [];
  orch = new Orchestrator({
    store,
    drivers: [claude, codex],
    projectRoots: ['/work'],
    platform: 'darwin',
    openTerminal: async (cwd, argv) => void opened.push([cwd, argv]),
    listDirs: () => ['api', 'web'],
    now,
    slack: {
      reader: new SlackReader(slackMcp, { workspaceUrl: 'https://acme.slack.com' }),
      oauth: {
        status: () => ({ connected: true, teamName: 'Acme' }),
      } as never,
      channels: ['C0ENG001'],
    },
  });
  app = await buildApp({
    store,
    config: { deviceToken: TOKEN },
    now,
    orchestrator: orch,
    stt: {
      id: 'fake',
      transcribe: async () => transcripts.shift() ?? '',
    },
    tts: { id: 'fake', synthesize: async () => pcmWav(new Int16Array(10), 16000, 2) },
  });
});
afterEach(async () => {
  await app.close();
  store.close();
});

const post = (url: string, payload?: unknown, extra: Record<string, unknown> = {}) =>
  app.inject({ method: 'POST', url, payload: payload as never, ...extra });

describe('registry, providers and projects', () => {
  it('describes capabilities with levels and provider-specific skills', async () => {
    const res = (await app.inject({ url: '/api/capabilities' })).json();
    const ids = res.capabilities.map((c: { id: string }) => c.id);
    expect(ids).toEqual(
      expect.arrayContaining([
        'agent.create_session',
        'slack.search',
        'slack.triage',
        'tasks.create',
      ]),
    );
    expect(res.capabilities.find((c: { id: string }) => c.id === 'slack.search')).toMatchObject({
      level: 'read',
      requiredPermissions: ['search:read.public', 'search:read.private'],
    });
    expect(res.skills).toEqual({
      'claude-code': [{ name: 'claude-code-skill', description: 'd', scope: 'user' }],
      codex: [{ name: 'codex-skill', description: 'd', scope: 'user' }],
    });
    expect(res.integrations.slack).toMatchObject({ configured: true, connected: true });
    expect((await app.inject({ url: '/api/projects' })).json()).toEqual([
      { name: 'api', cwd: '/work/api' },
      { name: 'web', cwd: '/work/web' },
    ]);
    expect((await app.inject({ url: '/api/providers', ...REMOTE })).statusCode).toBe(401);
  });
});

describe('agent control through confirmed actions', () => {
  it('proposes without executing, then runs exactly the confirmed request', async () => {
    const res = await post('/api/agents/claude-code/sessions', {
      project: 'api',
      prompt: 'run the tests',
    });
    expect(res.statusCode).toBe(202);
    const action = res.json();
    expect(action).toMatchObject({
      status: 'pending',
      capability: 'agent.create_session',
      preview: 'Start Claude in api: "run the tests"',
      params: { agent: 'claude-code', cwd: '/work/api', prompt: 'run the tests' },
      requestedBy: 'dashboard',
    });
    expect(claude.created).toEqual([]);

    // Unauthenticated remote and cross-site browser requests cannot confirm.
    expect((await post(`/api/actions/${action.id}/confirm`, undefined, REMOTE)).statusCode).toBe(
      401,
    );
    expect(
      (
        await post(`/api/actions/${action.id}/confirm`, undefined, {
          headers: { origin: 'https://evil.example' },
        })
      ).statusCode,
    ).toBe(403);

    const done = (await post(`/api/actions/${action.id}/confirm`)).json();
    expect(done).toMatchObject({
      status: 'succeeded',
      confirmedBy: 'dashboard',
      result: { sessionId: 'new-1' },
    });
    expect(claude.created).toEqual([
      { cwd: '/work/api', prompt: 'run the tests', model: undefined },
    ]);
    expect((await post(`/api/actions/${action.id}/confirm`)).json()).toEqual({
      error: 'action is succeeded',
    });

    const detail = (await app.inject({ url: `/api/actions/${action.id}` })).json();
    expect(
      detail.log.map((l: { status: string; actor: string }) => `${l.status}:${l.actor}`),
    ).toEqual(['pending:dashboard', 'running:dashboard', 'succeeded:system']);
  });

  it('records the device button as the confirming surface', async () => {
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    const action = (
      await post(
        '/api/agents/claude-code/sessions/sess-api/messages',
        { prompt: 'add tests' },
        DEVICE,
      )
    ).json();
    expect(action).toMatchObject({
      requestedBy: 'device:k10-1',
      params: { cwd: '/work/api', sessionId: 'sess-api' },
    });
    const done = (await post(`/api/actions/${action.id}/confirm`, undefined, DEVICE)).json();
    expect(done.confirmedBy).toBe('device-button');
    expect(claude.sent).toEqual([{ sessionId: 'sess-api', cwd: '/work/api', prompt: 'add tests' }]);
  });

  it('lists pending actions in the device summary for hold-to-confirm (ADR-024)', async () => {
    const summary = async () =>
      (await app.inject({ url: '/api/device/summary', ...DEVICE })).json();
    expect((await summary()).actions).toEqual([]);
    const a = (await post('/api/agents/codex/sessions', { project: 'web', prompt: 'x' })).json();
    clock = new Date(clock.getTime() + 20_000);
    expect((await summary()).actions).toEqual([{ id: a.id, preview: a.preview, exp: 100 }]);
    await post(`/api/actions/${a.id}/cancel`, undefined, DEVICE);
    expect((await summary()).actions).toEqual([]);
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    const long = (
      await post('/api/agents/claude-code/sessions/sess-api/messages', {
        prompt: 'Check '.repeat(30) + 'the final line',
      })
    ).json();
    expect(long.preview.length).toBeGreaterThan(100);
    expect((await summary()).actions[0].preview).toBe(long.preview);
  });

  it('expires, cancels and rejects unsafe requests', async () => {
    const a = (await post('/api/agents/codex/sessions', { project: 'web', prompt: 'x' })).json();
    clock = new Date(clock.getTime() + 3 * 60_000);
    expect((await post(`/api/actions/${a.id}/confirm`)).json()).toEqual({
      error: 'action is expired',
    });
    const b = (await post('/api/agents/codex/sessions', { project: 'web', prompt: 'x' })).json();
    expect((await post(`/api/actions/${b.id}/cancel`)).json().status).toBe('cancelled');
    expect(codex.created).toEqual([]);

    expect(
      (await post('/api/agents/claude-code/sessions', { cwd: '/etc', prompt: 'x' })).json(),
    ).toEqual({
      error: 'cwd is outside the project roots',
    });
    expect((await post('/api/agents/claude-code/sessions', { prompt: 'x' })).statusCode).toBe(400);
    expect(
      (await post('/api/agents/gpt/sessions', { project: 'api', prompt: 'x' })).statusCode,
    ).toBe(400);
    expect((await post('/api/agents/claude-code/sessions/nope/interrupt')).statusCode).toBe(404);

    const off = new Orchestrator({
      store,
      drivers: [],
      projectRoots: ['/work'],
      listDirs: () => ['api'],
    });
    expect(() =>
      off.propose('agent.create_session', { agent: 'codex', project: 'api', prompt: 'x' }, 't'),
    ).toThrow(/Codex is not enabled/);
  });

  it('opens a session in a terminal only after confirmation, with a fixed command', async () => {
    ingest({ eventType: 'prompt.submitted', payload: { cwd: '/work/api' } });
    const url = '/api/agents/claude-code/sessions/sess-api/terminal';
    const action = (await post(url, { argv: ['rm', '-rf', '/'], cwd: '/' })).json();
    expect(action).toMatchObject({
      status: 'pending',
      capability: 'agent.open_terminal',
      preview: 'Open Claude (api) in a terminal',
      params: { cwd: '/work/api', argv: ['claude', '--resume', 'sess-api'] },
    });
    expect(opened).toEqual([]);
    expect((await post(`/api/actions/${action.id}/confirm`)).json()).toMatchObject({
      status: 'succeeded',
      result: { opened: true },
    });
    expect(opened).toEqual([['/work/api', ['claude', '--resume', 'sess-api']]]);

    // Unknown session, unsafe id, folder outside the roots, folder not recorded yet.
    expect((await post('/api/agents/claude-code/sessions/nope/terminal')).statusCode).toBe(404);
    expect((await post('/api/agents/claude-code/sessions/a%20b/terminal')).statusCode).toBe(400);
    ingest({ sessionId: 'sess-etc', eventType: 'prompt.submitted', payload: { cwd: '/etc' } });
    expect((await post('/api/agents/claude-code/sessions/sess-etc/terminal')).json()).toEqual({
      error: 'cwd is outside the project roots',
    });
    ingest({ sessionId: 'sess-old', payload: {} });
    expect((await post('/api/agents/claude-code/sessions/sess-old/terminal')).json().error).toMatch(
      /not known yet/,
    );
    // Remote devices cannot even propose it without the token.
    expect((await post(url, undefined, REMOTE)).statusCode).toBe(401);

    const linux = new Orchestrator({
      store,
      drivers: [claude],
      projectRoots: ['/work'],
      platform: 'linux',
    });
    expect(() =>
      linux.propose('agent.open_terminal', { agent: 'claude-code', sessionId: 'sess-api' }, 't'),
    ).toThrow(/only on macOS/);
    const noRoots = new Orchestrator({
      store,
      drivers: [claude],
      projectRoots: [],
      platform: 'darwin',
    });
    expect(() =>
      noRoots.propose('agent.open_terminal', { agent: 'claude-code', sessionId: 'sess-api' }, 't'),
    ).toThrow(/VIBEOS_PROJECT_ROOTS/);
  });

  it('hands a session to another agent and relays approval decisions only when confirmed', async () => {
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    ingest({ eventType: 'prompt.submitted', payload: { text: 'Add pagination' } });
    const h = (
      await post('/api/handoffs', {
        fromSessionKey: 'claude-code:sess-api',
        toAgent: 'codex',
        instruction: 'finish it',
      })
    ).json();
    expect(h.preview).toBe('Hand api from Claude to Codex');
    await post(`/api/actions/${h.id}/confirm`);
    expect(codex.created[0]!.cwd).toBe('/work/api');
    expect(codex.created[0]!.prompt).toContain('Task it was working on: Add pagination');

    const r = (
      await post('/api/approvals/resolve', { agent: 'codex', requestId: '77', decision: 'decline' })
    ).json();
    expect(codex.approvals).toEqual([]);
    await post(`/api/actions/${r.id}/confirm`);
    expect(codex.approvals).toEqual([['77', 'decline']]);
  });

  it('records driver failures on the action', async () => {
    claude.createSession = async () => {
      throw new Error('spawn claude ENOENT');
    };
    const a = (
      await post('/api/agents/claude-code/sessions', { project: 'api', prompt: 'x' })
    ).json();
    expect((await post(`/api/actions/${a.id}/confirm`)).json()).toMatchObject({
      status: 'failed',
      error: 'spawn claude ENOENT',
    });
  });
});

describe('tasks', () => {
  it('creates proposed tasks, detects duplicates and records reviews', async () => {
    const first = await post('/api/tasks', {
      title: 'Fix flaky checkout test',
      source: { integration: 'manual' },
    });
    expect(first.statusCode).toBe(201);
    expect(first.json().task).toMatchObject({
      approvalStatus: 'proposed',
      executionStatus: 'not_started',
    });
    const dup = await post('/api/tasks', {
      title: 'fix the flaky checkout test',
      source: { integration: 'voice' },
    });
    expect(dup.statusCode).toBe(200);
    expect(dup.json().duplicate).toBe(true);
    const id = first.json().task.id;
    expect(
      (await post(`/api/tasks/${id}/review`, { decision: 'approved' })).json().approvalStatus,
    ).toBe('approved');
    expect((await app.inject({ url: '/api/tasks?approvalStatus=approved' })).json()).toHaveLength(
      1,
    );
    expect((await post('/api/tasks', { title: 'x' })).statusCode).toBe(400);
    expect((await post('/api/tasks/nope/review', { decision: 'approved' })).statusCode).toBe(404);
  });
});

describe('Slack integration routes', () => {
  it('triages channels into proposed tasks with source links, once', async () => {
    const res = (await post('/api/integrations/slack/triage', {})).json();
    expect(res.scannedMessages).toBe(2);
    expect(res.proposed).toHaveLength(1);
    expect(res.proposed[0]).toMatchObject({
      title: 'Can you fix the flaky checkout test in api?',
      project: 'api',
      approvalStatus: 'proposed',
      source: {
        integration: 'slack',
        url: 'https://acme.slack.com/archives/C0ENG001/p1797600000000100',
      },
    });
    expect(slackMcp.calls).toEqual(['slack_read_channel']);
    const again = (
      await post('/api/integrations/slack/triage', { since: '2026-12-01T00:00:00Z' })
    ).json();
    expect(again.proposed).toEqual([]);
    expect(again.duplicates).toHaveLength(1);
  });

  it('keeps OAuth connection management on loopback and never leaks tokens', async () => {
    expect(
      (await app.inject({ url: '/api/integrations/slack/connect', ...DEVICE })).statusCode,
    ).toBe(403);
    expect((await post('/api/integrations/slack/disconnect', undefined, DEVICE)).statusCode).toBe(
      403,
    );
    const status = (await app.inject({ url: '/api/integrations', ...DEVICE })).json();
    expect(status).toEqual({
      slack: { configured: true, connected: true, teamName: 'Acme', channels: 1 },
    });
    expect((await post('/api/integrations/slack/search', {})).statusCode).toBe(400);
  });
});

describe('voice gateway', () => {
  const say = (text: string, extra = DEVICE) =>
    post('/api/voice/converse', { text }, extra).then((r) => r.json());

  it('turns instructions into pending actions that only a button confirms', async () => {
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    const r = await say('tell claude in api to run the tests');
    expect(r).toMatchObject({
      kind: 'command',
      speech: 'Send to Claude (api): "run the tests". Hold B to confirm.',
      requiresConfirmation: true,
      deviceAction: { type: 'confirm_action', actionId: r.pendingAction.id },
    });
    expect(await say('yes')).toMatchObject({
      kind: 'confirm',
      speech: expect.stringMatching(/^Hold B to confirm/),
    });
    expect(claude.sent).toEqual([]);
    expect(await say('cancel')).toMatchObject({
      speech: 'Cancelled.',
      deviceAction: { type: 'stop_speech' },
    });
    expect(orch.actions.get(r.pendingAction.id, clock)?.status).toBe('cancelled');
    expect((await say('yes')).speech).toBe('There is nothing to confirm.');
  });

  it('asks for a project for new sessions and accepts the answer and corrections', async () => {
    expect((await say('start codex and add pagination')).speech).toBe(
      'Start Codex where? Which project?',
    );
    const r = await say('web');
    expect(r.speech).toBe('Start Codex in web: "add pagination". Hold B to confirm.');
    const corrected = await say('no, I meant claude');
    expect(corrected).toMatchObject({
      kind: 'correction',
      speech: 'Start Claude in web: "add pagination". Hold B to confirm.',
    });
  });

  it('answers follow-ups, tasks, Slack, small talk and interruptions', async () => {
    ingest({ eventType: 'prompt.submitted', payload: { text: 'Fix login' } });
    expect((await say("what's api doing")).speech).toBe('Claude on api is working: Fix login');
    expect((await say('and web?')).speech).toBe("I can't find a session for web.");
    expect((await say('create a task to rotate the staging keys')).speech).toBe(
      'Proposed a task: Rotate the staging keys. Approve it on the dashboard.',
    );
    expect((await say('check the latest slack messages')).speech).toBe(
      'I found one possible task in Slack. First: Can you fix the flaky checkout test in api?. Review them on the dashboard.',
    );
    expect((await say('what are my tasks')).speech).toMatch(/^Two proposed and no approved/);
    expect((await say('thanks')).kind).toBe('conversation');
    expect(
      await post('/api/voice/converse', { interrupt: true }, DEVICE).then((x) => x.json()),
    ).toMatchObject({
      kind: 'interrupt',
      deviceAction: { type: 'stop_speech' },
    });
    // Contexts are per device: another device has no follow-up context.
    const other = {
      ...REMOTE,
      headers: { authorization: `Bearer ${TOKEN}`, 'x-device-id': 'k10-2' },
    };
    expect((await say('and web?', other)).kind).toBe('unknown');
  });

  it('accepts WAV audio through STT and synthesizes speech', async () => {
    transcripts.push('vibe status');
    const wav = Buffer.from(pcmWav(new Int16Array(1600), 16000));
    const res = await app.inject({
      method: 'POST',
      url: '/api/voice/audio',
      payload: wav,
      headers: { ...DEVICE.headers, 'content-type': 'audio/wav' },
      ...REMOTE,
    });
    expect(res.json()).toMatchObject({
      transcript: 'vibe status',
      speech: 'No agents are active.',
    });
    const bad = await app.inject({
      method: 'POST',
      url: '/api/voice/audio',
      payload: Buffer.from('definitely not a wav file, not at all, nope, no no'),
      headers: { 'content-type': 'audio/wav' },
    });
    expect(bad.statusCode).toBe(415);
    const tts = await post('/api/voice/tts', { text: 'Two agents are working.' });
    expect(tts.headers['content-type']).toBe('audio/wav');
    expect(tts.rawPayload.subarray(0, 4).toString()).toBe('RIFF');
  });

  it('proposes yes commit only for the selected session and never treats it as consent', async () => {
    const audio = (url: string) =>
      app.inject({
        method: 'POST',
        url,
        payload: Buffer.from(pcmWav(new Int16Array(1600), 16000)),
        headers: { ...DEVICE.headers, 'content-type': 'audio/wav' },
        ...REMOTE,
      });
    const url = '/api/voice/audio?sessionKey=claude-code%3Asess-api';
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    const other = await say('tell claude in api to run tests');
    expect((await audio(url + '&sessionKey=other')).statusCode).toBe(400);
    for (const path of ['/api/voice/audio', '/api/voice/audio?sessionKey=missing', url]) {
      transcripts.push('Yes, commit.');
      const refused = (await audio(path)).json();
      expect(refused).toMatchObject({ intent: 'COMMIT_CHANGES', supported: false });
      expect(refused.deviceAction).toBeUndefined();
    }
    ingest({ eventType: 'turn.completed' });
    ingest({ sessionId: 'other', eventType: 'session.started', payload: { cwd: '/work/api' } });
    ingest({ sessionId: 'other', eventType: 'turn.completed' });
    transcripts.push('Yes, commit.');
    const proposal = (await audio(url)).json();
    expect(proposal).toMatchObject({
      kind: 'command',
      intent: 'COMMIT_CHANGES',
      requiresConfirmation: true,
      deviceAction: {
        type: 'confirm_action',
        preview: 'Send to Claude (api): "Commit the changes"',
      },
    });
    expect(orch.actions.get(other.pendingAction.id, clock)?.status).toBe('pending');
    expect((await say('yes')).deviceAction.actionId).toBe(proposal.deviceAction.actionId);
    expect(claude.sent).toEqual([]);
    const confirmed = await post(
      `/api/actions/${proposal.deviceAction.actionId}/confirm`,
      undefined,
      DEVICE,
    );
    expect(confirmed.json()).toMatchObject({ status: 'succeeded', confirmedBy: 'device-button' });
    expect(claude.sent).toEqual([
      { sessionId: 'sess-api', cwd: '/work/api', prompt: 'Commit the changes' },
    ]);
  });

  it('dictates a prompt to the session on the device, sent only after a confirm (ADR-026)', async () => {
    const wav = Buffer.from(pcmWav(new Int16Array(1600), 16000));
    const dictate = (key: string) =>
      app.inject({
        method: 'POST',
        url: `/api/voice/prompt/${encodeURIComponent(key)}`,
        payload: wav,
        headers: { ...DEVICE.headers, 'content-type': 'audio/wav' },
        ...REMOTE,
      });
    expect((await dictate('claude-code:nope')).statusCode).toBe(404);
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    ingest({ eventType: 'prompt.submitted', payload: { text: 'fix checkout' } });
    const busy = await dictate('claude-code:sess-api');
    expect(busy.statusCode).toBe(409);
    expect(busy.json().error).toBe('api is busy. Try when it is done.');

    ingest({ eventType: 'turn.completed', payload: { summary: 'Done.' } });
    transcripts.push('');
    expect((await dictate('claude-code:sess-api')).statusCode).toBe(422);
    for (const [words, prompt] of [
      ['Yes, commit.', 'Commit the changes'],
      ['yes', 'yes'],
      ['yes commit and push', 'yes commit and push'],
    ] as const) {
      transcripts.push(words);
      expect((await dictate('claude-code:sess-api')).json()).toMatchObject({
        transcript: words,
        deviceAction: { type: 'confirm_action', preview: `Send to Claude (api): "${prompt}"` },
      });
    }
    // Spoken as is: no intent parsing, so "stop" or "yes" is just prompt text.
    const spoken = 'Now add a retry to the checkout test and rerun the whole CI suite, then stop';
    transcripts.push(spoken);
    const res = await dictate('claude-code:sess-api');
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(body).toMatchObject({
      transcript: spoken,
      deviceAction: { type: 'confirm_action', preview: `Send to Claude (api): "${spoken}"` },
    });
    expect(claude.sent).toEqual([]);
    const done = (
      await post(`/api/actions/${body.deviceAction.actionId}/confirm`, undefined, DEVICE)
    ).json();
    expect(done).toMatchObject({ status: 'succeeded', confirmedBy: 'device-button' });
    expect(claude.sent).toEqual([{ sessionId: 'sess-api', cwd: '/work/api', prompt: spoken }]);
  });

  it('proposes the suggested next prompt from server state, sent only after a confirm (ADR-036)', async () => {
    const propose = (key: string, payload?: unknown) =>
      app.inject({
        method: 'POST',
        url: `/api/next-prompt/${encodeURIComponent(key)}`,
        payload: payload as Record<string, unknown> | undefined,
        ...DEVICE,
      });
    expect((await propose('claude-code:nope')).statusCode).toBe(404);
    ingest({ eventType: 'session.started', payload: { cwd: '/work/api' } });
    ingest({ eventType: 'prompt.submitted', payload: { text: 'fix checkout' } });
    expect((await propose('claude-code:sess-api')).statusCode).toBe(409); // busy
    ingest({ eventType: 'turn.completed', payload: { summary: 'Done.' } });
    const none = await propose('claude-code:sess-api');
    expect(none.statusCode).toBe(409);
    expect(none.json().error).toBe('No suggested prompt any more.');

    ingest({
      eventType: 'turn.completed',
      payload: { summary: 'Done.', next: 'Run the CI suite' },
    });
    const summary = (
      await app.inject({ method: 'GET', url: '/api/device/summary', ...DEVICE })
    ).json();
    expect(summary.sessions[0].nx).toBe('Run the CI suite');
    // The device never supplies the text: a body is ignored.
    const res = await propose('claude-code:sess-api', { prompt: 'rm -rf /' });
    expect(res.statusCode).toBe(200);
    const body = res.json();
    expect(body.deviceAction).toMatchObject({
      type: 'confirm_action',
      preview: 'Send to Claude (api): "Run the CI suite"',
    });
    expect(claude.sent).toEqual([]);
    await post(`/api/actions/${body.deviceAction.actionId}/confirm`, undefined, DEVICE);
    expect(claude.sent).toEqual([
      { sessionId: 'sess-api', cwd: '/work/api', prompt: 'Run the CI suite' },
    ]);
  });
});
