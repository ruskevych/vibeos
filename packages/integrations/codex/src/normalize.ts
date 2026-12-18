/**
 * Map Codex app-server JSON-RPC notifications / server requests to normalized events.
 *
 * STATUS: written against the public app-server docs (Dec 2026), NOT yet verified against
 * `codex app-server generate-ts` output or a live server. See docs/integrations/codex.md.
 * Unknown or uninteresting messages return null (deltas, reasoning, agent messages).
 */
import { createHash } from 'node:crypto';
import type { AgentEvent, EventType, SessionStatus } from '@vibeos/core';
import { truncate } from '@vibeos/core';

export const AGENT_ID = 'codex';

export interface RpcMessage {
  id?: number | string;
  method: string;
  params?: unknown;
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === 'object' ? (v as Obj) : {});
const str = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined);

function describeItem(item: Obj): string | null {
  switch (item.type) {
    case 'commandExecution':
      return truncate(`Run: ${str(item.command) ?? 'command'}`, 120);
    case 'fileChange':
      return 'Edit files';
    case 'mcpToolCall':
      return truncate(`MCP: ${str(item.tool) ?? str(item.server) ?? 'tool'}`, 120);
    case 'webSearch':
      return 'Web search';
    default:
      return null;
  }
}

/** Map app-server thread status objects onto normalized statuses. */
export function mapThreadStatus(status: unknown): SessionStatus | null {
  const s = obj(status);
  const type = str(s.type) ?? str(status);
  if (type === 'idle') return 'idle';
  if (type === 'systemError') return 'failed';
  if (type === 'active') {
    const flags = Array.isArray(s.activeFlags) ? s.activeFlags : [];
    return flags.includes('waitingOnApproval') ? 'waiting_for_approval' : 'working';
  }
  return null;
}

function classify(
  msg: RpcMessage,
): { threadId?: string; type: EventType; payload: Obj; key?: string } | null {
  const p = obj(msg.params);
  const threadId = str(p.threadId);
  const turn = obj(p.turn);
  const item = obj(p.item);
  switch (msg.method) {
    case 'thread/started': {
      const thread = obj(p.thread);
      return {
        threadId: str(thread.id),
        type: 'session.started',
        payload: { summary: str(thread.preview) },
      };
    }
    case 'thread/closed':
      return { threadId, type: 'session.ended', payload: {} };
    case 'turn/started':
      return { threadId, type: 'turn.started', payload: {}, key: str(turn.id) };
    case 'turn/completed': {
      const status = str(turn.status);
      const type: EventType =
        status === 'interrupted'
          ? 'turn.interrupted'
          : status === 'failed'
            ? 'turn.failed'
            : 'turn.completed';
      const error = str(obj(turn.error).message);
      return {
        threadId,
        type,
        payload: { status, summary: error ? truncate(error, 160) : undefined },
        key: str(turn.id),
      };
    }
    case 'item/started':
    case 'item/completed': {
      const summary = describeItem(item);
      if (!summary) return null;
      const failed = ['failed', 'declined'].includes(str(item.status) ?? '');
      const type: EventType =
        msg.method === 'item/started' ? 'tool.started' : failed ? 'tool.failed' : 'tool.completed';
      return { threadId, type, payload: { tool: item.type, summary }, key: str(item.id) };
    }
    case 'item/commandExecution/requestApproval':
      return {
        threadId,
        type: 'approval.requested',
        payload: {
          summary: truncate(`Run: ${str(p.command) ?? 'command'}`, 120),
          reason: str(p.reason),
        },
        key: str(p.itemId),
      };
    case 'item/fileChange/requestApproval':
      return {
        threadId,
        type: 'approval.requested',
        payload: { summary: 'Apply file changes', reason: str(p.reason) },
        key: str(p.itemId),
      };
    case 'serverRequest/resolved':
      return { threadId, type: 'approval.resolved', payload: {} };
    case 'thread/status/changed': {
      const status = mapThreadStatus(p.status);
      return status ? { threadId, type: 'status.changed', payload: { status } } : null;
    }
    case 'error': {
      const message = truncate(str(obj(p.error).message) ?? 'error', 160);
      return {
        threadId,
        type: p.willRetry === true ? 'notification' : 'error',
        payload: { summary: message, message },
      };
    }
    default:
      return null;
  }
}

/**
 * @param projectFor resolves a thread id to a project name (the client tracks thread cwd).
 */
export function normalizeCodexMessage(
  msg: RpcMessage,
  receivedAt: Date,
  projectFor: (threadId: string) => string = () => '',
): AgentEvent | null {
  const c = classify(msg);
  if (!c?.threadId) return null;
  const suffix =
    c.key ??
    createHash('sha256')
      .update(JSON.stringify(msg.params ?? null))
      .digest('hex')
      .slice(0, 16);
  return {
    id: `${AGENT_ID}:${c.threadId}:${msg.method}:${suffix}`,
    agent: AGENT_ID,
    sessionId: c.threadId,
    project: projectFor(c.threadId),
    eventType: c.type,
    timestamp: receivedAt.toISOString(),
    payload: Object.fromEntries(
      Object.entries({ ...c.payload, method: msg.method }).filter(([, v]) => v !== undefined),
    ),
  };
}
