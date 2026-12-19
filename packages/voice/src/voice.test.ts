import { describe, expect, it } from 'vitest';
import type { AgentEvent, EventType, Session } from '@vibeos/core';
import { applyEvent } from '@vibeos/core';
import { parseIntent, respond, voiceIntentSchema } from './index.ts';

const T0 = Date.parse('2026-01-01T12:00:00.000Z');
let n = 0;
function session(
  agent: string,
  project: string,
  ...types: [EventType, Record<string, unknown>?][]
): Session {
  return types.reduce<Session | undefined>((s, [eventType, payload = {}]) => {
    n += 1;
    const ev: AgentEvent = {
      id: `e${n}`,
      agent,
      sessionId: `${agent}-${project}`,
      project,
      eventType,
      timestamp: new Date(T0 + n * 1000).toISOString(),
      payload,
    };
    return applyEvent(s, ev);
  }, undefined)!;
}
const now = new Date(T0 + 10 * 60 * 1000);

describe('parseIntent', () => {
  it.each([
    ['Vibe status', 'GET_AGENT_STATUS', {}],
    ['yes commit', 'COMMIT_CHANGES', {}],
    ['  YES, Commit. ', 'COMMIT_CHANGES', {}],
    ['yes', 'CONFIRM', {}],
    ['what are my agents doing?', 'GET_AGENT_STATUS', {}],
    ['Next session', 'SWITCH_SESSION', { target: 'next' }],
    ['previous session', 'SWITCH_SESSION', { target: 'previous' }],
    ['switch to billing api', 'SWITCH_SESSION', { target: 'billing api' }],
    ['Show attention', 'GET_ATTENTION_QUEUE', {}],
    ['any pending approvals', 'GET_ATTENTION_QUEUE', {}],
    ['Focus mode', 'ENABLE_FOCUS_MODE', { on: true }],
    ['turn focus mode off', 'ENABLE_FOCUS_MODE', { on: false }],
    ['Mute notifications', 'MUTE_NOTIFICATIONS', { on: true }],
    ['unmute', 'MUTE_NOTIFICATIONS', { on: false }],
    ['catch me up', 'SUMMARIZE_ACTIVITY', {}],
    ["what's vibeos doing", 'GET_SESSION_DETAILS', { target: 'vibeos' }],
    [
      'tell claude to run the tests',
      'SEND_AGENT_INSTRUCTION',
      { target: 'claude', instruction: 'run the tests' },
    ],
  ])('%s → %s', (text, intent, slots) => {
    expect(parseIntent(text)).toEqual({ intent, slots });
  });

  it('returns null for unrelated speech', () => {
    expect(parseIntent('yes commit and push')).toBeNull();
    expect(parseIntent("don't say yes commit")).toBeNull();
    expect(parseIntent('yes commit later')).toBeNull();
    expect(parseIntent('order a pizza')).toBeNull();
    expect(parseIntent('   ')).toBeNull();
  });

  it('produces schema-valid intents', () => {
    expect(voiceIntentSchema.safeParse(parseIntent('vibe status')).success).toBe(true);
    expect(voiceIntentSchema.safeParse({ intent: 'APPROVE_EVERYTHING' }).success).toBe(false);
  });
});

describe('respond', () => {
  const working1 = session('claude-code', 'vibeos', [
    'prompt.submitted',
    { text: 'Add voice intents' },
  ]);
  const working2 = session('codex', 'web', ['prompt.submitted']);
  const approval = session(
    'codex',
    'billing',
    ['prompt.submitted'],
    ['approval.requested', { summary: 'Run: rm' }],
  );

  it('answers status with short TTS-friendly sentences', () => {
    expect(
      respond({ intent: 'GET_AGENT_STATUS', slots: {} }, [working1, working2], now).speech,
    ).toBe('Two agents are working.');
    expect(
      respond({ intent: 'GET_AGENT_STATUS', slots: {} }, [working1, approval], now).speech,
    ).toBe('One agent is working. Codex needs your attention.');
    expect(respond({ intent: 'GET_AGENT_STATUS', slots: {} }, [], now).speech).toBe(
      'No agents are active.',
    );
  });

  it('answers attention, details and summaries', () => {
    expect(respond({ intent: 'GET_ATTENTION_QUEUE', slots: {} }, [working1], now).speech).toBe(
      'Nothing needs your attention.',
    );
    expect(respond({ intent: 'GET_ATTENTION_QUEUE', slots: {} }, [approval], now)).toMatchObject({
      speech: 'Codex on billing wants approval.',
      deviceAction: { type: 'show_attention' },
    });
    expect(
      respond({ intent: 'GET_SESSION_DETAILS', slots: { target: 'vibeos' } }, [working1], now),
    ).toMatchObject({
      speech: 'Claude on vibeos is working: Add voice intents',
      deviceAction: { type: 'select_session', key: 'claude-code:claude-code-vibeos' },
    });
    const done = session('codex', 'api', ['prompt.submitted'], ['turn.completed']);
    expect(respond({ intent: 'SUMMARIZE_ACTIVITY', slots: {} }, [done], now).speech).toBe(
      'Codex completed its task.',
    );
  });

  it('maps UI intents to device actions', () => {
    expect(
      respond({ intent: 'SWITCH_SESSION', slots: { target: 'previous' } }, [], now).deviceAction,
    ).toEqual({
      type: 'switch_session',
      target: 'previous',
    });
    expect(respond({ intent: 'MUTE_NOTIFICATIONS', slots: {} }, [], now).deviceAction).toEqual({
      type: 'mute',
      on: true,
    });
    expect(
      respond({ intent: 'ENABLE_FOCUS_MODE', slots: { on: false } }, [], now).deviceAction,
    ).toEqual({
      type: 'focus',
      on: false,
    });
  });

  it('never executes agent instructions', () => {
    const r = respond(
      { intent: 'SEND_AGENT_INSTRUCTION', slots: { target: 'claude', instruction: 'rm -rf /' } },
      [],
      now,
    );
    expect(r).toMatchObject({ supported: false, requiresConfirmation: true });
    expect(r.deviceAction).toBeUndefined();
  });
});
