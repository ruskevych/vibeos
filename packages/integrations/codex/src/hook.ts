/**
 * Map Codex lifecycle-hook stdin payloads (forwarded to POST /hooks/codex) to normalized events.
 *
 * STATUS: SessionStart, UserPromptSubmit, PostModelRequest and SessionEnd verified against payloads
 * captured from `codex exec` 0.179.0 (fixtures/hooks-exec-failed-turn.json). Tool, permission,
 * Stop and Interrupt payloads follow the official docs only (fixtures/hooks-from-docs.json).
 * `session_id` equals the app-server thread id, so both channels land in the same session.
 */
import { createHash } from 'node:crypto';
import { basename } from 'node:path';
import { z } from 'zod';
import type { AgentEvent, EventType } from '@vibeos/core';
import { redact, truncate } from '@vibeos/core';
import { AGENT_ID } from './normalize.ts';

const codexHookSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.string().min(1),
    cwd: z.string().optional(),
  })
  .passthrough();

type Obj = Record<string, unknown>;
const str = (v: unknown): string | undefined => (typeof v === 'string' && v ? v : undefined);

/** Short, redacted tool description. Codex puts shell/apply_patch text in tool_input.command. */
export function describeCodexTool(toolName: string, input: unknown): string {
  const i = (input && typeof input === 'object' ? input : {}) as Obj;
  const detail = str(i.command) ?? str(i.description) ?? str(i.file_path) ?? str(i.url);
  return truncate(redact(detail ? `${toolName}: ${detail}` : toolName), 120);
}

function classify(h: Obj): { type: EventType; payload: Obj; key?: string } | null {
  const tool = str(h.tool_name) ?? 'tool';
  switch (h.hook_event_name) {
    case 'SessionStart':
      return { type: 'session.started', payload: { source: str(h.source) } };
    case 'SessionEnd':
      return { type: 'session.ended', payload: { reason: str(h.reason) } };
    case 'UserPromptSubmit':
      return {
        type: 'prompt.submitted',
        // cwd: the dashboard's "resume in terminal" command needs the folder (VOS-053).
        payload: { text: truncate(redact(str(h.prompt) ?? ''), 200), cwd: str(h.cwd) },
        key: str(h.turn_id),
      };
    case 'PreToolUse':
      return {
        type: 'tool.started',
        payload: { tool, summary: describeCodexTool(tool, h.tool_input) },
        key: str(h.tool_use_id),
      };
    case 'PostToolUse':
      return {
        type: 'tool.completed',
        payload: { tool, summary: describeCodexTool(tool, h.tool_input) },
        key: str(h.tool_use_id),
      };
    case 'PermissionRequest':
      return {
        type: 'approval.requested',
        payload: { tool, summary: describeCodexTool(tool, h.tool_input) },
      };
    case 'Stop':
      return {
        type: 'turn.completed',
        payload: {
          summary: truncate(redact(str(h.last_assistant_message) ?? 'Turn completed'), 160),
        },
        key: str(h.turn_id),
      };
    case 'Interrupt':
      return { type: 'turn.interrupted', payload: {}, key: str(h.turn_id) };
    case 'PostModelRequest': {
      // Live-verified: Stop does not fire when a turn fails, so a failed model request is the only
      // failure signal. Fires once per attempt (retries included); later activity clears it.
      if (h.status !== 'failed') return null;
      const message = truncate(redact(str(h.error) ?? 'Model request failed'), 160);
      return {
        type: 'error',
        payload: { summary: message, message, attempt: h.attempt_number },
        key: `${str(h.request_id) ?? ''}:${String(h.attempt_number ?? '')}`,
      };
    }
    default:
      return null;
  }
}

export function normalizeCodexHook(raw: unknown, receivedAt: Date): AgentEvent | null {
  const parsed = codexHookSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data as Obj & z.infer<typeof codexHookSchema>;
  const c = classify(h);
  if (!c) return null;
  const suffix =
    c.key ?? createHash('sha256').update(JSON.stringify(raw)).digest('hex').slice(0, 16);
  return {
    id: `${AGENT_ID}:${h.session_id}:hook:${h.hook_event_name}:${suffix}`,
    agent: AGENT_ID,
    sessionId: h.session_id,
    project: h.cwd ? basename(h.cwd) : '',
    eventType: c.type,
    timestamp: receivedAt.toISOString(),
    payload: Object.fromEntries(
      Object.entries({ ...c.payload, hook: h.hook_event_name, model: str(h.model) }).filter(
        ([, v]) => v !== undefined,
      ),
    ),
  };
}
