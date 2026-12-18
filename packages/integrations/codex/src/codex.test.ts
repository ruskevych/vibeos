import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import type { Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import type { RpcMessage } from './index.ts';
import { mapThreadStatus, normalizeCodexMessage } from './index.ts';

// Hand-written shapes follow the generated app-server types (Codex 0.179.0); the real-capture test
// below replays messages recorded from a live app-server.
const at = new Date('2026-01-01T00:00:00.000Z');
const project = () => 'billing-api';

describe('normalizeCodexMessage', () => {
  it('maps a documented turn with an approval', () => {
    const msgs: RpcMessage[] = [
      {
        method: 'thread/started',
        params: { thread: { id: 'thr_1', preview: 'Migrate invoices' } },
      },
      {
        method: 'turn/started',
        params: { threadId: 'thr_1', turn: { id: 'turn_1', status: 'inProgress' } },
      },
      {
        method: 'item/started',
        params: { threadId: 'thr_1', item: { type: 'reasoning', id: 'i0' } },
      },
      {
        method: 'item/started',
        params: {
          threadId: 'thr_1',
          item: { type: 'commandExecution', id: 'i1', command: 'pnpm test' },
        },
      },
      {
        id: 7,
        method: 'item/commandExecution/requestApproval',
        params: { threadId: 'thr_1', turnId: 'turn_1', itemId: 'i1', command: 'pnpm test' },
      },
      { method: 'serverRequest/resolved', params: { threadId: 'thr_1', requestId: 7 } },
      {
        method: 'item/completed',
        params: {
          threadId: 'thr_1',
          item: { type: 'commandExecution', id: 'i1', command: 'pnpm test', status: 'completed' },
        },
      },
      {
        method: 'turn/completed',
        params: { threadId: 'thr_1', turn: { id: 'turn_1', status: 'completed' } },
      },
    ];
    const events = msgs.map((m) => normalizeCodexMessage(m, at, project)).filter((e) => e !== null);
    expect(events.map((e) => e.eventType)).toEqual([
      'session.started',
      'turn.started',
      'tool.started',
      'approval.requested',
      'approval.resolved',
      'tool.completed',
      'turn.completed',
    ]);
    expect(events[3]).toMatchObject({
      project: 'billing-api',
      payload: { summary: 'Run: pnpm test' },
    });
    const session = events.reduce<Session | undefined>(applyEvent, undefined)!;
    expect(session).toMatchObject({ key: 'codex:thr_1', status: 'completed' });
  });

  it('maps failures, interrupts, errors and thread status', () => {
    const turn = (status: string) =>
      normalizeCodexMessage(
        { method: 'turn/completed', params: { threadId: 't', turn: { id: 'x', status } } },
        at,
      );
    expect(turn('failed')?.eventType).toBe('turn.failed');
    expect(turn('interrupted')?.eventType).toBe('turn.interrupted');
    const retry = normalizeCodexMessage(
      { method: 'error', params: { threadId: 't', error: { message: 'busy' }, willRetry: true } },
      at,
    );
    expect(retry?.eventType).toBe('notification');
    expect(mapThreadStatus({ type: 'active', activeFlags: ['waitingOnApproval'] })).toBe(
      'waiting_for_approval',
    );
    expect(mapThreadStatus({ type: 'active', activeFlags: ['waitingOnUserInput'] })).toBe(
      'waiting_for_input',
    );
    expect(mapThreadStatus({ type: 'idle' })).toBeNull();
    expect(mapThreadStatus({ type: 'notLoaded' })).toBeNull();
  });

  it('ignores messages without a thread id or of no interest', () => {
    expect(
      normalizeCodexMessage({ method: 'turn/started', params: { turn: { id: 'x' } } }, at),
    ).toBeNull();
    expect(
      normalizeCodexMessage({ method: 'item/agentMessage/delta', params: { threadId: 't' } }, at),
    ).toBeNull();
  });
});

describe('real app-server capture (Codex 0.179.0, unauthenticated → failed turn)', () => {
  const fixture = JSON.parse(
    readFileSync(new URL('../fixtures/app-server-failed-turn.json', import.meta.url), 'utf8'),
  ) as RpcMessage[];

  it('maps the live lifecycle and ends failed', () => {
    const events = fixture.map((m) => normalizeCodexMessage(m, at)).filter((e) => e !== null);
    expect(events.map((e) => e.eventType)).toEqual([
      'session.started',
      'status.changed',
      'turn.started',
      'notification', // error with willRetry: true
      'status.changed', // live: thread went systemError (not idle) after the failure
      'turn.failed',
    ]);
    expect(events[0]).toMatchObject({ project: 'demo' });
    expect(events[0]?.timestamp).not.toBe(at.toISOString()); // emittedAtMs used when present
    const session = events.reduce<Session | undefined>(applyEvent, undefined)!;
    expect(session).toMatchObject({ status: 'failed', attention: { kind: 'error' } });
    expect(session.attention?.reason).toMatch(/401 Unauthorized/);
  });
});

describe('server requests from the generated schema', () => {
  it('maps user-input, permission and elicitation requests', () => {
    const input = normalizeCodexMessage(
      {
        id: 1,
        method: 'item/tool/requestUserInput',
        params: {
          threadId: 't',
          turnId: 'u',
          itemId: 'i',
          isBlocking: true,
          questions: [{ id: 'q', header: 'DB', question: 'Which database?' }],
        },
      },
      at,
    );
    expect(input).toMatchObject({
      eventType: 'input.requested',
      payload: { summary: 'Which database?' },
    });
    const perm = normalizeCodexMessage(
      { id: 2, method: 'item/permissions/requestApproval', params: { threadId: 't', itemId: 'i' } },
      at,
    );
    expect(perm?.eventType).toBe('approval.requested');
    const elicit = normalizeCodexMessage(
      {
        id: 3,
        method: 'mcpServer/elicitation/request',
        params: { threadId: 't', serverName: 'jira' },
      },
      at,
    );
    expect(elicit).toMatchObject({
      eventType: 'input.requested',
      payload: { summary: 'MCP jira needs input' },
    });
  });
});
