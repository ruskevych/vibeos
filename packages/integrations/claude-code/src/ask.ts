import { basename } from 'node:path';
import { z } from 'zod';
import type { Question, ResolvedAnswer } from '@vibeos/core';
import { truncate } from '@vibeos/core';
import { TURN_ENDS } from './permission.ts';

/**
 * Answering Claude Code `AskUserQuestion` from a PermissionRequest hook (ADR-042, which moved it
 * off PreToolUse: Claude Code shows the question only after every PreToolUse hook returned, so
 * holding one greyed out the dialog). Documented: the hook allows with `updatedInput` = the
 * original input plus `answers` (question text → option label; free text allowed; multi-select
 * joined). A PreToolUse payload still parses, so a hook from an older install is recognised and
 * answered with no decision at once. See docs/integrations/claude-code.md.
 */
export const ASK_TOOL = 'AskUserQuestion';

export type AskEvent = 'PreToolUse' | 'PermissionRequest';

const askInputSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.enum(['PreToolUse', 'PermissionRequest']),
    tool_name: z.literal(ASK_TOOL),
    tool_use_id: z.string().optional(),
    cwd: z.string().optional(),
    tool_input: z
      .object({
        questions: z
          .array(
            z
              .object({
                question: z.string().min(1),
                header: z.string().optional(),
                options: z
                  .array(
                    z
                      .object({ label: z.string().min(1), description: z.string().optional() })
                      .passthrough(),
                  )
                  .max(10),
                multiSelect: z.boolean().optional(),
              })
              .passthrough(),
          )
          .min(1)
          .max(10),
      })
      .passthrough(),
  })
  .passthrough();

export interface AskRequest {
  /** PermissionRequest is held for an answer; PreToolUse (an older install) never is. */
  event: AskEvent;
  sessionId: string;
  project: string;
  toolUseId: string | null;
  questions: Question[];
  /** Original `tool_input`, echoed back in full (updatedInput replaces the whole input). */
  toolInput: Record<string, unknown>;
}

/**
 * Parse a PermissionRequest (or older PreToolUse) payload for AskUserQuestion. Returns null for any other payload, and for
 * question sets VibeOS cannot answer unambiguously (duplicate question texts — answers are keyed
 * by text), which then fall back to the terminal.
 */
export function parseAskUserQuestion(raw: unknown): AskRequest | null {
  const parsed = askInputSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data;
  const texts = h.tool_input.questions.map((q) => q.question);
  if (new Set(texts).size !== texts.length) return null;
  return {
    event: h.hook_event_name,
    sessionId: h.session_id,
    project: h.cwd ? basename(h.cwd) : '',
    toolUseId: h.tool_use_id ?? null,
    toolInput: h.tool_input as Record<string, unknown>,
    questions: h.tool_input.questions.map((q, i) => ({
      id: `q${i}`,
      header: truncate(q.header ?? '', 24),
      question: q.question,
      options: q.options.map((o) => ({ label: o.label, description: o.description ?? '' })),
      multiSelect: q.multiSelect === true,
      // Claude's terminal offers "Other"; the SDK docs put custom text in `answers`.
      allowOther: true,
    })),
  };
}

/** The hook response body that answers the question set, for the event that asked. */
export function askHookAnswer(req: AskRequest, answers: ResolvedAnswer[]) {
  const byId = new Map(answers.map((a) => [a.questionId, a]));
  const map: Record<string, string> = {};
  for (const q of req.questions) {
    const a = byId.get(q.id);
    if (!a) throw new Error(`missing answer for ${q.id}`);
    map[q.question] = a.text ?? a.labels.join(', ');
  }
  const updatedInput = { ...req.toolInput, answers: map };
  if (req.event === 'PermissionRequest') {
    return {
      hookSpecificOutput: {
        hookEventName: 'PermissionRequest' as const,
        decision: { behavior: 'allow' as const, updatedInput },
      },
    };
  }
  return {
    hookSpecificOutput: {
      hookEventName: 'PreToolUse' as const,
      permissionDecision: 'allow' as const,
      permissionDecisionReason: 'Answered by the user in VibeOS',
      updatedInput,
    },
  };
}

const settledSchema = z
  .object({
    session_id: z.string().min(1),
    hook_event_name: z.string(),
    tool_name: z.string().optional(),
  })
  .passthrough();

/**
 * Whether an observation hook payload ends a held question of its session: the question was
 * answered in Claude's own dialog first (its PostToolUse/PostToolUseFailure), or the turn ended.
 * The input after a dialog answer carries `answers`, so the session is matched, not the input.
 */
export function settledQuestion(raw: unknown): { sessionId: string } | null {
  const parsed = settledSchema.safeParse(raw);
  if (!parsed.success) return null;
  const h = parsed.data;
  const answered =
    (h.hook_event_name === 'PostToolUse' || h.hook_event_name === 'PostToolUseFailure') &&
    h.tool_name === ASK_TOOL;
  return answered || TURN_ENDS.has(h.hook_event_name) ? { sessionId: h.session_id } : null;
}
