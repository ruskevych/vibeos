import { createHash } from 'node:crypto';
import { basename } from 'node:path';
import { z } from 'zod';
import type { AgentEvent, EventType } from '@vibeos/core';
import { redact, truncate } from '@vibeos/core';
import { withoutInboxLabel } from './inbox.ts';

export { redact } from '@vibeos/core';

export const AGENT_ID = 'claude-code';

/** Only the fields every hook shares are required; everything else is optional and per-event. */
const hookInputSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.string().min(1),
    cwd: z.string().optional(),
  })
  .passthrough();

export type HookInput = z.infer<typeof hookInputSchema> & Record<string, unknown>;

function s(value: unknown): string | undefined {
  return typeof value === 'string' && value.length > 0 ? value : undefined;
}

/** Short, redacted description of a tool call, e.g. "Bash: pnpm test". */
export function describeTool(toolName: string, input: unknown): string {
  const i = (input && typeof input === 'object' ? input : {}) as Record<string, unknown>;
  const detail =
    s(i.command) ??
    s(i.file_path) ??
    s(i.notebook_path) ??
    s(i.pattern) ??
    s(i.url) ??
    s(i.description) ??
    s(i.prompt);
  return truncate(redact(detail ? `${toolName}: ${detail}` : toolName), 120);
}

/** Notification types that mean "Claude is blocked on the user answering something". */
const INPUT_NOTIFICATIONS = new Set([
  'elicitation_dialog',
  'elicitation_url_dialog',
  'agent_needs_input',
]);

/**
 * The prompt Claude suggests the user sends next (ADR-036). Claude Code's own Tab suggestion
 * reaches no hook, so the opt-in SessionStart instruction (settings.ts NEXT_PROMPT_TEXT) asks
 * Claude to end a reply with one `Next: <prompt>` line. Only the reply's last non-empty line
 * counts; bold/code marks and surrounding quotes are dropped.
 */
const NEXT_LINE = /^\s*[*_]{0,2}next[*_]{0,2}\s*:\s*[*_]{0,2}\s*(.+?)\s*$/i;
const nextSchema = z.string().trim().min(1).max(4000);

export function splitNextPrompt(reply: string): { text: string; next?: string } {
  const lines = reply.replace(/\s+$/, '').split('\n');
  const match = NEXT_LINE.exec(lines.at(-1) ?? '');
  const value = match?.[1]
    ?.replace(/[`*]/g, '')
    .replace(/^["'“]+|["'”]+$/g, '')
    .trim();
  const parsed = nextSchema.safeParse(value);
  if (!parsed.success) return { text: reply };
  return { text: lines.slice(0, -1).join('\n').trim(), next: parsed.data };
}

/** Claude is about to show a question dialog: the user is needed (ADR-015). */
function askedQuestion(tool: string, input: unknown) {
  const first = (input as { questions?: { question?: unknown }[] } | undefined)?.questions?.[0]
    ?.question;
  return {
    type: 'input.requested' as const,
    payload: { tool, summary: truncate(redact(`Question: ${s(first) ?? 'input'}`), 120) },
  };
}

function mapHook(h: HookInput): { type: EventType; payload: Record<string, unknown> } {
  const tool = s(h.tool_name) ?? 'tool';
  switch (h.hook_event_name) {
    case 'SessionStart':
      return { type: 'session.started', payload: { source: h.source, model: h.model, cwd: h.cwd } };
    case 'SessionEnd':
      return { type: 'session.ended', payload: { reason: h.reason } };
    case 'UserPromptSubmit': {
      const cleaned = s(h.prompt)
        ?.replace(/<(system-reminder|task-notification)>.*?<\/\1>/gs, '')
        .trim();
      const prompt = cleaned === undefined ? undefined : withoutInboxLabel(cleaned);
      return {
        type: 'prompt.submitted',
        // cwd: the dashboard's "resume in terminal" command needs the folder (VOS-053).
        payload: { text: prompt ? truncate(redact(prompt), 200) : undefined, cwd: h.cwd },
      };
    }
    case 'PreToolUse':
      if (tool === 'AskUserQuestion') return askedQuestion(tool, h.tool_input);
      return { type: 'tool.started', payload: { tool, summary: describeTool(tool, h.tool_input) } };
    case 'PostToolUse':
      return {
        type: 'tool.completed',
        payload: { tool, summary: describeTool(tool, h.tool_input), durationMs: h.duration_ms },
      };
    case 'PostToolUseFailure':
      return {
        type: h.is_interrupt === true ? 'turn.interrupted' : 'tool.failed',
        payload: {
          tool,
          summary: describeTool(tool, h.tool_input),
          error: truncate(s(h.error) ?? '', 160),
        },
      };
    case 'PermissionRequest':
      // The desktop app asks permission for its question dialog too: still a question (ADR-042).
      if (tool === 'AskUserQuestion') return askedQuestion(tool, h.tool_input);
      return {
        type: 'approval.requested',
        payload: { tool, summary: describeTool(tool, h.tool_input) },
      };
    case 'Notification': {
      const kind = s(h.notification_type) ?? 'unknown';
      const message = truncate(s(h.message) ?? kind, 160);
      return {
        type: INPUT_NOTIFICATIONS.has(kind) ? 'input.requested' : 'notification',
        payload: { kind, message },
      };
    }
    case 'Stop': {
      const reply = splitNextPrompt(s(h.last_assistant_message) ?? '');
      return {
        type: 'turn.completed',
        payload: {
          summary: truncate(redact(reply.text || 'Turn completed'), 240),
          next: reply.next ? truncate(redact(reply.next), 200) : undefined,
        },
      };
    }
    case 'StopFailure':
      return {
        type: 'turn.failed',
        payload: { summary: s(h.error) ?? 'unknown error', reason: h.error },
      };
    default:
      return {
        type: 'notification',
        payload: { kind: h.hook_event_name, message: h.hook_event_name },
      };
  }
}

function eventId(h: HookInput): string {
  const base = `${AGENT_ID}:${h.session_id}:${h.hook_event_name}`;
  const toolUseId = s(h.tool_use_id);
  if (toolUseId) return `${base}:${toolUseId}`;
  return `${base}:${createHash('sha256').update(JSON.stringify(h)).digest('hex').slice(0, 16)}`;
}

/**
 * Convert one Claude Code hook payload into a normalized event.
 * Returns null for payloads that are not valid hook input.
 * Claude Code hooks carry no timestamp, so the receive time is used.
 */
export function normalizeHook(raw: unknown, receivedAt: Date): AgentEvent | null {
  const parsed = hookInputSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data as HookInput;
  const { type, payload } = mapHook(h);
  return {
    id: eventId(h),
    agent: AGENT_ID,
    sessionId: h.session_id,
    project: h.cwd ? basename(h.cwd) : '',
    eventType: type,
    timestamp: receivedAt.toISOString(),
    payload: Object.fromEntries(
      Object.entries({ ...payload, hookEvent: h.hook_event_name }).filter(
        ([, v]) => v !== undefined,
      ),
    ),
  };
}
