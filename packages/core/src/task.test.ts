import { describe, expect, it } from 'vitest';
import type { PendingAction, Task } from './index.ts';
import {
  confirmError,
  findDuplicate,
  permits,
  requiresConfirmation,
  taskDedupKey,
  taskInputSchema,
  titleSimilarity,
} from './index.ts';

function task(overrides: Partial<Task>): Task {
  const input = taskInputSchema.parse({
    title: 'Fix login redirect on Safari',
    source: { integration: 'slack', ref: 'C1:1.000100' },
  });
  return {
    ...input,
    id: 't1',
    approvalStatus: 'proposed',
    executionStatus: 'not_started',
    dedupKey: taskDedupKey(input),
    createdAt: '2026-01-01T00:00:00.000Z',
    updatedAt: '2026-01-01T00:00:00.000Z',
    ...overrides,
  };
}

describe('permissions', () => {
  it('orders levels read < prepare < execute', () => {
    expect(permits('execute', 'read')).toBe(true);
    expect(permits('prepare', 'prepare')).toBe(true);
    expect(permits('prepare', 'execute')).toBe(false);
    expect(permits('read', 'prepare')).toBe(false);
    expect(requiresConfirmation('execute')).toBe(true);
    expect(requiresConfirmation('prepare')).toBe(false);
  });

  it('only confirms pending, unexpired actions from trusted surfaces', () => {
    const now = new Date('2026-01-01T00:01:00.000Z');
    const action: PendingAction = {
      id: 'a1',
      capability: 'agent.send_message',
      params: {},
      preview: 'Claude: run tests',
      requestedBy: 'voice',
      status: 'pending',
      createdAt: '2026-01-01T00:00:00.000Z',
      expiresAt: '2026-01-01T00:02:00.000Z',
      confirmedBy: null,
      confirmedAt: null,
      finishedAt: null,
      result: null,
      error: null,
    };
    expect(confirmError(action, 'dashboard', now)).toBeNull();
    expect(confirmError(action, 'device-button', now)).toBeNull();
    expect(confirmError(action, 'voice', now)).toMatch(/dashboard or a device button/);
    expect(confirmError({ ...action, status: 'cancelled' }, 'dashboard', now)).toBe(
      'action is cancelled',
    );
    expect(confirmError(action, 'dashboard', new Date('2026-01-01T00:03:00.000Z'))).toBe(
      'action expired',
    );
  });
});

describe('task model', () => {
  it('validates input and applies defaults', () => {
    const t = taskInputSchema.parse({ title: '  Ship it  ', source: { integration: 'voice' } });
    expect(t).toMatchObject({ title: 'Ship it', priority: 'normal', project: null });
    expect(
      taskInputSchema.safeParse({ title: 'x', source: { integration: 'voice' } }).success,
    ).toBe(false);
    expect(
      taskInputSchema.safeParse({ title: 'Valid', source: { integration: 'email' } }).success,
    ).toBe(false);
  });

  it('derives dedup keys from source refs, else from title words', () => {
    expect(taskDedupKey({ title: 'x', source: { integration: 'slack', ref: 'C1:2.0' } })).toBe(
      'slack:C1:2.0',
    );
    expect(taskDedupKey({ title: 'Please fix the build!', source: { integration: 'voice' } })).toBe(
      'title:build fix',
    );
  });

  it('detects duplicates by key or by similar title', () => {
    const existing = [task({})];
    expect(
      findDuplicate(
        { title: 'Other', source: { integration: 'slack', ref: 'C1:1.000100' } },
        existing,
      )?.id,
    ).toBe('t1');
    expect(
      findDuplicate(
        { title: 'fix the Safari login redirect', source: { integration: 'voice' } },
        existing,
      )?.id,
    ).toBe('t1');
    expect(
      findDuplicate({ title: 'Update billing docs', source: { integration: 'voice' } }, existing),
    ).toBeUndefined();
    // Rejected tasks only block exact source duplicates, not similar new requests.
    expect(
      findDuplicate({ title: 'Fix login redirect on Safari', source: { integration: 'voice' } }, [
        task({ approvalStatus: 'rejected' }),
      ]),
    ).toBeUndefined();
    expect(titleSimilarity('', 'a')).toBe(0);
  });
});
