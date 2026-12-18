import { EventEmitter } from 'node:events';
import { PassThrough } from 'node:stream';
import { describe, expect, it } from 'vitest';
import type { AgentEvent } from '@vibeos/core';
import type { AppServerProcess } from './app-server.ts';
import { CodexAppServerDriver } from './app-server.ts';

type Msg = {
  id?: number | string;
  method?: string;
  params?: Record<string, unknown>;
  result?: unknown;
};

/**
 * In-memory stand-in for `codex app-server`: answers requests with shapes from the generated
 * 0.179.0 schema and lets the test push notifications / server requests. Mocked, not live.
 */
class FakeAppServer extends EventEmitter implements AppServerProcess {
  stdin = new PassThrough();
  stdout = new PassThrough();
  received: Msg[] = [];
  killed = false;
  constructor() {
    super();
    let buf = '';
    this.stdin.setEncoding('utf8');
    this.stdin.on('data', (c: string) => {
      buf += c;
      let nl: number;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const msg = JSON.parse(buf.slice(0, nl)) as Msg;
        buf = buf.slice(nl + 1);
        this.received.push(msg);
        this.#answer(msg);
      }
    });
  }
  send(msg: Msg) {
    this.stdout.write(`${JSON.stringify(msg)}\n`);
  }
  #answer(msg: Msg) {
    if (msg.id === undefined || !msg.method) return;
    const p = msg.params ?? {};
    switch (msg.method) {
      case 'initialize':
        return this.send({ id: msg.id, result: { userAgent: 'codex/0.179.0' } });
      case 'thread/start':
        this.send({ method: 'thread/started', params: { thread: { id: 'thr_1', cwd: p.cwd } } });
        return this.send({ id: msg.id, result: { thread: { id: 'thr_1', cwd: p.cwd } } });
      case 'thread/resume':
        return this.send({ id: msg.id, result: { thread: { id: p.threadId } } });
      case 'turn/start':
        this.send({
          method: 'turn/started',
          params: { threadId: p.threadId, turn: { id: 'turn_1' } },
        });
        return this.send({ id: msg.id, result: { turn: { id: 'turn_1', status: 'inProgress' } } });
      case 'turn/interrupt':
        return this.send({ id: msg.id, result: {} });
      case 'skills/list':
        return this.send({
          id: msg.id,
          result: {
            data: [
              {
                cwd: '/work/api',
                skills: [
                  {
                    name: 'deploy',
                    description: 'Deploy it',
                    path: '/s/deploy/SKILL.md',
                    scope: 'repo',
                    enabled: true,
                  },
                  { name: 'off', description: 'x', path: '/s/off', scope: 'user', enabled: false },
                ],
              },
            ],
          },
        });
      default:
        return this.send({ id: msg.id, error: { code: -32601, message: 'unknown' } } as Msg);
    }
  }
  kill() {
    this.killed = true;
    this.stdout.end();
    return true;
  }
}

const tick = () => new Promise((r) => setTimeout(r, 5));

function setup() {
  const server = new FakeAppServer();
  const events: AgentEvent[] = [];
  let launches = 0;
  const driver = new CodexAppServerDriver({
    launch: () => {
      launches += 1;
      return server;
    },
    onEvent: (e) => events.push(e),
    now: () => new Date('2026-01-01T00:00:00.000Z'),
  });
  return { server, events, driver, launches: () => launches };
}

describe('CodexAppServerDriver (mocked app-server)', () => {
  it('handshakes once, starts a thread + turn and maps events', async () => {
    const { server, events, driver, launches } = setup();
    const handle = await driver.createSession({ cwd: '/work/api', prompt: 'add tests' });
    expect(handle).toEqual({
      agent: 'codex',
      sessionId: 'thr_1',
      runId: 'turn_1',
      cwd: '/work/api',
    });
    const methods = server.received.map((m) => m.method);
    expect(methods).toEqual(['initialize', 'initialized', 'thread/start', 'turn/start']);
    expect(server.received[0]!.params).toMatchObject({ clientInfo: { name: 'vibeos' } });
    expect(server.received[3]!.params).toEqual({
      threadId: 'thr_1',
      input: [{ type: 'text', text: 'add tests', text_elements: [] }],
    });
    await tick();
    expect(events.map((e) => e.eventType)).toEqual(['session.started', 'turn.started']);
    expect(events[1]!.project).toBe('api');

    await driver.capabilities();
    expect(launches()).toBe(1);
  });

  it('interrupts the active turn and resumes threads', async () => {
    const { server, driver } = setup();
    await driver.createSession({ cwd: '/work/api', prompt: 'x' });
    await expect(
      driver.sendMessage({ sessionId: 'thr_1', cwd: '/work/api', prompt: 'y' }),
    ).rejects.toThrow(/already running/);
    expect(await driver.interrupt('thr_1')).toBe(true);
    expect(server.received.at(-1)).toMatchObject({
      method: 'turn/interrupt',
      params: { threadId: 'thr_1', turnId: 'turn_1' },
    });
    server.send({
      method: 'turn/completed',
      params: { threadId: 'thr_1', turn: { id: 'turn_1', status: 'interrupted' } },
    });
    await tick();
    expect(await driver.interrupt('thr_1')).toBe(false);
    await driver.sendMessage({ sessionId: 'thr_1', cwd: '/work/api', prompt: 'continue' });
    expect(server.received.slice(-2).map((m) => m.method)).toEqual(['thread/resume', 'turn/start']);
  });

  it('holds approval requests until the user decides, never answering on its own', async () => {
    const { server, events, driver } = setup();
    await driver.createSession({ cwd: '/work/api', prompt: 'x' });
    server.send({
      id: 77,
      method: 'item/commandExecution/requestApproval',
      params: { threadId: 'thr_1', turnId: 'turn_1', itemId: 'i1', command: 'rm -rf dist' },
    });
    server.send({
      id: 78,
      method: 'item/permissions/requestApproval',
      params: { threadId: 'thr_1', itemId: 'i2' },
    });
    server.send({ id: 79, method: 'item/tool/call', params: { threadId: 'thr_1' } });
    await tick();
    const approval = events.find((e) => e.eventType === 'approval.requested')!;
    expect(approval.payload).toMatchObject({
      summary: 'Run: rm -rf dist',
      requestId: '77',
      decidable: true,
    });
    // Nothing was sent back for 77 or 78; only the unsupported client tool call was refused.
    const answers = server.received.filter((m) => m.id === 77 || m.id === 78 || m.id === 79);
    expect(answers).toEqual([
      { id: 79, error: { code: -32601, message: 'not supported by VibeOS' } },
    ]);

    await expect(driver.resolveApproval('78', 'accept')).rejects.toThrow(/cannot be answered/);
    await driver.resolveApproval('77', 'decline');
    expect(server.received.at(-1)).toEqual({ id: 77, result: { decision: 'decline' } });
    await expect(driver.resolveApproval('77', 'accept')).rejects.toThrow(/no such pending/);
  });

  it('lists enabled Codex skills and reports unavailability', async () => {
    const { driver } = setup();
    await driver.createSession({ cwd: '/work/api', prompt: 'x' });
    const caps = await driver.capabilities();
    expect(caps).toMatchObject({ available: true, approvals: true });
    expect(caps.skills).toEqual([
      { name: 'deploy', description: 'Deploy it', scope: 'repo', path: '/s/deploy/SKILL.md' },
    ]);

    const broken = new CodexAppServerDriver({
      launch: () => {
        // Like spawn() of a missing binary: streams exist, nothing answers, 'error' follows.
        const p = Object.assign(new EventEmitter(), {
          stdin: new PassThrough(),
          stdout: new PassThrough(),
          kill: () => true,
        }) as unknown as AppServerProcess;
        queueMicrotask(() =>
          (p as unknown as EventEmitter).emit('error', new Error('spawn codex ENOENT')),
        );
        return p;
      },
    });
    expect(await broken.capabilities()).toMatchObject({
      available: false,
      reason: 'codex app-server unavailable: spawn codex ENOENT',
    });
  });
});
