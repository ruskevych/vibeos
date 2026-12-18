/**
 * Map Codex app-server JSON-RPC notifications / server requests to normalized events.
 *
 * STATUS: checked against `codex app-server generate-ts` from Codex 0.179.0 and against real
 * messages captured from a live (unauthenticated) app-server — see fixtures/. Approval and
 * user-input requests are mapped from the generated types only (not yet seen live).
 * Unknown or uninteresting messages return null (deltas, reasoning, agent messages).
 */
import { createHash } from 'node:crypto';
import { basename } from 'node:path';
import type { AgentEvent, EventType, SessionStatus } from '@vibeos/core';
import { truncate } from '@vibeos/core';

export const AGENT_ID = 'codex';

export interface RpcMessage {
  id?: number | string;
  method: string;
  params?: unknown;
  /** Present on app-server notifications (Unix ms). */
  emittedAtMs?: number;
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === 'object' ? (v as Obj) : {});
const str = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined);

interface Classified {
  threadId?: string;
  type: EventType;
  payload: Obj;
  key?: string;
  cwd?: string;
}

function describeItem(item: Obj): string | null {
  switch (item.type) {
    case 'commandExecution':
      return truncate(`Run: ${str(item.command) ?? 'command'}`, 120);
    case 'fileChange':
      return 'Edit files';
    case 'mcpToolCall':
      return truncate(`MCP: ${str(item.server) ?? '?'}/${str(item.tool) ?? 'tool'}`, 120);
    case 'webSearch':
      return 'Web search';
    default:
      return null;
  }
}

/**
 * Map ThreadStatus onto normalized statuses. `idle` and `notLoaded` return null on purpose: a
 * thread goes idle after every turn, and turn/completed already carries completed/failed.
 */
export function mapThreadStatus(status: unknown): SessionStatus | null {
  const s = obj(status);
  if (s.type === 'systemError') return 'failed';
  if (s.type === 'active') {
    const flags = Array.isArray(s.activeFlags) ? s.activeFlags : [];
    if (flags.includes('waitingOnApproval')) return 'waiting_for_approval';
    if (flags.includes('waitingOnUserInput')) return 'waiting_for_input';
    return 'working';
  }
  return null;
}

function classify(msg: RpcMessage): Classified | null {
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
        cwd: str(thread.cwd),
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
        key: str(p.approvalId) ?? str(p.itemId),
      };
    case 'item/fileChange/requestApproval':
      return {
        threadId,
        type: 'approval.requested',
        payload: { summary: 'Apply file changes', reason: str(p.reason) },
        key: str(p.itemId),
      };
    case 'item/permissions/requestApproval':
      return {
        threadId,
        type: 'approval.requested',
        payload: { summary: 'Grant extra permissions', reason: str(p.reason) },
        key: str(p.itemId),
      };
    case 'item/tool/requestUserInput': {
      const questions = Array.isArray(p.questions) ? p.questions : [];
      const first = str(obj(questions[0]).question) ?? 'Codex has a question';
      return {
        threadId,
        type: 'input.requested',
        payload: { summary: truncate(first, 120) },
        key: str(p.itemId),
      };
    }
    case 'mcpServer/elicitation/request':
      return {
        threadId,
        type: 'input.requested',
        payload: { summary: truncate(`MCP ${str(p.serverName) ?? 'server'} needs input`, 120) },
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
 * @param projectFor resolves a thread id to a project name; the client should remember the cwd
 *   from thread/start or thread/started. thread/started itself carries `thread.cwd`.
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
  const at = typeof msg.emittedAtMs === 'number' ? new Date(msg.emittedAtMs) : receivedAt;
  return {
    id: `${AGENT_ID}:${c.threadId}:${msg.method}:${suffix}`,
    agent: AGENT_ID,
    sessionId: c.threadId,
    project: projectFor(c.threadId) || (c.cwd ? basename(c.cwd) : ''),
    eventType: c.type,
    timestamp: at.toISOString(),
    payload: Object.fromEntries(
      Object.entries({ ...c.payload, method: msg.method }).filter(([, v]) => v !== undefined),
    ),
  };
}
