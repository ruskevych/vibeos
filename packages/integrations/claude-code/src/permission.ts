import { basename } from 'node:path';
import { z } from 'zod';
import { redact, truncate } from '@vibeos/core';
import { describeTool } from './normalize.ts';

/**
 * Answering Claude Code permission prompts from a `PermissionRequest` hook (ADR-040).
 * Documented: the hook returns `hookSpecificOutput.decision {behavior: allow|deny}`. VibeOS never
 * sends `updatedInput`, `updatedPermissions` (rules, modes) or `interrupt`. Live behaviour of a
 * held hook: docs/integrations/claude-code.md "Answering permission prompts".
 */

/** Tools VibeOS never decides: questions go through ADR-015, plan approval changes the mode. */
export const NEVER_DECIDED = new Set(['AskUserQuestion', 'ExitPlanMode']);

/** Longest call text the K10/dashboard shows in full. Longer calls can only be denied here. */
export const PERMISSION_DETAIL_MAX = 1000;

export const PERMISSION_DENY_MESSAGE = 'Denied by the user in VibeOS';

export type PermissionBehavior = 'allow' | 'deny';

const permissionInputSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.literal('PermissionRequest'),
    tool_name: z.string().min(1).max(200),
    tool_input: z.record(z.string(), z.unknown()),
    cwd: z.string().optional(),
  })
  .passthrough();

export interface PermissionRequest {
  sessionId: string;
  project: string;
  tool: string;
  /** One line for lists and the audit event, e.g. "Bash: sed -n 96,130p …" (redacted). */
  preview: string;
  /** The call as the person reviews it: secrets masked, at most PERMISSION_DETAIL_MAX chars. */
  detail: string;
  /** False when `detail` was cut: then the call may only be denied from VibeOS. */
  complete: boolean;
  /** Identifies this exact call, to notice when it settled in the terminal. */
  callKey: string;
}

/** Key order independent JSON, so the same input always gives the same key. */
function stable(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(stable).join(',')}]`;
  if (value && typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
      .filter(([, v]) => v !== undefined)
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
    return `{${entries.map(([k, v]) => `${JSON.stringify(k)}:${stable(v)}`).join(',')}}`;
  }
  return JSON.stringify(value) ?? 'null';
}

export function toolCallKey(tool: string, input: unknown): string {
  return `${tool}\n${stable(input)}`;
}

function str(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

/**
 * What runs, in full. Bash shows the command, not Claude's own description of it (the
 * description could say something else). File tools show the path and the new text.
 */
export function permissionDetail(tool: string, input: Record<string, unknown>): string {
  const command = str(input.command);
  const path = str(input.file_path) ?? str(input.notebook_path);
  if (tool === 'Bash' && command !== null) return command;
  if (tool === 'Write' && path !== null) return `${path}\n${str(input.content) ?? ''}`;
  if (tool === 'Edit' && path !== null) {
    const all = input.replace_all === true ? ' (all)' : '';
    return `${path}${all}\n- ${str(input.old_string) ?? ''}\n+ ${str(input.new_string) ?? ''}`;
  }
  return JSON.stringify(input, null, 1);
}

/**
 * Parse a PermissionRequest payload. Returns null for anything else and for tools VibeOS never
 * decides, which then stay with the terminal dialog.
 */
export function parsePermissionRequest(raw: unknown): PermissionRequest | null {
  const parsed = permissionInputSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data;
  if (NEVER_DECIDED.has(h.tool_name)) return null;
  const full = redact(permissionDetail(h.tool_name, h.tool_input));
  const complete = full.length <= PERMISSION_DETAIL_MAX;
  return {
    sessionId: h.session_id,
    project: h.cwd ? basename(h.cwd) : '',
    tool: h.tool_name,
    preview: truncate(describeTool(h.tool_name, h.tool_input), 160),
    detail: complete ? full : `${full.slice(0, PERMISSION_DETAIL_MAX - 1)}…`,
    complete,
    callKey: toolCallKey(h.tool_name, h.tool_input),
  };
}

/** The PermissionRequest hook body for a person's decision. Nothing else is ever sent. */
export function permissionHookDecision(behavior: PermissionBehavior) {
  return {
    hookSpecificOutput: {
      hookEventName: 'PermissionRequest',
      decision:
        behavior === 'allow'
          ? { behavior: 'allow' as const }
          : { behavior: 'deny' as const, message: PERMISSION_DENY_MESSAGE },
    },
  };
}

const settledSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.string(),
    tool_name: z.string().optional(),
    tool_input: z.unknown().optional(),
  })
  .passthrough();

/** Hook events after which no tool call of that turn is still waiting on the user. */
export const TURN_ENDS = new Set(['Stop', 'StopFailure', 'UserPromptSubmit', 'SessionEnd']);

/**
 * What an observation hook payload says about held permission prompts: one call ran or failed
 * (the terminal answered "Yes" first), or the turn ended (every prompt of the session is over).
 */
export function settledPermission(
  raw: unknown,
): { sessionId: string; callKey: string | null } | null {
  const parsed = settledSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data;
  if (TURN_ENDS.has(h.hook_event_name)) return { sessionId: h.session_id, callKey: null };
  if (
    (h.hook_event_name === 'PostToolUse' || h.hook_event_name === 'PostToolUseFailure') &&
    h.tool_name
  )
    return { sessionId: h.session_id, callKey: toolCallKey(h.tool_name, h.tool_input ?? {}) };
  return null;
}
