import type { VoiceIntent, VoiceIntentName } from './intents.ts';
import { parseIntent } from './parse.ts';

/**
 * Short conversational context for the voice gateway (ADR-020). Pure: the server keeps one
 * `ConversationState` per device in memory and passes it in.
 */
export const CONTEXT_TTL_MS = 2 * 60 * 1000;
export const MAX_TURNS = 6;

export type UtteranceKind =
  'command' | 'question' | 'conversation' | 'confirm' | 'cancel' | 'correction' | 'unknown';

export interface Turn {
  at: string;
  text?: string;
  intent?: VoiceIntent;
  speech: string;
}

export interface ConversationState {
  turns: Turn[];
  /** Last intent that can be followed up or corrected. */
  lastIntent?: VoiceIntent;
  /** Pending action created by the last turn (cancel targets it). */
  pendingActionId?: string;
  updatedAt: string;
}

export interface Resolution {
  kind: UtteranceKind;
  intent: VoiceIntent | null;
  /** Direct reply for small talk (no intent). */
  reply?: string;
}

const QUESTION_INTENTS: ReadonlySet<VoiceIntentName> = new Set([
  'GET_AGENT_STATUS',
  'GET_SESSION_DETAILS',
  'GET_ATTENTION_QUEUE',
  'SUMMARIZE_ACTIVITY',
  'LIST_TASKS',
  'CHECK_SLACK',
]);
/** Intents whose `target` (or agent/project) a follow-up or correction may replace. */
const RETARGETABLE: ReadonlySet<VoiceIntentName> = new Set([
  'GET_SESSION_DETAILS',
  'SWITCH_SESSION',
  'SEND_AGENT_INSTRUCTION',
  'HANDOFF_SESSION',
]);
const AGENTS = /^(claude|codex)$/;

function normalize(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s'-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function cleanTarget(text: string): string {
  return text
    .replace(/^(i meant|i mean|meant|the|that|this)\s+/g, '')
    .replace(/^(the|that|this)\s+/, '')
    .replace(/\s+(one|project|session|instead|please)$/g, '')
    .trim();
}

export function emptyConversation(now: Date): ConversationState {
  return { turns: [], updatedAt: now.toISOString() };
}

/** Context older than the TTL is forgotten (a follow-up two minutes later is a new topic). */
export function freshContext(state: ConversationState | undefined, now: Date): ConversationState {
  if (!state || now.getTime() - Date.parse(state.updatedAt) > CONTEXT_TTL_MS)
    return emptyConversation(now);
  return state;
}

function retarget(prev: VoiceIntent, target: string): VoiceIntent {
  const slots = { ...prev.slots };
  if (prev.intent === 'SEND_AGENT_INSTRUCTION') {
    if (AGENTS.test(target)) slots.target = target;
    else slots.project = target;
  } else if (prev.intent === 'HANDOFF_SESSION') {
    if (AGENTS.test(target)) slots.agent = target;
    else slots.target = target;
  } else {
    slots.target = target;
  }
  return { intent: prev.intent, slots };
}

function kindOf(intent: VoiceIntent, text: string): UtteranceKind {
  if (intent.intent === 'CONFIRM') return 'confirm';
  if (intent.intent === 'CANCEL') return 'cancel';
  if (QUESTION_INTENTS.has(intent.intent) || /\?\s*$/.test(text)) return 'question';
  return 'command';
}

/**
 * Turn an utterance into an intent using the conversation so far: follow-ups ("and Codex?",
 * "what about billing"), corrections ("no, I meant the web one"), confirm/cancel and small talk.
 */
export function resolveUtterance(text: string, state: ConversationState): Resolution {
  const t = normalize(text).replace(/^(hey |ok |okay )?vibe(os)?\s*/, '');
  const prev = state.lastIntent;

  const correction = /^(no|nope|not that( one)?|wrong one|i meant|i mean)\b[, ]*(.*)$/.exec(t);
  if (correction && prev) {
    const rest = correction[3]!.trim();
    const parsed = rest ? parseIntent(rest) : null;
    if (parsed && parsed.intent !== 'CONFIRM' && parsed.intent !== 'CANCEL')
      return { kind: 'correction', intent: parsed };
    const target = cleanTarget(rest);
    if (target && RETARGETABLE.has(prev.intent))
      return { kind: 'correction', intent: retarget(prev, target) };
    if (target && prev.intent === 'GET_AGENT_STATUS')
      return { kind: 'correction', intent: { intent: 'GET_SESSION_DETAILS', slots: { target } } };
    if (!rest) return { kind: 'cancel', intent: { intent: 'CANCEL', slots: {} } };
  }

  const followUp = /^(and|what about|how about|and what about) (.+)$/.exec(t);
  if (followUp && prev) {
    const target = cleanTarget(followUp[2]!);
    if (RETARGETABLE.has(prev.intent)) {
      const intent = retarget(prev, target);
      return { kind: kindOf(intent, text), intent };
    }
    const intent: VoiceIntent = { intent: 'GET_SESSION_DETAILS', slots: { target } };
    return { kind: 'question', intent };
  }

  const intent = parseIntent(text);
  if (intent) return { kind: kindOf(intent, text), intent };

  if (/^(hi|hello|hey|good (morning|afternoon|evening))\b/.test(t))
    return { kind: 'conversation', intent: null, reply: 'Hi. Ask me what your agents are doing.' };
  if (/^(thanks|thank you|cheers|great|perfect|cool|nice)\b/.test(t))
    return { kind: 'conversation', intent: null, reply: "You're welcome." };
  if (/^(help|what can you do)\b/.test(t))
    return {
      kind: 'conversation',
      intent: null,
      reply: 'Ask for status, attention, Slack or tasks, or tell Claude or Codex what to do.',
    };
  return { kind: 'unknown', intent: null };
}

/** Record a finished turn. Keeps the last MAX_TURNS turns. */
export function remember(
  state: ConversationState,
  turn: Omit<Turn, 'at'>,
  now: Date,
  extra: { pendingActionId?: string | null } = {},
): ConversationState {
  const keepIntent =
    turn.intent && turn.intent.intent !== 'CONFIRM' && turn.intent.intent !== 'CANCEL';
  const pending =
    extra.pendingActionId === null ? undefined : (extra.pendingActionId ?? state.pendingActionId);
  return {
    turns: [...state.turns, { ...turn, at: now.toISOString() }].slice(-MAX_TURNS),
    lastIntent: keepIntent ? turn.intent : state.lastIntent,
    pendingActionId: pending,
    updatedAt: now.toISOString(),
  };
}
