import { describe, expect, it } from 'vitest';
import type { AgentEvent, EventType, Session } from './index.ts';
import {
  agentEventSchema,
  applyEvent,
  attentionQueue,
  cleanTask,
  deviceSummary,
  indicator,
  isRelevant,
} from './index.ts';

let n = 0;
function ev(
  eventType: EventType,
  payload: Record<string, unknown> = {},
  sessionId = 's1',
): AgentEvent {
  n += 1;
  return {
    id: `e${n}`,
    agent: 'claude-code',
    sessionId,
    project: 'demo',
    eventType,
    timestamp: new Date(Date.UTC(2026, 0, 1, 0, 0, n)).toISOString(),
    payload,
  };
}

function run(events: AgentEvent[]): Session {
  return events.reduce<Session | undefined>(applyEvent, undefined)!;
}

describe('applyEvent', () => {
  it('tracks a normal turn lifecycle', () => {
    const s = run([
      ev('session.started'),
      ev('prompt.submitted', { text: 'fix the bug' }),
      ev('tool.started', { summary: 'Bash: npm test' }),
      ev('tool.completed', { summary: 'Bash: npm test' }),
      ev('turn.completed'),
    ]);
    expect(s.status).toBe('completed');
    expect(s.currentTask).toBe('fix the bug');
    expect(s.lastAction).toBe('Bash: npm test');
    expect(s.attention?.kind).toBe('review');
    expect(s.eventCount).toBe(5);
  });

  it('raises and clears approval attention', () => {
    const waiting = run([
      ev('prompt.submitted'),
      ev('approval.requested', { summary: 'Bash: rm x' }),
    ]);
    expect(waiting.status).toBe('waiting_for_approval');
    expect(waiting.attention).toMatchObject({ kind: 'approval', reason: 'Bash: rm x' });
    const resumed = applyEvent(waiting, ev('tool.completed'));
    expect(resumed.status).toBe('working');
    expect(resumed.attention).toBeNull();
  });

  it('marks failures and interrupted sessions', () => {
    expect(
      run([ev('prompt.submitted'), ev('turn.failed', { summary: 'rate_limit' })]).attention,
    ).toMatchObject({ kind: 'error', reason: 'rate_limit' });
    const ended = run([ev('prompt.submitted'), ev('session.ended')]);
    expect(ended.status).toBe('interrupted');
    expect(ended.endedAt).not.toBeNull();
  });

  it('creates a session from a mid-stream event and ignores unknown statuses', () => {
    const s = run([ev('status.changed', { status: 'bogus' })]);
    expect(s.status).toBe('unknown');
    expect(applyEvent(s, ev('status.changed', { status: 'idle' })).status).toBe('idle');
  });
});

describe('summaries', () => {
  it('orders the attention queue by priority', () => {
    const review = run([ev('turn.completed', {}, 'a')]);
    const approval = run([ev('approval.requested', {}, 'b')]);
    const error = run([ev('turn.failed', {}, 'c')]);
    expect(attentionQueue([review, error, approval]).map((s) => s.sessionId)).toEqual([
      'b',
      'c',
      'a',
    ]);
  });

  it('computes indicator and device summary', () => {
    const working = run([ev('prompt.submitted', {}, 'w')]);
    const now = new Date(working.lastActivityAt);
    expect(indicator([working], now)).toBe('working');
    expect(indicator([], now)).toBe('idle');
    const sum = deviceSummary([working, run([ev('input.requested', {}, 'q')])], now);
    expect(sum.attention).toBe(1);
    expect(sum.indicator).toBe('attention');
    expect(sum.sessions[0]?.att).toBe('input');
  });
});

describe('device summary details', () => {
  it('keeps long stored names and text for the K10 scrolling lines', () => {
    const project = 'personal-migration-workspace-for-testing';
    const text = 'a'.repeat(199) + 'z';
    const session = run([ev('turn.completed', { summary: text, next: text })]);
    const [row] = deviceSummary(
      [{ ...session, project, currentTask: text, lastAction: text }],
      new Date(session.lastActivityAt),
    ).sessions;
    expect(row).toMatchObject({ p: project, t: text, la: text, why: text, nx: text });
  });

  it('hides injected prompt blocks, including ones cut off when stored', () => {
    expect(cleanTask('<task-notification> <task-id>b6ox</task-id> <tool-use-id>toolu_01…')).toBe(
      '',
    );
    expect(cleanTask('<system-reminder>Linked</system-reminder> Fix the layout')).toBe(
      'Fix the layout',
    );
    expect(cleanTask('Review <button> labels')).toBe('Review <button> labels');
    expect(cleanTask(null)).toBe('');
  });

  it('falls back to the last action and reports run time and event count', () => {
    const s = run([
      ev('session.started'),
      ev('prompt.submitted', { text: '<system-reminder> The session "x" finished…' }),
      ev('tool.completed', { summary: 'Bash: pnpm test' }),
      ev('turn.completed', { summary: 'All green.' }),
    ]);
    const now = new Date(Date.parse(s.lastActivityAt) + 90_000);
    const [row] = deviceSummary([s], now).sessions;
    expect(row).toMatchObject({ t: 'Bash: pnpm test', la: 'Bash: pnpm test', ago: 90, n: 4 });
    expect(row?.run).toBe(3);
  });

  it('sends enough of Claude’s reply for four lines on the K10', () => {
    const reply = 'word '.repeat(60).trim();
    const s = run([ev('session.started'), ev('turn.completed', { summary: reply })]);
    const [row] = deviceSummary([s], new Date(s.lastActivityAt)).sessions;
    expect(row?.why.length).toBe(240);
    expect(row?.why.endsWith('…')).toBe(true);
  });
});

describe('suggested next prompt (ADR-036)', () => {
  it('keeps the suggestion of the last turn until anything else happens', () => {
    const done = run([
      ev('session.started'),
      ev('prompt.submitted', { text: 'fix it' }),
      ev('turn.completed', { summary: 'Fixed.', next: 'Run the tests' }),
      ev('notification', { message: 'waiting' }),
    ]);
    expect(done.suggestion).toBe('Run the tests');
    const [row] = deviceSummary([done], new Date(done.lastActivityAt)).sessions;
    expect(row?.nx).toBe('Run the tests');
    const again = applyEvent(done, ev('prompt.submitted', { text: 'Run the tests' }));
    expect(again.suggestion).toBeNull();
    expect(deviceSummary([again], new Date(again.lastActivityAt)).sessions[0]).not.toHaveProperty(
      'nx',
    );
    expect(applyEvent(done, ev('turn.completed', { summary: 'x' })).suggestion).toBeNull();
  });

  it('tolerates sessions stored before the field existed', () => {
    const old = run([ev('session.started'), ev('turn.completed', { summary: 'x' })]);
    delete old.suggestion;
    expect(deviceSummary([old], new Date(old.lastActivityAt)).sessions[0]).not.toHaveProperty('nx');
  });
});

describe('relevant sessions on the device (ADR-034)', () => {
  const MIN = 60_000;
  const after = (s: Session, ms: number) => new Date(Date.parse(s.lastActivityAt) + ms);
  const quiet = (s: Session): Session => ({ ...s, attention: null }); // e.g. a dismissed review

  it('keeps a finished or quiet session for 15 minutes', () => {
    const done = quiet(run([ev('prompt.submitted', {}, 'd'), ev('turn.completed', {}, 'd')]));
    expect(isRelevant(done, after(done, 14 * MIN))).toBe(true);
    expect(isRelevant(done, after(done, 15 * MIN))).toBe(false);
    const waiting = quiet(run([ev('input.requested', {}, 'i')]));
    expect(isRelevant(waiting, after(waiting, 20 * MIN))).toBe(false);
  });

  it('keeps a silent working session for 30 minutes', () => {
    const working = run([ev('prompt.submitted', {}, 'w')]);
    expect(isRelevant(working, after(working, 29 * MIN))).toBe(true);
    expect(isRelevant(working, after(working, 30 * MIN))).toBe(false);
  });

  it('hides ended sessions at once', () => {
    const ended = run([ev('prompt.submitted', {}, 'e'), ev('session.ended', {}, 'e')]);
    expect(isRelevant(ended, after(ended, 0))).toBe(false);
  });

  it('never hides a session that needs the person or has an open question', () => {
    const review = run([ev('turn.completed', {}, 'r')]);
    const approval = run([ev('approval.requested', {}, 'a')]);
    const asked = quiet(run([ev('input.requested', {}, 'q')]));
    const days = 3 * 24 * 60 * MIN;
    expect(isRelevant(review, after(review, days))).toBe(true);
    expect(isRelevant(approval, after(approval, days))).toBe(true);
    expect(isRelevant(asked, after(asked, days), new Set([asked.key]))).toBe(true);
  });

  it('counts, lists and lights only relevant sessions', () => {
    const stuck = run([ev('prompt.submitted', {}, 'stuck')]);
    const old = quiet(run([ev('turn.completed', {}, 'old')]));
    const asked = quiet(run([ev('input.requested', {}, 'asked')]));
    const review = run([ev('turn.completed', {}, 'review')]);
    const live = run([ev('prompt.submitted', {}, 'live')]);
    const now = after(live, 45 * MIN);
    const fresh = { ...live, lastActivityAt: now.toISOString() };
    const sum = deviceSummary([stuck, old, asked, review, fresh], now, 12, new Set([asked.key]));
    expect(sum.sessions.map((s) => s.k)).toEqual([review.key, asked.key, fresh.key]);
    expect(sum.attention).toBe(1);
    expect(sum.indicator).toBe('attention');
    // A stuck "working" session no longer keeps the indicator on working.
    expect(deviceSummary([stuck], now).indicator).toBe('idle');
    expect(deviceSummary([stuck], now).active).toBe(0);
  });
});

describe('agentEventSchema', () => {
  it('rejects malformed events', () => {
    expect(agentEventSchema.safeParse(ev('notification')).success).toBe(true);
    expect(agentEventSchema.safeParse({ ...ev('notification'), agent: 'Bad Agent' }).success).toBe(
      false,
    );
    expect(agentEventSchema.safeParse({ ...ev('notification'), eventType: 'x' }).success).toBe(
      false,
    );
    expect(
      agentEventSchema.safeParse({ ...ev('notification'), timestamp: 'yesterday' }).success,
    ).toBe(false);
  });
});
