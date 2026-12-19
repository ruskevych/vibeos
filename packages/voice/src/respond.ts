import type { Session } from '@vibeos/core';
import { attentionQueue, isActive, truncate } from '@vibeos/core';
import type { VoiceIntent, VoiceResponse } from './intents.ts';

const AGENT_NAMES: Record<string, string> = { 'claude-code': 'Claude', codex: 'Codex' };
const NUMBERS = [
  'No',
  'One',
  'Two',
  'Three',
  'Four',
  'Five',
  'Six',
  'Seven',
  'Eight',
  'Nine',
  'Ten',
];
const RECENT_MS = 60 * 60 * 1000;

export function agentName(agent: string): string {
  return AGENT_NAMES[agent] ?? agent;
}

/** "Two agents", "One agent" — words read better through TTS than digits. */
function count(n: number, noun: string): string {
  return `${NUMBERS[n] ?? String(n)} ${noun}${n === 1 ? '' : 's'}`;
}

function describe(s: Session): string {
  return `${agentName(s.agent)} on ${s.project || 'an unknown project'}`;
}

const ATTENTION_PHRASE = {
  approval: 'wants approval',
  input: 'has a question',
  error: 'failed',
  review: 'finished and awaits review',
} as const;

function findSession(
  sessions: Session[],
  target: string | undefined,
  now: Date,
): Session | undefined {
  const pool = sessions.filter((s) => isActive(s, now) || s.attention);
  if (!target) return attentionQueue(pool)[0] ?? pool[0];
  const q = target.toLowerCase();
  return pool.find(
    (s) =>
      s.project.toLowerCase() === q ||
      s.project.toLowerCase().includes(q) ||
      agentName(s.agent).toLowerCase() === q,
  );
}

function ok(
  intent: VoiceIntent['intent'],
  speech: string,
  extra: Partial<VoiceResponse> = {},
): VoiceResponse {
  return { intent, speech, supported: true, requiresConfirmation: false, ...extra };
}

/**
 * Answer a voice intent from current session state. Pure and side-effect free: it never changes
 * agent state. Device actions are UI-only and applied by the client.
 */
export function respond(intent: VoiceIntent, sessions: Session[], now: Date): VoiceResponse {
  const active = sessions.filter((s) => isActive(s, now));
  const queue = attentionQueue(sessions);

  switch (intent.intent) {
    case 'GET_AGENT_STATUS': {
      if (active.length === 0 && queue.length === 0)
        return ok(intent.intent, 'No agents are active.');
      const working = active.filter(
        (s) => s.status === 'working' || s.status === 'starting',
      ).length;
      const parts = [`${count(working, 'agent')} ${working === 1 ? 'is' : 'are'} working.`];
      if (queue.length === 1) parts.push(`${agentName(queue[0]!.agent)} needs your attention.`);
      else if (queue.length > 1)
        parts.push(`${count(queue.length, 'session')} need your attention.`);
      return ok(intent.intent, parts.join(' '));
    }
    case 'GET_ATTENTION_QUEUE': {
      if (queue.length === 0)
        return ok(intent.intent, 'Nothing needs your attention.', {
          deviceAction: { type: 'show_attention' },
        });
      const first = queue[0]!;
      const lead = queue.length === 1 ? '' : `${count(queue.length, 'item')} need you. First: `;
      return ok(
        intent.intent,
        `${lead}${describe(first)} ${ATTENTION_PHRASE[first.attention!.kind]}.`,
        {
          deviceAction: { type: 'show_attention' },
        },
      );
    }
    case 'GET_SESSION_DETAILS': {
      const s = findSession(sessions, intent.slots.target, now);
      if (!s)
        return ok(intent.intent, `I can't find a session for ${intent.slots.target ?? 'that'}.`);
      const task = s.currentTask ? `: ${truncate(s.currentTask, 60)}` : '.';
      return ok(intent.intent, `${describe(s)} is ${s.status.replaceAll('_', ' ')}${task}`, {
        deviceAction: { type: 'select_session', key: s.key },
      });
    }
    case 'SWITCH_SESSION': {
      const target = intent.slots.target ?? 'next';
      if (target === 'next' || target === 'previous') {
        return ok(intent.intent, target === 'next' ? 'Next session.' : 'Previous session.', {
          deviceAction: { type: 'switch_session', target },
        });
      }
      const s = findSession(sessions, target, now);
      if (!s) return ok(intent.intent, `I can't find a session for ${target}.`);
      return ok(intent.intent, `Showing ${describe(s)}.`, {
        deviceAction: { type: 'select_session', key: s.key },
      });
    }
    case 'SUMMARIZE_ACTIVITY': {
      const recent = sessions.filter(
        (s) => now.getTime() - Date.parse(s.lastActivityAt) < RECENT_MS,
      );
      if (recent.length === 0) return ok(intent.intent, 'No agent activity in the last hour.');
      const done = recent.filter((s) => s.status === 'completed');
      const failed = recent.filter((s) => s.status === 'failed').length;
      if (done.length === 1 && failed === 0 && recent.length === 1) {
        return ok(intent.intent, `${agentName(done[0]!.agent)} completed its task.`);
      }
      const parts = [`In the last hour: ${count(recent.length, 'session')} active`];
      if (done.length)
        parts.push(`${NUMBERS[done.length]?.toLowerCase() ?? done.length} completed`);
      if (failed) parts.push(`${NUMBERS[failed]?.toLowerCase() ?? failed} failed`);
      return ok(intent.intent, `${parts.join(', ')}.`);
    }
    case 'MUTE_NOTIFICATIONS': {
      const on = intent.slots.on ?? true;
      return ok(intent.intent, on ? 'Notifications muted.' : 'Notifications on.', {
        deviceAction: { type: 'mute', on },
      });
    }
    case 'ENABLE_FOCUS_MODE': {
      const on = intent.slots.on ?? true;
      return ok(
        intent.intent,
        on
          ? 'Focus mode on. Only approvals, questions and errors will alert you.'
          : 'Focus mode off.',
        {
          deviceAction: { type: 'focus', on },
        },
      );
    }
    case 'CONFIRM':
      // A spoken "yes" never confirms anything (ADR-017).
      return ok(intent.intent, 'Hold B on the device to confirm.');
    case 'CANCEL':
      return ok(intent.intent, 'Cancelled.', { deviceAction: { type: 'stop_speech' } });
    case 'SEND_AGENT_INSTRUCTION':
    case 'COMMIT_CHANGES':
    case 'HANDOFF_SESSION':
      // respond() is pure and never acts. The voice gateway (/api/voice/converse) turns these
      // into pending actions that need a button press; this stateless path never executes.
      return {
        intent: intent.intent,
        speech: 'Agent instructions need the voice gateway and a confirmation.',
        supported: false,
        requiresConfirmation: true,
      };
    case 'CHECK_SLACK':
    case 'CREATE_TASK':
    case 'LIST_TASKS':
      return {
        intent: intent.intent,
        speech: 'That needs the voice gateway.',
        supported: false,
        requiresConfirmation: false,
      };
  }
}
