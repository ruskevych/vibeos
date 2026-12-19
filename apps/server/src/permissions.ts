import { randomBytes } from 'node:crypto';
import type { PermissionBehavior } from '@vibeos/claude-code';

/**
 * In-memory broker for Claude Code permission prompts a person may allow or deny from the K10 or
 * dashboard (ADR-040). A prompt is decidable only while its hook request is held. The terminal
 * dialog is up the whole time, so every other outcome just releases it: the hook gets "no
 * decision". Nothing is persisted; a restart drops the held connections.
 */
export type PermissionReleaseReason = 'timeout' | 'cancelled' | 'settled' | 'shutdown';

export type PermissionOutcome =
  | { kind: 'decided'; behavior: PermissionBehavior; source: string }
  | { kind: 'released'; reason: PermissionReleaseReason };

export interface PermissionContext {
  sessionKey: string;
  agent: string;
  sessionId: string;
  project: string;
  tool: string;
  preview: string;
  detail: string;
  complete: boolean;
  callKey: string;
}

/** What clients see. `detail` is already redacted and capped by the adapter. */
export interface PermissionView {
  id: string;
  sessionKey: string;
  agent: string;
  project: string;
  tool: string;
  preview: string;
  detail: string;
  complete: boolean;
  expiresInS: number;
}

export type DecideResult =
  | { ok: true; duplicate: true }
  | { ok: true; duplicate: false; context: PermissionContext }
  | { ok: false; code: 404 | 409; error: string };

interface Pending extends PermissionContext {
  id: string;
  expiresAt: number;
  timer: ReturnType<typeof setTimeout>;
  resolve: (outcome: PermissionOutcome) => void;
}

interface Resolved {
  kind: PermissionOutcome['kind'];
  behavior: PermissionBehavior | null;
  at: number;
}

const RESOLVED_TTL_MS = 10 * 60 * 1000;
const RESOLVED_MAX = 200;

export class PermissionBroker {
  readonly #pending = new Map<string, Pending>();
  readonly #resolved = new Map<string, Resolved>();
  readonly #now: () => number;
  readonly #onChange: () => void;

  constructor(opts: { now?: () => number; onChange?: () => void } = {}) {
    this.#now = opts.now ?? Date.now;
    this.#onChange = opts.onChange ?? (() => {});
  }

  /** Register a prompt; resolves when decided or released (at the latest after windowMs). */
  open(
    ctx: PermissionContext,
    windowMs: number,
  ): { id: string; outcome: Promise<PermissionOutcome> } {
    const id = `p_${randomBytes(6).toString('hex')}`;
    let resolve!: (o: PermissionOutcome) => void;
    const outcome = new Promise<PermissionOutcome>((r) => (resolve = r));
    const timer = setTimeout(() => this.release(id, 'timeout'), windowMs);
    timer.unref?.();
    this.#pending.set(id, { ...ctx, id, expiresAt: this.#now() + windowMs, timer, resolve });
    this.#onChange();
    return { id, outcome };
  }

  /** A person's decision. First one wins; the same decision again is a no-op. */
  decide(id: string, behavior: PermissionBehavior, source: string): DecideResult {
    const p = this.#pending.get(id);
    if (!p) {
      const done = this.#getResolved(id);
      if (!done) return { ok: false, code: 404, error: 'unknown permission request' };
      if (done.kind === 'decided' && done.behavior === behavior)
        return { ok: true, duplicate: true };
      return { ok: false, code: 409, error: `permission request already ${done.kind}` };
    }
    if (behavior === 'allow' && !p.complete)
      return {
        ok: false,
        code: 409,
        error: 'call too long to review here; allow it in the terminal',
      };
    this.#finish(p, { kind: 'decided', behavior, source }, behavior);
    return { ok: true, duplicate: false, context: p };
  }

  release(id: string, reason: PermissionReleaseReason): boolean {
    const p = this.#pending.get(id);
    if (!p) return false;
    this.#finish(p, { kind: 'released', reason }, null);
    return true;
  }

  releaseAll(reason: PermissionReleaseReason): void {
    for (const id of [...this.#pending.keys()]) this.release(id, reason);
  }

  /**
   * The terminal answered first: that call ran or failed (`callKey`), or the session's turn
   * ended (`callKey` null releases all of its prompts).
   */
  settle(sessionKey: string, callKey: string | null): void {
    for (const p of [...this.#pending.values()])
      if (p.sessionKey === sessionKey && (callKey === null || p.callKey === callKey))
        this.release(p.id, 'settled');
  }

  get(id: string): PermissionView | null {
    const p = this.#pending.get(id);
    return p ? this.#view(p) : null;
  }

  list(): PermissionView[] {
    return [...this.#pending.values()].map((p) => this.#view(p));
  }

  /** Oldest pending prompt id for a session, if any. */
  forSession(sessionKey: string): string | null {
    for (const p of this.#pending.values()) if (p.sessionKey === sessionKey) return p.id;
    return null;
  }

  #finish(p: Pending, outcome: PermissionOutcome, behavior: PermissionBehavior | null): void {
    clearTimeout(p.timer);
    this.#pending.delete(p.id);
    this.#resolved.set(p.id, { kind: outcome.kind, behavior, at: this.#now() });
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

  #view(p: Pending): PermissionView {
    return {
      id: p.id,
      sessionKey: p.sessionKey,
      agent: p.agent,
      project: p.project,
      tool: p.tool,
      preview: p.preview,
      detail: p.detail,
      complete: p.complete,
      expiresInS: Math.max(0, Math.round((p.expiresAt - this.#now()) / 1000)),
    };
  }
}
