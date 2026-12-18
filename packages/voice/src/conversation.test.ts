import { describe, expect, it } from 'vitest';
import type { ConversationState, VoiceIntent } from './index.ts';
import {
  emptyConversation,
  freshContext,
  parseIntent,
  parseWavHeader,
  pcmWav,
  remember,
  resolveUtterance,
  respond,
} from './index.ts';

const now = new Date('2026-01-01T12:00:00.000Z');
const after = (ms: number) => new Date(now.getTime() + ms);

function stateAfter(intent: VoiceIntent): ConversationState {
  return remember(emptyConversation(now), { intent, speech: 'ok' }, now);
}

describe('new intents', () => {
  it.each([
    ['check the latest slack messages', 'CHECK_SLACK', {}],
    ['anything new in slack?', 'CHECK_SLACK', {}],
    [
      'create a task to update the billing docs',
      'CREATE_TASK',
      { instruction: 'update the billing docs' },
    ],
    ['remind me to rotate the keys', 'CREATE_TASK', { instruction: 'rotate the keys' }],
    ['what are my tasks', 'LIST_TASKS', {}],
    ['show pending tasks', 'LIST_TASKS', {}],
    ['hand off vibeos to codex', 'HANDOFF_SESSION', { target: 'vibeos', agent: 'codex' }],
    ['cancel', 'CANCEL', {}],
    ['never mind', 'CANCEL', {}],
    ['yes', 'CONFIRM', {}],
    [
      'tell claude in vibeos to run the tests',
      'SEND_AGENT_INSTRUCTION',
      { target: 'claude', project: 'vibeos', instruction: 'run the tests' },
    ],
    [
      'start codex on billing and add pagination',
      'SEND_AGENT_INSTRUCTION',
      { target: 'codex', project: 'billing', instruction: 'add pagination', newSession: true },
    ],
  ])('%s → %s', (text, intent, slots) => {
    expect(parseIntent(text)).toEqual({ intent, slots });
  });

  it('keeps "stop focus mode" a focus command, not a cancel', () => {
    expect(parseIntent('stop focus mode')).toEqual({
      intent: 'ENABLE_FOCUS_MODE',
      slots: { on: false },
    });
  });

  it('keeps the speaker casing in prompts and task titles, not in targets', () => {
    expect(parseIntent('Tell Claude in VibeOS to rename getUserID')).toEqual({
      intent: 'SEND_AGENT_INSTRUCTION',
      slots: { target: 'claude', project: 'vibeos', instruction: 'rename getUserID' },
    });
    expect(parseIntent('Create a task to bump TypeScript')?.slots.instruction).toBe(
      'bump TypeScript',
    );
  });

  it('respond() never treats a spoken yes as confirmation and stops speech on cancel', () => {
    expect(respond({ intent: 'CONFIRM', slots: {} }, [], now).speech).toBe(
      'Press A on the device to confirm.',
    );
    expect(respond({ intent: 'CANCEL', slots: {} }, [], now).deviceAction).toEqual({
      type: 'stop_speech',
    });
    expect(
      respond({ intent: 'HANDOFF_SESSION', slots: { target: 'x', agent: 'codex' } }, [], now),
    ).toMatchObject({ supported: false, requiresConfirmation: true });
  });
});

describe('conversation context', () => {
  it('classifies commands, questions, small talk and unknown input', () => {
    const s = emptyConversation(now);
    expect(resolveUtterance('what are my agents doing?', s).kind).toBe('question');
    expect(resolveUtterance('mute notifications', s).kind).toBe('command');
    expect(resolveUtterance('tell codex to run lint', s).kind).toBe('command');
    expect(resolveUtterance('thanks', s)).toEqual({
      kind: 'conversation',
      intent: null,
      reply: "You're welcome.",
    });
    expect(resolveUtterance('order a pizza', s)).toEqual({ kind: 'unknown', intent: null });
    expect(resolveUtterance('yes', s).kind).toBe('confirm');
    expect(resolveUtterance('cancel', s).kind).toBe('cancel');
  });

  it('answers follow-ups with the previous intent and a new target', () => {
    const s = stateAfter({ intent: 'GET_SESSION_DETAILS', slots: { target: 'vibeos' } });
    expect(resolveUtterance('and billing?', s)).toEqual({
      kind: 'question',
      intent: { intent: 'GET_SESSION_DETAILS', slots: { target: 'billing' } },
    });
    const status = stateAfter({ intent: 'GET_AGENT_STATUS', slots: {} });
    expect(resolveUtterance('what about codex', status).intent).toEqual({
      intent: 'GET_SESSION_DETAILS',
      slots: { target: 'codex' },
    });
  });

  it('applies corrections to agent instructions', () => {
    const s = stateAfter({
      intent: 'SEND_AGENT_INSTRUCTION',
      slots: { target: 'claude', instruction: 'run the tests', project: 'web' },
    });
    expect(resolveUtterance('no, I meant codex', s)).toEqual({
      kind: 'correction',
      intent: {
        intent: 'SEND_AGENT_INSTRUCTION',
        slots: { target: 'codex', instruction: 'run the tests', project: 'web' },
      },
    });
    expect(resolveUtterance('not that one, the billing project', s).intent?.slots).toMatchObject({
      target: 'claude',
      project: 'billing',
    });
    expect(resolveUtterance('no, show attention', s)).toEqual({
      kind: 'correction',
      intent: { intent: 'GET_ATTENTION_QUEUE', slots: {} },
    });
    expect(resolveUtterance('no', s)).toEqual({
      kind: 'cancel',
      intent: { intent: 'CANCEL', slots: {} },
    });
  });

  it('forgets context after the TTL and keeps only the last turns', () => {
    const s = stateAfter({ intent: 'GET_SESSION_DETAILS', slots: { target: 'vibeos' } });
    expect(freshContext(s, after(60_000))).toBe(s);
    const stale = freshContext(s, after(3 * 60_000));
    expect(stale.lastIntent).toBeUndefined();
    expect(resolveUtterance('and billing?', stale).kind).toBe('unknown');

    let st = emptyConversation(now);
    for (let i = 0; i < 9; i += 1) st = remember(st, { text: `t${i}`, speech: 's' }, now);
    expect(st.turns.map((t) => t.text)).toEqual(['t3', 't4', 't5', 't6', 't7', 't8']);
  });

  it('tracks the pending action and keeps the topic across confirm/cancel turns', () => {
    const topic: VoiceIntent = { intent: 'GET_SESSION_DETAILS', slots: { target: 'x' } };
    let s = remember(emptyConversation(now), { intent: topic, speech: 'a' }, now, {
      pendingActionId: 'act1',
    });
    expect(s.pendingActionId).toBe('act1');
    s = remember(s, { intent: { intent: 'CANCEL', slots: {} }, speech: 'Cancelled.' }, now, {
      pendingActionId: null,
    });
    expect(s.pendingActionId).toBeUndefined();
    expect(s.lastIntent).toEqual(topic);
  });
});

describe('WAV parsing', () => {
  it('reads PCM headers and rejects other data', () => {
    const wav = pcmWav(new Int16Array(16000), 16000);
    expect(parseWavHeader(wav)).toEqual({
      channels: 1,
      sampleRate: 16000,
      bitsPerSample: 16,
      dataBytes: 32000,
      durationMs: 1000,
    });
    expect(
      parseWavHeader(new TextEncoder().encode('not a wav file at all, definitely not one')),
    ).toBeNull();
    expect(parseWavHeader(new Uint8Array(10))).toBeNull();
  });
});
