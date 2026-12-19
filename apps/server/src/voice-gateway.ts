import type { PendingAction, Session } from '@vibeos/core';
import { attentionQueue, isActive, truncate } from '@vibeos/core';
import type { ConversationState, DeviceAction, UtteranceKind, VoiceIntent } from '@vibeos/voice';
import {
  agentName,
  COMMIT_PROMPT,
  freshContext,
  remember,
  resolveUtterance,
  respond,
  voiceIntentSchema,
} from '@vibeos/voice';
import type { Orchestrator } from './orchestrator.ts';
import { OrchestrationError } from './orchestrator.ts';

export interface ConverseRequest {
  text?: string;
  sessionKey?: string;
  intent?: unknown;
  /** The user interrupted playback (e.g. pressed a button while the device was speaking). */
  interrupt?: boolean;
}

export interface ConverseResponse {
  understood: boolean;
  kind: UtteranceKind | 'interrupt';
  speech: string;
  intent?: VoiceIntent['intent'];
  deviceAction?: DeviceAction;
  /** Set when an execute action awaits a button press on the device or the dashboard. */
  pendingAction?: { id: string; preview: string; expiresAt: string };
  supported: boolean;
  requiresConfirmation: boolean;
}

const AGENT_IDS: Record<string, string> = { claude: 'claude-code', codex: 'codex' };
/** Do not resume a turn or dialog already in progress in the user's window. */
export const BUSY = new Set(['starting', 'working', 'waiting_for_approval', 'waiting_for_input']);
const NUMBER_WORDS = [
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
const n = (x: number) => NUMBER_WORDS[x] ?? String(x);

/**
 * Voice gateway (ADR-020): keeps a short per-device conversation, resolves follow-ups and
 * corrections, answers read intents from session state, creates proposed tasks, runs the Slack
 * check, and turns agent instructions into pending actions that need a button press.
 */
export class VoiceGateway {
  readonly #orch: Orchestrator;
  readonly #now: () => Date;
  readonly #contexts = new Map<string, ConversationState>();

  constructor(orch: Orchestrator, now: () => Date) {
    this.#orch = orch;
    this.#now = now;
  }

  context(deviceId: string): ConversationState | undefined {
    return this.#contexts.get(deviceId);
  }

  async converse(deviceId: string, req: ConverseRequest): Promise<ConverseResponse> {
    const now = this.#now();
    let state = freshContext(this.#contexts.get(deviceId), now);
    // Drop stale entries so the map cannot grow without bound.
    for (const [id, s] of this.#contexts) if (freshContext(s, now) !== s) this.#contexts.delete(id);

    if (req.interrupt) {
      this.#contexts.set(deviceId, state);
      return {
        understood: true,
        kind: 'interrupt',
        speech: '',
        deviceAction: { type: 'stop_speech' },
        supported: true,
        requiresConfirmation: false,
      };
    }

    let kind: UtteranceKind;
    let intent: VoiceIntent | null;
    let reply: string | undefined;
    if (req.intent !== undefined) {
      const parsed = voiceIntentSchema.safeParse(req.intent);
      if (!parsed.success) throw new OrchestrationError('invalid intent');
      intent = parsed.data;
      kind =
        intent.intent === 'CONFIRM' ? 'confirm' : intent.intent === 'CANCEL' ? 'cancel' : 'command';
    } else {
      const text = String(req.text ?? '').slice(0, 500);
      ({ kind, intent, reply } = resolveUtterance(text, state));
      // Answer to "Which project?": a bare project name completes the previous instruction.
      const prev = state.lastIntent;
      const lastSpeech = state.turns.at(-1)?.speech ?? '';
      if (
        !intent &&
        prev?.intent === 'SEND_AGENT_INSTRUCTION' &&
        !prev.slots.project &&
        lastSpeech.endsWith('Which project?') &&
        text.trim()
      ) {
        intent = {
          intent: prev.intent,
          slots: { ...prev.slots, project: text.trim().toLowerCase() },
        };
        kind = 'correction';
      }
    }

    let res: ConverseResponse;
    if (!intent) {
      res = {
        understood: kind === 'conversation',
        kind,
        speech: reply ?? "Sorry, I didn't get that.",
        supported: kind === 'conversation',
        requiresConfirmation: false,
      };
    } else {
      res = { kind, ...(await this.#handle(intent, state, req.sessionKey)) };
    }

    const pendingId =
      intent?.intent === 'CANCEL' ? null : res.pendingAction ? res.pendingAction.id : undefined;
    state = remember(
      state,
      { text: req.text, intent: intent ?? undefined, speech: res.speech },
      now,
      {
        pendingActionId: pendingId,
      },
    );
    this.#contexts.set(deviceId, state);
    return res;
  }

  async #handle(
    intent: VoiceIntent,
    state: ConversationState,
    sessionKey?: string,
  ): Promise<Omit<ConverseResponse, 'kind'>> {
    const base = {
      understood: true,
      intent: intent.intent,
      supported: true,
      requiresConfirmation: false,
    };
    const sessions = this.#orch.reader.listSessions();
    switch (intent.intent) {
      case 'CANCEL': {
        let speech = 'Okay.';
        if (state.pendingActionId) {
          try {
            this.#orch.cancel(state.pendingActionId, 'voice');
            speech = 'Cancelled.';
          } catch {
            // already confirmed, expired or cancelled
          }
        }
        return { ...base, speech, deviceAction: { type: 'stop_speech' } };
      }
      case 'CONFIRM': {
        const pending = state.pendingActionId
          ? this.#orch.actions.get(state.pendingActionId, this.#now())
          : undefined;
        if (pending?.status !== 'pending')
          return { ...base, speech: 'There is nothing to confirm.' };
        return this.#askConfirm(base, pending, `Hold B to confirm: ${pending.preview}.`);
      }
      case 'CHECK_SLACK':
        return { ...base, ...(await this.#checkSlack()) };
      case 'CREATE_TASK': {
        const title = intent.slots.instruction?.trim();
        if (!title) return { ...base, speech: 'What should the task be?' };
        try {
          const { task, duplicate } = this.#orch.createTask({
            title: title.charAt(0).toUpperCase() + title.slice(1),
            source: { integration: 'voice' },
          });
          return {
            ...base,
            speech: duplicate
              ? `That's already a task: ${truncate(task.title, 60)}.`
              : `Proposed a task: ${truncate(task.title, 60)}. Approve it on the dashboard.`,
          };
        } catch {
          return { ...base, speech: 'That task title is too short.' };
        }
      }
      case 'LIST_TASKS': {
        const open = this.#orch.tasks
          .list({ limit: 500 })
          .filter((t) => t.approvalStatus !== 'rejected' && t.executionStatus !== 'done');
        const proposed = open.filter((t) => t.approvalStatus === 'proposed');
        const approved = open.filter((t) => t.approvalStatus === 'approved');
        if (open.length === 0) return { ...base, speech: 'You have no open tasks.' };
        const top = [...open].sort((a, b) => rank(a.priority) - rank(b.priority))[0]!;
        return {
          ...base,
          speech: `${n(proposed.length)} proposed and ${n(approved.length).toLowerCase()} approved. Top: ${truncate(top.title, 60)}.`,
        };
      }
      case 'COMMIT_CHANGES': {
        const session = sessions.find((s) => s.key === sessionKey);
        if (!session)
          return {
            ...base,
            supported: false,
            speech: 'Select a session first, then say yes commit.',
          };
        if (BUSY.has(session.status))
          return {
            ...base,
            supported: false,
            speech: `${session.project} is busy. Try when it is done.`,
          };
        return this.#propose(base, 'agent.send_message', {
          agent: session.agent,
          sessionId: session.sessionId,
          prompt: COMMIT_PROMPT,
        });
      }
      case 'SEND_AGENT_INSTRUCTION':
        return this.#instruct(base, intent);
      case 'HANDOFF_SESSION':
        return this.#handoff(base, intent, sessions);
      default:
        return { understood: true, ...respond(intent, sessions, this.#now()) };
    }
  }

  #askConfirm(
    base: Omit<ConverseResponse, 'kind' | 'speech'>,
    action: PendingAction,
    speech: string,
  ): Omit<ConverseResponse, 'kind'> {
    return {
      ...base,
      speech,
      requiresConfirmation: true,
      deviceAction: { type: 'confirm_action', actionId: action.id, preview: action.preview },
      pendingAction: { id: action.id, preview: action.preview, expiresAt: action.expiresAt },
    };
  }

  #propose(
    base: Omit<ConverseResponse, 'kind' | 'speech'>,
    capability: string,
    params: Record<string, unknown>,
  ): Omit<ConverseResponse, 'kind'> {
    try {
      const action = this.#orch.propose(capability, params, 'voice');
      return this.#askConfirm(base, action, `${action.preview}. Hold B to confirm.`);
    } catch (err) {
      const message = err instanceof OrchestrationError ? err.message : 'That failed.';
      return { ...base, supported: false, speech: `I can't do that: ${message}.` };
    }
  }

  #instruct(
    base: Omit<ConverseResponse, 'kind' | 'speech'>,
    intent: VoiceIntent,
  ): Omit<ConverseResponse, 'kind'> {
    const agent = AGENT_IDS[intent.slots.target ?? ''];
    const prompt = intent.slots.instruction?.trim();
    if (!agent || !prompt) return { ...base, speech: 'Tell me which agent and what to do.' };
    const project = intent.slots.project;
    if (!intent.slots.newSession) {
      const now = this.#now();
      const existing = this.#orch.reader
        .listSessions()
        .filter((s) => s.agent === agent && !s.endedAt && isActive(s, now))
        .filter((s) => !project || s.project.toLowerCase().includes(project.toLowerCase()));
      if (existing[0])
        return this.#propose(base, 'agent.send_message', {
          agent,
          sessionId: existing[0].sessionId,
          prompt,
        });
    }
    if (!project) return { ...base, speech: `Start ${agentName(agent)} where? Which project?` };
    return this.#propose(base, 'agent.create_session', { agent, project, prompt });
  }

  #handoff(
    base: Omit<ConverseResponse, 'kind' | 'speech'>,
    intent: VoiceIntent,
    sessions: Session[],
  ): Omit<ConverseResponse, 'kind'> {
    const toAgent = AGENT_IDS[intent.slots.agent ?? ''];
    const q = (intent.slots.target ?? '').toLowerCase();
    if (!toAgent || !q) return { ...base, speech: 'Hand off which session to which agent?' };
    const from = [...attentionQueue(sessions), ...sessions].find(
      (s) =>
        s.agent !== toAgent &&
        (s.project.toLowerCase().includes(q) || agentName(s.agent).toLowerCase() === q),
    );
    if (!from) return { ...base, speech: `I can't find a session for ${intent.slots.target}.` };
    return this.#propose(base, 'agent.handoff', { fromSessionKey: from.key, toAgent });
  }

  async #checkSlack(): Promise<{ speech: string; supported?: boolean }> {
    const status = await this.#orch.slackStatus();
    if (!status.configured) return { speech: 'Slack is not set up.', supported: false };
    if (!status.connected)
      return { speech: 'Slack is not connected. Connect it on the dashboard.', supported: false };
    try {
      const { result, proposed } = await this.#orch.slackTriage();
      if (proposed.length === 0)
        return { speech: `I checked ${n(result.channels).toLowerCase()} channels. No new tasks.` };
      const first = truncate(proposed[0]!.title, 60);
      const count =
        proposed.length === 1
          ? 'one possible task'
          : `${n(proposed.length).toLowerCase()} possible tasks`;
      return {
        speech: `I found ${count} in Slack. First: ${first}. Review them on the dashboard.`,
      };
    } catch (err) {
      return {
        speech: `Slack check failed: ${truncate((err as Error).message, 80)}.`,
        supported: false,
      };
    }
  }
}

function rank(p: string): number {
  return p === 'high' ? 0 : p === 'normal' ? 1 : 2;
}
