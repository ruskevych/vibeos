import { describe, expect, it } from 'vitest';
import type { Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import type { RpcMessage } from './index.ts';
import { mapThreadStatus, normalizeCodexMessage } from './index.ts';

// Shapes follow the public app-server docs; replace with generated-schema fixtures (see BACKLOG).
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
    expect(mapThreadStatus({ type: 'idle' })).toBe('idle');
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
