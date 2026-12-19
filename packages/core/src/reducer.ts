import type { AgentEvent, Attention, AttentionKind, Session, SessionStatus } from './model.ts';
import { SESSION_STATUSES, sessionKey } from './model.ts';

function str(value: unknown): string | null {
  return typeof value === 'string' && value.length > 0 ? value : null;
}

function attention(kind: AttentionKind, reason: string, since: string): Attention {
  return { kind, reason, since };
}

const RUNNING: ReadonlySet<SessionStatus> = new Set([
  'starting',
  'working',
  'waiting_for_input',
  'waiting_for_approval',
]);

/**
 * Pure state transition: apply one normalized event to a session.
 * This is the single place where status and attention semantics live.
 */
export function applyEvent(prev: Session | undefined, event: AgentEvent): Session {
  const s: Session = prev
    ? { ...prev }
    : {
        key: sessionKey(event.agent, event.sessionId),
        agent: event.agent,
        sessionId: event.sessionId,
        project: event.project,
        status: 'unknown',
        currentTask: null,
        lastAction: null,
        attention: null,
        startedAt: event.timestamp,
        lastActivityAt: event.timestamp,
        endedAt: null,
        eventCount: 0,
        suggestion: null,
      };

  s.eventCount += 1;
  if (event.timestamp > s.lastActivityAt) s.lastActivityAt = event.timestamp;
  if (event.project) s.project = event.project;

  const p = event.payload;
  const summary = str(p.summary) ?? str(p.message) ?? str(p.tool);
  const ts = event.timestamp;
  // A suggestion answers the turn that just ended: any new activity makes it stale (ADR-036).
  if (event.eventType !== 'notification' && event.eventType !== 'status.changed') {
    s.suggestion = null;
  }

  switch (event.eventType) {
    case 'session.started':
      s.status = 'starting';
      s.endedAt = null;
      s.attention = null;
      break;
    case 'prompt.submitted':
      s.status = 'working';
      s.currentTask = str(p.text) ?? s.currentTask;
      s.attention = null;
      s.endedAt = null;
      break;
    case 'turn.started':
    case 'tool.started':
    case 'tool.completed':
    case 'approval.resolved':
      s.status = 'working';
      s.attention = null;
      if (summary) s.lastAction = summary;
      break;
    case 'tool.failed':
      s.status = 'working';
      s.attention = null;
      s.lastAction = `failed: ${summary ?? 'tool'}`;
      break;
    case 'approval.requested':
      s.status = 'waiting_for_approval';
      s.attention = attention('approval', summary ?? 'Approval requested', ts);
      break;
    case 'input.requested':
      s.status = 'waiting_for_input';
      s.attention = attention('input', summary ?? 'Input requested', ts);
      break;
    case 'turn.completed':
      s.status = 'completed';
      s.attention = attention('review', summary ?? 'Turn completed', ts);
      s.suggestion = str(p.next);
      break;
    case 'turn.failed':
    case 'error':
      s.status = 'failed';
      s.attention = attention('error', summary ?? 'Failed', ts);
      break;
    case 'turn.interrupted':
      s.status = 'interrupted';
      s.attention = null;
      break;
    case 'status.changed': {
      const next = p.status;
      if (typeof next === 'string' && (SESSION_STATUSES as readonly string[]).includes(next)) {
        s.status = next as SessionStatus;
      }
      break;
    }
    case 'notification':
      if (summary) s.lastAction = summary;
      break;
    case 'session.ended':
      s.endedAt = ts;
      if (RUNNING.has(s.status)) s.status = 'interrupted';
      s.attention = null;
      break;
  }
  return s;
}
