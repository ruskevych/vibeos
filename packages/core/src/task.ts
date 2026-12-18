import { z } from 'zod';

/**
 * Unified task model (ADR-018). Tasks come from integrations (Slack), voice or the dashboard.
 * They are always created as `proposed`; approving a task does not run it — running it with an
 * agent is a separate execute-level action.
 */
export const TASK_PRIORITIES = ['high', 'normal', 'low'] as const;
export const TASK_SOURCES = ['slack', 'voice', 'manual', 'agent'] as const;
export const APPROVAL_STATUSES = ['proposed', 'approved', 'rejected'] as const;
export const EXECUTION_STATUSES = ['not_started', 'queued', 'running', 'done', 'failed'] as const;

export type TaskPriority = (typeof TASK_PRIORITIES)[number];
export type ApprovalStatus = (typeof APPROVAL_STATUSES)[number];
export type ExecutionStatus = (typeof EXECUTION_STATUSES)[number];

/** Where a task came from. `ref` is the stable source id (e.g. `C123:1712345678.000100`). */
export const taskSourceSchema = z.object({
  integration: z.enum(TASK_SOURCES),
  ref: z.string().max(200).optional(),
  url: z.url().max(500).optional(),
  author: z.string().max(120).optional(),
  channel: z.string().max(120).optional(),
  /** Short excerpt of the source text (truncated, redacted). */
  excerpt: z.string().max(300).optional(),
  at: z.iso.datetime({ offset: true }).optional(),
});
export type TaskSource = z.infer<typeof taskSourceSchema>;

/** Input for creating a task (validated at every boundary). */
export const taskInputSchema = z.object({
  title: z.string().trim().min(3).max(160),
  description: z.string().max(2000).default(''),
  priority: z.enum(TASK_PRIORITIES).default('normal'),
  source: taskSourceSchema,
  project: z.string().max(200).nullable().default(null),
  suggestedAgent: z.enum(['claude-code', 'codex']).nullable().default(null),
  suggestedAction: z.string().max(300).nullable().default(null),
});
export type TaskInput = z.input<typeof taskInputSchema>;

export interface Task extends z.infer<typeof taskInputSchema> {
  id: string;
  approvalStatus: ApprovalStatus;
  executionStatus: ExecutionStatus;
  /** Normalized key used for duplicate detection (see `taskDedupKey`). */
  dedupKey: string;
  createdAt: string;
  updatedAt: string;
}

const STOPWORDS = new Set(
  'a an the to of for in on at and or is are be can could would please we i you it this that with from by'.split(
    ' ',
  ),
);

/** Lowercased content words, used for duplicate detection. */
export function titleTokens(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/<[^>]*>/g, ' ')
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .split(/\s+/)
    .filter((w) => w.length > 1 && !STOPWORDS.has(w));
}

/**
 * Stable dedup key: the source ref when there is one (same Slack thread = same task), otherwise
 * the sorted unique title tokens.
 */
export function taskDedupKey(input: { title: string; source: TaskSource }): string {
  if (input.source.ref) return `${input.source.integration}:${input.source.ref}`;
  return `title:${[...new Set(titleTokens(input.title))].sort().join(' ')}`;
}

/** Jaccard similarity of title token sets, 0..1. */
export function titleSimilarity(a: string, b: string): number {
  const x = new Set(titleTokens(a));
  const y = new Set(titleTokens(b));
  if (x.size === 0 || y.size === 0) return 0;
  let inter = 0;
  for (const w of x) if (y.has(w)) inter += 1;
  return inter / (x.size + y.size - inter);
}

export const DUPLICATE_SIMILARITY = 0.7;

/**
 * Find an existing task that `candidate` duplicates: same dedup key, or a very similar title among
 * tasks that are not rejected. Rejected tasks still block exact-key duplicates so a dismissed Slack
 * thread is not proposed again.
 */
export function findDuplicate(
  candidate: { title: string; source: TaskSource },
  existing: readonly Task[],
): Task | undefined {
  const key = taskDedupKey(candidate);
  return (
    existing.find((t) => t.dedupKey === key) ??
    existing.find(
      (t) =>
        t.approvalStatus !== 'rejected' &&
        t.executionStatus !== 'done' &&
        titleSimilarity(t.title, candidate.title) >= DUPLICATE_SIMILARITY,
    )
  );
}
