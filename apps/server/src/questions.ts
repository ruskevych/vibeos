import { randomBytes } from 'node:crypto';
import type { Question, QuestionAnswer, ResolvedAnswer } from '@vibeos/core';
import { resolveAnswers, truncate } from '@vibeos/core';

/**
 * In-memory broker for agent questions that a person may answer from the K10 or dashboard
 * (ADR-015). A question is answerable only while the agent-side request is held open; every
 * other outcome releases it so the agent falls back to its own UI. Nothing here is persisted:
 * a server restart drops the held connections, which the agent treats as "no decision".
 */
export type ReleaseReason = 'timeout' | 'terminal' | 'cancelled' | 'settled' | 'shutdown';

export type Outcome =
  | { kind: 'answered'; answers: ResolvedAnswer[]; source: string }
  | { kind: 'released'; reason: ReleaseReason };

export interface QuestionContext {
  sessionKey: string;
  agent: string;
  sessionId: string;
  project: string;
  questions: Question[];
}

/** What clients see. Texts are truncated; the full originals stay with the adapter. */
export interface QuestionView {
  id: string;
  sessionKey: string;
  agent: string;
  project: string;
  expiresInS: number;
  questions: Array<{
    header: string;
    question: string;
    multiSelect: boolean;
    allowOther: boolean;
    options: { label: string; description: string }[];
  }>;
}

export type AnswerResult =
  | { ok: true; duplicate: true }
  | { ok: true; duplicate: false; context: QuestionContext }
  | { ok: false; code: 400 | 404 | 409; error: string };

interface Pending extends QuestionContext {
  id: string;
  expiresAt: number;
  timer: ReturnType<typeof setTimeout>;
  resolve: (outcome: Outcome) => void;
}

interface Resolved {
  kind: Outcome['kind'];
  fingerprint: string | null;
  at: number;
}

const RESOLVED_TTL_MS = 10 * 60 * 1000;
const RESOLVED_MAX = 200;

export class QuestionBroker {
  readonly #pending = new Map<string, Pending>();
  readonly #resolved = new Map<string, Resolved>();
  readonly #now: () => number;
  readonly #onChange: () => void;

  constructor(opts: { now?: () => number; onChange?: () => void } = {}) {
    this.#now = opts.now ?? Date.now;
    this.#onChange = opts.onChange ?? (() => {});
  }

  /** Register a question; resolves when answered or released (at the latest after windowMs). */
  open(ctx: QuestionContext, windowMs: number): { id: string; outcome: Promise<Outcome> } {
    const id = `q_${randomBytes(6).toString('hex')}`;
    let resolve!: (o: Outcome) => void;
    const outcome = new Promise<Outcome>((r) => (resolve = r));
    const timer = setTimeout(() => this.release(id, 'timeout'), windowMs);
    timer.unref?.();
    this.#pending.set(id, { ...ctx, id, expiresAt: this.#now() + windowMs, timer, resolve });
    this.#onChange();
    return { id, outcome };
  }

  answer(id: string, answers: QuestionAnswer[], source: string): AnswerResult {
    const p = this.#pending.get(id);
    if (!p) {
      const done = this.#getResolved(id);
      if (!done) return { ok: false, code: 404, error: 'unknown question' };
      if (done.kind === 'answered' && done.fingerprint === JSON.stringify(answers))
        return { ok: true, duplicate: true };
      return { ok: false, code: 409, error: `question already ${done.kind}` };
    }
    const res = resolveAnswers(p.questions, answers);
    if (!res.ok) return { ok: false, code: 400, error: res.error };
    this.#finish(p, { kind: 'answered', answers: res.answers, source }, JSON.stringify(answers));
    return { ok: true, duplicate: false, context: p };
  }

  release(id: string, reason: ReleaseReason): boolean {
    const p = this.#pending.get(id);
    if (!p) return false;
    this.#finish(p, { kind: 'released', reason }, null);
    return true;
  }

  releaseAll(reason: ReleaseReason): void {
    for (const id of [...this.#pending.keys()]) this.release(id, reason);
  }

  /**
   * Claude's own dialog answered first, or the session's turn ended (ADR-042): its questions are
   * no longer the device's to answer.
   */
  settle(sessionKey: string): void {
    for (const p of [...this.#pending.values()])
      if (p.sessionKey === sessionKey) this.release(p.id, 'settled');
  }

  /** Whether a question is pending, was recently answered/released, or is unknown. */
  state(id: string): 'pending' | Outcome['kind'] | 'unknown' {
    if (this.#pending.has(id)) return 'pending';
    return this.#getResolved(id)?.kind ?? 'unknown';
  }

  get(id: string): QuestionView | null {
    const p = this.#pending.get(id);
    return p ? this.#view(p) : null;
  }

  list(): QuestionView[] {
    return [...this.#pending.values()].map((p) => this.#view(p));
  }

  /** Oldest pending question id for a session, if any. */
  forSession(sessionKey: string): string | null {
    for (const p of this.#pending.values()) if (p.sessionKey === sessionKey) return p.id;
    return null;
  }

  #finish(p: Pending, outcome: Outcome, fingerprint: string | null): void {
    clearTimeout(p.timer);
    this.#pending.delete(p.id);
    this.#resolved.set(p.id, { kind: outcome.kind, fingerprint, at: this.#now() });
    this.#prune();
    p.resolve(outcome);
    this.#onChange();
  }

  #getResolved(id: string): Resolved | undefined {
    this.#prune();
    return this.#resolved.get(id);
  }

  #prune(): void {
    const cutoff = this.#now() - RESOLVED_TTL_MS;
    for (const [id, r] of this.#resolved)
      if (r.at < cutoff || this.#resolved.size > RESOLVED_MAX) this.#resolved.delete(id);
  }

  #view(p: Pending): QuestionView {
    return {
      id: p.id,
      sessionKey: p.sessionKey,
      agent: p.agent,
      project: p.project,
      expiresInS: Math.max(0, Math.round((p.expiresAt - this.#now()) / 1000)),
      questions: p.questions.map((q) => ({
        header: truncate(q.header, 24),
        question: truncate(q.question, 300),
        multiSelect: q.multiSelect,
        allowOther: q.allowOther,
        options: q.options.map((o) => ({
          label: truncate(o.label, 60),
          description: truncate(o.description, 120),
        })),
      })),
    };
  }
}
