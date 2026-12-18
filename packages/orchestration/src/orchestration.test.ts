import { describe, expect, it } from 'vitest';
import type { AgentEvent, Session, StoredEvent } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import type { ProviderDriver, SessionReader } from './index.ts';
import {
  builtinRegistry,
  composeHandoffPrompt,
  createAgentProvider,
  isWithin,
  listProjects,
  resolveProjectCwd,
  sessionCwd,
} from './index.ts';

function ev(eventType: AgentEvent['eventType'], payload: Record<string, unknown>, seq: number) {
  return {
    seq,
    id: `e${seq}`,
    agent: 'claude-code',
    sessionId: 's1',
    project: 'api',
    eventType,
    timestamp: new Date(Date.UTC(2026, 0, 1, 0, 0, seq)).toISOString(),
    payload,
  } satisfies StoredEvent;
}
const events: StoredEvent[] = [
  ev('session.started', { cwd: '/work/api' }, 1),
  ev('prompt.submitted', { text: 'Add pagination to /users' }, 2),
  ev('tool.completed', { summary: 'Edit users.ts', tool: 'Edit' }, 3),
];
const session = events.reduce<Session | undefined>((s, e) => applyEvent(s, e), undefined)!;
const reader: SessionReader = {
  listSessions: () => [session],
  getSession: (key) => (key === session.key ? session : undefined),
  listEvents: ({ sessionKey }) => (sessionKey === session.key ? events : []),
};
const driver: ProviderDriver = {
  agent: 'claude-code',
  capabilities: async () => ({
    agent: 'claude-code',
    available: true,
    createSession: true,
    sendMessage: true,
    resume: true,
    interrupt: true,
    approvals: false,
    skills: [],
    notes: [],
  }),
  createSession: async (i) => ({ agent: 'claude-code', sessionId: 'new', runId: 'r1', cwd: i.cwd }),
  sendMessage: async (i) => ({
    agent: 'claude-code',
    sessionId: i.sessionId,
    runId: 'r2',
    cwd: i.cwd,
  }),
  interrupt: async (id) => id === 's1',
  knownCwd: () => undefined,
};

describe('createAgentProvider', () => {
  it('serves reads from the shared store and control from the driver', async () => {
    const p = createAgentProvider(driver, reader);
    expect((await p.listSessions()).map((s) => s.key)).toEqual(['claude-code:s1']);
    expect((await p.getSession('s1'))?.currentTask).toBe('Add pagination to /users');
    expect(await p.getSession('nope')).toBeNull();
    expect(await p.getSessionEvents('s1')).toHaveLength(3);
    expect(await p.interruptSession('s1')).toEqual({ interrupted: true });
    expect((await p.createSession({ cwd: '/work/api', prompt: 'hi' })).sessionId).toBe('new');
    expect(sessionCwd(driver, reader, 's1')).toBe('/work/api');
  });
});

describe('projects', () => {
  const roots = ['/work'];
  const known = listProjects(roots, () => ['api', 'web', '.git']);

  it('lists child directories of roots', () => {
    expect(known).toEqual([
      { name: 'api', cwd: '/work/api' },
      { name: 'web', cwd: '/work/web' },
    ]);
  });

  it('only allows working directories inside the roots', () => {
    expect(resolveProjectCwd(roots, known, { project: 'API' })).toEqual({ cwd: '/work/api' });
    expect(resolveProjectCwd(roots, known, { cwd: '/work/web/sub' })).toEqual({
      cwd: '/work/web/sub',
    });
    expect(resolveProjectCwd(roots, known, { cwd: '/work/../etc' })).toEqual({
      error: 'cwd is outside the project roots',
    });
    expect(resolveProjectCwd(roots, known, { cwd: 'relative' })).toMatchObject({
      error: expect.stringMatching(/absolute/),
    });
    expect(resolveProjectCwd(roots, known, { project: 'billing' })).toMatchObject({
      error: 'unknown project billing',
    });
    expect(resolveProjectCwd([], known, { project: 'api' })).toMatchObject({
      error: expect.stringMatching(/VIBEOS_PROJECT_ROOTS/),
    });
    expect(isWithin('/work', '/workshop')).toBe(false);
  });
});

describe('capability registry', () => {
  const registry = builtinRegistry();

  it('declares a permission level and JSON schemas for every capability', () => {
    const json = registry.toJSON();
    expect(json.length).toBeGreaterThan(5);
    for (const c of json) {
      expect(['read', 'prepare', 'execute']).toContain(c.level);
      expect(c.inputSchema).toMatchObject({ type: 'object' });
    }
    expect(registry.get('agent.send_message')?.level).toBe('execute');
    expect(registry.get('agent.resolve_approval')?.providers).toEqual(['codex']);
    expect(registry.list({ level: 'read' }).every((c) => c.level === 'read')).toBe(true);
  });

  it('validates capability input', () => {
    expect(() =>
      registry.parseInput('agent.create_session', { agent: 'codex', prompt: 'x' }),
    ).toThrow(/cwd or project/);
    expect(
      registry.parseInput('agent.create_session', { agent: 'codex', prompt: 'x', project: 'api' }),
    ).toMatchObject({ project: 'api' });
    expect(() =>
      registry.parseInput('agent.send_message', { agent: 'gpt', sessionId: 'a', prompt: 'x' }),
    ).toThrow();
    expect(() => registry.register(registry.get('tasks.list')!)).toThrow(/already registered/);
  });
});

describe('composeHandoffPrompt', () => {
  it('summarizes normalized state for the receiving agent', () => {
    const prompt = composeHandoffPrompt(session, events, 'write the tests');
    expect(prompt).toContain('Claude Code session in project "api"');
    expect(prompt).toContain('Task it was working on: Add pagination to /users');
    expect(prompt).toContain('- tool.completed: Edit users.ts');
    expect(prompt).toContain('Your instruction: write the tests');
  });
});
