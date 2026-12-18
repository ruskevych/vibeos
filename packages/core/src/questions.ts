import { z } from 'zod';

/**
 * Agent-neutral shape of a question an agent asks the user (Claude Code `AskUserQuestion`,
 * Codex `item/tool/requestUserInput`). See ADR-015. Adapters convert to and from this shape.
 */
export interface QuestionOption {
  label: string;
  description: string;
}

export interface Question {
  /** Adapter-chosen, unique within one question set. */
  id: string;
  header: string;
  question: string;
  options: QuestionOption[];
  multiSelect: boolean;
  /** Whether a free-text answer is accepted in place of an option. */
  allowOther: boolean;
}

export const MAX_ANSWER_TEXT = 500;

/** One answer per question, in order: an option index, several indices, or free text. */
export const questionAnswerSchema = z.union([
  z.object({ option: z.number().int().min(0) }).strict(),
  z.object({ options: z.array(z.number().int().min(0)).min(1).max(10) }).strict(),
  z.object({ text: z.string().trim().min(1).max(MAX_ANSWER_TEXT) }).strict(),
]);
export type QuestionAnswer = z.infer<typeof questionAnswerSchema>;

export const answerSubmissionSchema = z.object({
  answers: z.array(questionAnswerSchema).min(1).max(10),
  /** Which surface answered (audit only), e.g. `k10`, `dashboard`. */
  source: z
    .string()
    .regex(/^[a-z0-9][a-z0-9-]{0,31}$/)
    .optional(),
});
export type AnswerSubmission = z.infer<typeof answerSubmissionSchema>;

/** An answer checked against its question: chosen labels, or free text. */
export interface ResolvedAnswer {
  questionId: string;
  labels: string[];
  text: string | null;
}

export type ResolveResult = { ok: true; answers: ResolvedAnswer[] } | { ok: false; error: string };

/** Validate submitted answers against the questions they answer. Pure; never trusts indices. */
export function resolveAnswers(questions: Question[], answers: QuestionAnswer[]): ResolveResult {
  if (answers.length !== questions.length)
    return { ok: false, error: `expected ${questions.length} answers, got ${answers.length}` };
  const out: ResolvedAnswer[] = [];
  for (const [i, q] of questions.entries()) {
    const a = answers[i]!;
    if ('text' in a) {
      if (!q.allowOther) return { ok: false, error: `question ${i + 1} does not accept text` };
      out.push({ questionId: q.id, labels: [], text: a.text });
      continue;
    }
    const picked = 'option' in a ? [a.option] : [...new Set(a.options)];
    if (picked.length > 1 && !q.multiSelect)
      return { ok: false, error: `question ${i + 1} accepts one option` };
    if (picked.some((n) => n >= q.options.length))
      return { ok: false, error: `question ${i + 1}: option out of range` };
    out.push({ questionId: q.id, labels: picked.map((n) => q.options[n]!.label), text: null });
  }
  return { ok: true, answers: out };
}
