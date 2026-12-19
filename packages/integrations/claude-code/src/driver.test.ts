import { EventEmitter } from 'node:events';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PassThrough } from 'node:stream';
import { describe, expect, it } from 'vitest';
import type { AgentEvent } from '@vibeos/core';
import type { ChildLike, Spawner } from './driver.ts';
import {
  ClaudeCodeDriver,
  agentEnv,
  discoverClaudeSkills,
  parseSkillFrontmatter,
} from './index.ts';

/**
 * stream-json lines with the shape observed from a real `claude -p --output-format stream-json
 * --verbose --session-id …` run (Claude Code 2.1.170); values sanitized/shortened.
 */
const STREAM = readFileSync(new URL('../fixtures/stream-json-run.jsonl', import.meta.url), 'utf8');

class FakeChild extends EventEmitter implements ChildLike {
  stdin = new PassThrough();
  stdout = new PassThrough();
  stderr = new PassThrough();
  stdinText = '';
  killed: NodeJS.Signals[] = [];
  constructor() {
    super();
    this.stdin.setEncoding('utf8');
    this.stdin.on('data', (c: string) => (this.stdinText += c));
  }
  kill(signal: NodeJS.Signals = 'SIGTERM') {
    this.killed.push(signal);
    queueMicrotask(() => this.emit('exit', null, signal));
    return true;
  }
}

function setup(postToInbox?: (path: string, text: string) => Promise<void>) {
  const calls: { command: string; args: string[]; cwd: string; env: NodeJS.ProcessEnv }[] = [];
  const children: FakeChild[] = [];
  const events: AgentEvent[] = [];
  const spawn: Spawner = (command, args, opts) => {
    calls.push({ command, args, ...opts });
    const child = new FakeChild();
    children.push(child);
    return child;
  };
  const driver = new ClaudeCodeDriver({
    spawn,
    onEvent: (e) => events.push(e),
    probe: async () => '2.1.170 (Claude Code)',
    env: { PATH: '/bin', VIBEOS_DEVICE_TOKEN: 'secret', SLACK_CLIENT_SECRET: 's', HOME: '/h' },
    now: () => new Date('2026-01-01T00:00:00.000Z'),
    postToInbox,
  });
  return { driver, calls, children, events };
}

const tick = () => new Promise((r) => setTimeout(r, 0));

describe('ClaudeCodeDriver', () => {
  it('starts a session with a known id, prompt on stdin, no shell, no VibeOS secrets', async () => {
    const { driver, calls, children, events } = setup();
    const handle = await driver.createSession({ cwd: '/work/demo', prompt: '--help me' });
    expect(handle).toMatchObject({ agent: 'claude-code', cwd: '/work/demo' });
    expect(handle.sessionId).toMatch(/^[0-9a-f-]{36}$/);
    const call = calls[0]!;
    expect(call.command).toBe('claude');
    expect(call.args).toEqual([
      '-p',
      '--output-format',
      'stream-json',
      '--verbose',
      '--permission-mode',
      'default',
      '--session-id',
      handle.sessionId,
    ]);
    expect(call.cwd).toBe('/work/demo');
    expect(call.env).toEqual({ PATH: '/bin', HOME: '/h' });
    await tick();
    expect(children[0]!.stdinText).toBe('--help me');

    children[0]!.stdout.write(STREAM);
    children[0]!.emit('exit', 0, null);
    await tick();
    expect(events.map((e) => e.eventType)).toEqual(['session.started']);
    expect(events[0]).toMatchObject({ project: 'demo', payload: { cwd: '/work/demo' } });
    expect(driver.knownCwd(handle.sessionId)).toBe('/work/demo');
  });

  it('resumes with --resume and reports denials, failures and interrupts', async () => {
    const { driver, calls, children, events } = setup();
    await driver.sendMessage({ sessionId: 's1', cwd: '/work/demo', prompt: 'run tests' });
    expect(calls[0]!.args.slice(-2)).toEqual(['--resume', 's1']);
    await expect(
      driver.sendMessage({ sessionId: 's1', cwd: '/work/demo', prompt: 'again' }),
    ).rejects.toThrow(/already running/);
    children[0]!.stdout.write(
      '{"type":"result","subtype":"success","is_error":false,"permission_denials":[{},{}]}\n',
    );
    await tick();
    expect(events.at(-1)).toMatchObject({
      eventType: 'notification',
      payload: { summary: '2 tool calls were denied (permission mode default)' },
    });
    expect(await driver.interrupt('s1')).toBe(true);
    await tick();
    expect(events.at(-1)?.eventType).toBe('turn.interrupted');
    expect(await driver.interrupt('s1')).toBe(false);

    await driver.sendMessage({ sessionId: 's2', cwd: '/work/demo', prompt: 'x' });
    children[1]!.emit('exit', 1, null);
    await tick();
    expect(events.at(-1)).toMatchObject({ eventType: 'turn.failed', sessionId: 's2' });
  });

  it('delivers into the open window when its inbox is known (ADR-027)', async () => {
    const posted: [string, string][] = [];
    const { driver, calls } = setup(async (path, text) => void posted.push([path, text]));
    driver.noteInbox('s1', '/tmp/cc-socks/101.sock');
    const handle = await driver.sendMessage({ sessionId: 's1', cwd: '/work/demo', prompt: 'hi' });
    expect(handle).toMatchObject({ sessionId: 's1', cwd: '/work/demo', live: true });
    expect(posted).toEqual([['/tmp/cc-socks/101.sock', expect.stringMatching(/VibeOS[^]*\nhi$/)]]);
    expect(calls).toHaveLength(0);
    expect(driver.knownCwd('s1')).toBe('/work/demo');
  });

  it('falls back to claude -p when the inbox is gone, and forgets it', async () => {
    let posts = 0;
    const { driver, calls, children } = setup(async () => {
      posts++;
      throw new Error('ENOENT');
    });
    driver.noteInbox('s1', '/tmp/cc-socks/101.sock');
    const handle = await driver.sendMessage({ sessionId: 's1', cwd: '/w', prompt: 'hi' });
    expect(handle.live).toBeUndefined();
    expect(calls[0]!.args.slice(-2)).toEqual(['--resume', 's1']);
    children[0]!.emit('exit', 0, null);
    await driver.sendMessage({ sessionId: 's1', cwd: '/w', prompt: 'again' });
    expect(posts).toBe(1);
    expect(calls).toHaveLength(2);
  });

  it('keeps the window inbox apart from its own runs and from reused socket paths', async () => {
    const posted: string[] = [];
    const { driver, children } = setup(async (path) => void posted.push(path));
    // A socket reported while VibeOS runs the session belongs to that claude -p process.
    await driver.sendMessage({ sessionId: 's1', cwd: '/w', prompt: 'run' });
    driver.noteInbox('s1', '/tmp/cc-socks/7.sock');
    driver.forgetInbox('s1', '/tmp/cc-socks/7.sock');
    children[0]!.emit('exit', 0, null);
    driver.noteInbox('s1', '/tmp/cc-socks/1.sock');
    // The end of some other process of s1 keeps the window's socket.
    driver.forgetInbox('s1', '/tmp/cc-socks/7.sock');
    // A newer session claiming the same path takes it over.
    driver.noteInbox('s2', '/tmp/cc-socks/1.sock');
    await driver.sendMessage({ sessionId: 's2', cwd: '/w', prompt: 'x' });
    expect(posted).toEqual(['/tmp/cc-socks/1.sock']);
    const s1 = await driver.sendMessage({ sessionId: 's1', cwd: '/w', prompt: 'y' });
    expect(s1.live).toBeUndefined();
    driver.forgetInbox('s2', '/tmp/cc-socks/1.sock');
    expect((await driver.sendMessage({ sessionId: 's2', cwd: '/w', prompt: 'z' })).live).toBe(
      undefined,
    );
  });

  it('passes usage limits from a run to the server (ADR-028)', async () => {
    const seen: unknown[] = [];
    const children: FakeChild[] = [];
    const driver = new ClaudeCodeDriver({
      spawn: () => {
        const c = new FakeChild();
        children.push(c);
        return c;
      },
      probe: async () => '2.1.337',
      onLimits: (l) => seen.push(l),
    });
    await driver.sendMessage({ sessionId: 's1', cwd: '/w', prompt: 'hi' });
    const info = { unifiedWindows: { five_hour: { utilization: 0.5, resetsAt: 100 } } };
    children[0]!.stdout.write(
      `${JSON.stringify({ type: 'rate_limit_event', rate_limit_info: info })}\n`,
    );
    await tick();
    expect(seen).toEqual([{ fiveHour: { pct: 50, resetsAt: 100 } }]);
  });

  it('probes limits with no tools, settings or history, and reports what it read', async () => {
    const seen: unknown[] = [];
    const calls: { args: string[]; cwd: string; env: NodeJS.ProcessEnv }[] = [];
    const children: FakeChild[] = [];
    const driver = new ClaudeCodeDriver({
      spawn: (_c, args, opts) => {
        calls.push({ args, ...opts });
        const c = new FakeChild();
        children.push(c);
        return c;
      },
      probe: async () => '2.1.337',
      env: { PATH: '/bin', VIBEOS_DEVICE_TOKEN: 'secret' },
      onLimits: (l) => seen.push(l),
    });
    const result = driver.probeLimits('/data/probe');
    const info = { unifiedWindows: { seven_day: { utilization: 0.31, resetsAt: 9 } } };
    children[0]!.stdout.write(
      `{"type":"system"}\nnot json\n${JSON.stringify({ type: 'rate_limit_event', rate_limit_info: info })}\n`,
    );
    await tick();
    children[0]!.emit('exit', 0, null);
    expect(await result).toEqual({ sevenDay: { pct: 31, resetsAt: 9 } });
    expect(seen).toHaveLength(1);
    expect(children[0]!.stdinText).toBe('ok');
    const { args, cwd, env } = calls[0]!;
    expect(cwd).toBe('/data/probe');
    expect(env).not.toHaveProperty('VIBEOS_DEVICE_TOKEN');
    expect(args).toEqual(
      expect.arrayContaining(['--no-session-persistence', '--strict-mcp-config']),
    );
    expect(args[args.indexOf('--tools') + 1]).toBe('');
    expect(args[args.indexOf('--setting-sources') + 1]).toBe('');
    expect(args).not.toContain('--resume');
    // An old Claude Code without percentages: nothing reported.
    const old = driver.probeLimits('/data/probe');
    children[1]!.stdout.write(
      '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed"}}\n',
    );
    children[1]!.emit('exit', 0, null);
    expect(await old).toBeNull();
  });

  it('reports capabilities honestly', async () => {
    const caps = await setup().driver.capabilities();
    expect(caps).toMatchObject({ available: true, approvals: false, interrupt: true });
    const missing = await new ClaudeCodeDriver({ probe: async () => null }).capabilities();
    expect(missing).toMatchObject({ available: false, reason: 'claude not found or not runnable' });
  });

  it('strips only VibeOS and Slack variables from the agent environment', () => {
    expect(agentEnv({ VIBEOS_X: '1', SLACK_Y: '2', GITHUB_TOKEN: 'g', PATH: 'p' })).toEqual({
      GITHUB_TOKEN: 'g',
      PATH: 'p',
    });
  });
});

describe('Claude skills discovery', () => {
  it('reads SKILL.md frontmatter from user and project dirs', () => {
    const dir = mkdtempSync(join(tmpdir(), 'vibeos-skills-'));
    mkdirSync(join(dir, 'skills', 'handoff'), { recursive: true });
    writeFileSync(
      join(dir, 'skills', 'handoff', 'SKILL.md'),
      '---\nname: handoff\ndescription: "End-of-session docs update"\n---\nBody',
    );
    mkdirSync(join(dir, 'skills', 'empty'), { recursive: true });
    expect(
      discoverClaudeSkills([
        { dir, scope: 'project' },
        { dir: '/nope', scope: 'user' },
      ]),
    ).toEqual([
      {
        name: 'handoff',
        description: 'End-of-session docs update',
        scope: 'project',
        path: join(dir, 'skills', 'handoff', 'SKILL.md'),
      },
    ]);
    expect(parseSkillFrontmatter('no frontmatter')).toEqual({});
  });
});
