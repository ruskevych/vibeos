import { z } from 'zod';

/** Normalized session statuses. Adapters must map agent-specific states onto these. */
export const SESSION_STATUSES = [
  'starting',
  'working',
  'waiting_for_input',
  'waiting_for_approval',
  'completed',
  'failed',
  'interrupted',
  'idle',
  'unknown',
] as const;
export type SessionStatus = (typeof SESSION_STATUSES)[number];

/**
 * Normalized event types. Agent-agnostic: never add a type that only makes sense for one agent.
 * Payload conventions (all optional): `text` (prompt/task), `summary` (short human description),
 * `tool`, `message`, `status` (for status.changed), `reason`, `cwd`, `next` (turn.completed: the
 * prompt the agent suggests the user sends next, ADR-036).
 */
export const EVENT_TYPES = [
  'session.started',
  'session.ended',
  'prompt.submitted',
  'turn.started',
  'turn.completed',
  'turn.failed',
  'turn.interrupted',
  'tool.started',
  'tool.completed',
  'tool.failed',
  'approval.requested',
  'approval.resolved',
  'input.requested',
  'status.changed',
  'notification',
  'error',
] as const;
export type EventType = (typeof EVENT_TYPES)[number];

/** Known agents. Adapters for new agents add an id here; the format is enforced by the schema. */
export const KNOWN_AGENTS = ['claude-code', 'codex'] as const;

export const agentEventSchema = z.object({
  id: z.string().min(1).max(200),
  agent: z.string().regex(/^[a-z0-9][a-z0-9-]{0,39}$/, 'agent must be a lowercase slug'),
  sessionId: z.string().min(1).max(200),
  project: z.string().max(200),
  eventType: z.enum(EVENT_TYPES),
  timestamp: z.iso.datetime({ offset: true }),
  payload: z.record(z.string(), z.unknown()),
});
export type AgentEvent = z.infer<typeof agentEventSchema>;

/** An event as stored by the server: adds a monotonically increasing sequence number. */
export type StoredEvent = AgentEvent & { seq: number };

export const ATTENTION_KINDS = ['approval', 'input', 'error', 'review'] as const;
export type AttentionKind = (typeof ATTENTION_KINDS)[number];

export interface Attention {
  kind: AttentionKind;
  reason: string;
  since: string;
}

export interface Session {
  /** `${agent}:${sessionId}` — unique across agents. */
  key: string;
  agent: string;
  sessionId: string;
  project: string;
  status: SessionStatus;
  currentTask: string | null;
  lastAction: string | null;
  attention: Attention | null;
  startedAt: string;
  lastActivityAt: string;
  endedAt: string | null;
  eventCount: number;
  /** Suggested next prompt from the last completed turn, until anything else happens (ADR-036). */
  suggestion?: string | null;
}

export function sessionKey(agent: string, sessionId: string): string {
  return `${agent}:${sessionId}`;
}

/** Truncate free text before storing/displaying it. Keeps payloads small and limits leakage. */
const SECRET_PATTERN =
  /\b([A-Za-z0-9_]*(?:token|secret|password|passwd|api[_-]?key)[A-Za-z0-9_]*)=\S+/gi;

/** Redact obvious `NAME=value` secrets before anything is stored. */
export function redact(text: string): string {
  return text.replace(SECRET_PATTERN, '$1=***');
}

export function truncate(text: string, max = 200): string {
  const oneLine = text.replace(/\s+/g, ' ').trim();
  return oneLine.length <= max ? oneLine : `${oneLine.slice(0, max - 1)}…`;
}
