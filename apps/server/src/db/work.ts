import { randomUUID } from 'node:crypto';
import type { DatabaseSync } from 'node:sqlite';
import type {
  ActionStatus,
  ApprovalStatus,
  ConfirmationSurface,
  ExecutionStatus,
  PendingAction,
  Task,
  TaskInput,
} from '@vibeos/core';
import {
  ACTION_TTL_MS,
  findDuplicate,
  isExpired,
  taskDedupKey,
  taskInputSchema,
} from '@vibeos/core';

/** Tasks table access (ADR-018). Synchronous like Store. */
export class TaskRepo {
  readonly #db: DatabaseSync;
  constructor(db: DatabaseSync) {
    this.#db = db;
  }

  #save(t: Task): void {
    this.#db
      .prepare(
        `INSERT INTO tasks (id, dedup_key, approval_status, execution_status, data, created_at, updated_at)
         VALUES (?, ?, ?, ?, ?, ?, ?)
         ON CONFLICT(id) DO UPDATE SET approval_status = excluded.approval_status,
           execution_status = excluded.execution_status, data = excluded.data, updated_at = excluded.updated_at`,
      )
      .run(
        t.id,
        t.dedupKey,
        t.approvalStatus,
        t.executionStatus,
        JSON.stringify(t),
        t.createdAt,
        t.updatedAt,
      );
  }

  get(id: string): Task | undefined {
    const row = this.#db.prepare('SELECT data FROM tasks WHERE id = ?').get(id) as
      { data: string } | undefined;
    return row ? (JSON.parse(row.data) as Task) : undefined;
  }

  list(opts: { approvalStatus?: ApprovalStatus; limit?: number } = {}): Task[] {
    const limit = Math.min(Math.max(opts.limit ?? 200, 1), 1000);
    const rows = (
      opts.approvalStatus
        ? this.#db
            .prepare(
              'SELECT data FROM tasks WHERE approval_status = ? ORDER BY updated_at DESC LIMIT ?',
            )
            .all(opts.approvalStatus, limit)
        : this.#db.prepare('SELECT data FROM tasks ORDER BY updated_at DESC LIMIT ?').all(limit)
    ) as { data: string }[];
    return rows.map((r) => JSON.parse(r.data) as Task);
  }

  /**
   * Create a task as `proposed` unless it duplicates an existing one, in which case the existing
   * task is returned with `duplicate: true`. Throws a ZodError on invalid input.
   */
  create(input: TaskInput, now: Date): { task: Task; duplicate: boolean } {
    const parsed = taskInputSchema.parse(input);
    const dup = findDuplicate(parsed, this.list({ limit: 1000 }));
    if (dup) return { task: dup, duplicate: true };
    const at = now.toISOString();
    const task: Task = {
      ...parsed,
      id: randomUUID(),
      approvalStatus: 'proposed',
      executionStatus: 'not_started',
      dedupKey: taskDedupKey(parsed),
      createdAt: at,
      updatedAt: at,
    };
    this.#save(task);
    return { task, duplicate: false };
  }

  update(
    id: string,
    patch: { approvalStatus?: ApprovalStatus; executionStatus?: ExecutionStatus },
    now: Date,
  ): Task | undefined {
    const t = this.get(id);
    if (!t) return undefined;
    const next = { ...t, ...patch, updatedAt: now.toISOString() };
    this.#save(next);
    return next;
  }
}

export interface ActionLogEntry {
  seq: number;
  actionId: string;
  status: ActionStatus;
  actor: string;
  detail: string | null;
  at: string;
}

/** Pending/confirmed actions plus their append-only audit log (ADR-017). */
export class ActionRepo {
  readonly #db: DatabaseSync;
  constructor(db: DatabaseSync) {
    this.#db = db;
  }

  #save(a: PendingAction, actor: string, detail: string | null, now: Date): void {
    this.#db.exec('BEGIN');
    try {
      this.#db
        .prepare(
          `INSERT INTO actions (id, capability, status, data, created_at) VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET status = excluded.status, data = excluded.data`,
        )
        .run(a.id, a.capability, a.status, JSON.stringify(a), a.createdAt);
      this.#db
        .prepare(
          'INSERT INTO action_log (action_id, status, actor, detail, at) VALUES (?, ?, ?, ?, ?)',
        )
        .run(a.id, a.status, actor, detail, now.toISOString());
      this.#db.exec('COMMIT');
    } catch (err) {
      this.#db.exec('ROLLBACK');
      throw err;
    }
  }

  propose(
    input: Pick<PendingAction, 'capability' | 'params' | 'preview' | 'requestedBy'>,
    now: Date,
  ): PendingAction {
    const action: PendingAction = {
      ...input,
      id: randomUUID(),
      status: 'pending',
      createdAt: now.toISOString(),
      expiresAt: new Date(now.getTime() + ACTION_TTL_MS).toISOString(),
      confirmedBy: null,
      confirmedAt: null,
      finishedAt: null,
      result: null,
      error: null,
    };
    this.#save(action, input.requestedBy, action.preview, now);
    return action;
  }

  /** Get an action, expiring it first if its confirmation window has passed. */
  get(id: string, now: Date): PendingAction | undefined {
    const row = this.#db.prepare('SELECT data FROM actions WHERE id = ?').get(id) as
      { data: string } | undefined;
    if (!row) return undefined;
    const a = JSON.parse(row.data) as PendingAction;
    if (isExpired(a, now)) return this.transition(a, { status: 'expired' }, 'system', null, now);
    return a;
  }

  list(now: Date, opts: { status?: ActionStatus; limit?: number } = {}): PendingAction[] {
    const limit = Math.min(Math.max(opts.limit ?? 50, 1), 500);
    const rows = this.#db
      .prepare('SELECT id FROM actions ORDER BY created_at DESC LIMIT ?')
      .all(limit) as { id: string }[];
    return rows
      .map((r) => this.get(r.id, now)!)
      .filter((a) => !opts.status || a.status === opts.status);
  }

  transition(
    a: PendingAction,
    patch: Partial<
      Pick<
        PendingAction,
        'status' | 'confirmedBy' | 'confirmedAt' | 'finishedAt' | 'result' | 'error'
      >
    > & { confirmedBy?: ConfirmationSurface | null },
    actor: string,
    detail: string | null,
    now: Date,
  ): PendingAction {
    const next = { ...a, ...patch };
    this.#save(next, actor, detail, now);
    return next;
  }

  log(id: string): ActionLogEntry[] {
    const rows = this.#db
      .prepare(
        'SELECT seq, action_id, status, actor, detail, at FROM action_log WHERE action_id = ? ORDER BY seq',
      )
      .all(id) as {
      seq: number;
      action_id: string;
      status: ActionStatus;
      actor: string;
      detail: string | null;
      at: string;
    }[];
    return rows.map((r) => ({
      seq: r.seq,
      actionId: r.action_id,
      status: r.status,
      actor: r.actor,
      detail: r.detail,
      at: r.at,
    }));
  }
}

/** Tiny key/value store for non-secret state. */
export class KvRepo {
  readonly #db: DatabaseSync;
  constructor(db: DatabaseSync) {
    this.#db = db;
  }
  get(key: string): string | undefined {
    return (
      this.#db.prepare('SELECT value FROM kv WHERE key = ?').get(key) as
        { value: string } | undefined
    )?.value;
  }
  set(key: string, value: string, now: Date): void {
    this.#db
      .prepare(
        'INSERT INTO kv (key, value, updated_at) VALUES (?, ?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at',
      )
      .run(key, value, now.toISOString());
  }
}
