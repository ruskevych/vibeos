/**
 * Codex provider driver over `codex app-server` (stdio JSON-RPC), per ADR-014: used for threads
 * VibeOS starts or resumes. The user's own interactive Codex sessions are observed via hooks.
 *
 * Methods and params follow `codex app-server generate-ts` from Codex 0.179.0:
 * initialize/initialized, thread/start {cwd}, thread/resume {threadId, cwd}, turn/start
 * {threadId, input: UserInput[]}, turn/interrupt {threadId, turnId}, skills/list {cwds}.
 * Approval server-requests are held until the user decides (never answered automatically).
 * NOT verified live with an authenticated Codex: only with a mocked server in tests.
 */
import { spawn as nodeSpawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { basename } from 'node:path';
import type { Readable, Writable } from 'node:stream';
import type { AgentEvent } from '@vibeos/core';
import type {
  ApprovalDecision,
  CreateSessionInput,
  ProviderCapabilities,
  ProviderDriver,
  RunHandle,
  SendMessageInput,
  SkillInfo,
} from '@vibeos/orchestration';
import type { RpcMessage } from './normalize.ts';
import { AGENT_ID, normalizeCodexMessage } from './normalize.ts';
import { JsonRpcConnection } from './rpc.ts';

export interface AppServerProcess {
  stdin: Writable;
  stdout: Readable;
  kill(signal?: NodeJS.Signals): boolean;
  on(event: 'exit', listener: (code: number | null) => void): this;
  on(event: 'error', listener: (err: Error) => void): this;
}

export type AppServerLauncher = () => AppServerProcess;

export interface CodexDriverOptions {
  /** Starts `codex app-server`; injectable for tests. */
  launch?: AppServerLauncher;
  bin?: string;
  env?: NodeJS.ProcessEnv;
  onEvent?: (event: AgentEvent) => void;
  clientVersion?: string;
  now?: () => Date;
  requestTimeoutMs?: number;
}

/** Approval server-requests whose decision VibeOS can relay. Others stay unanswerable. */
const DECIDABLE = new Set([
  'item/commandExecution/requestApproval',
  'item/fileChange/requestApproval',
]);
const APPROVAL_METHODS = new Set([
  ...DECIDABLE,
  'item/permissions/requestApproval',
  'item/tool/requestUserInput',
  'mcpServer/elicitation/request',
]);

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === 'object' ? (v as Obj) : {});

export class CodexAppServerDriver implements ProviderDriver {
  readonly agent = AGENT_ID;
  readonly #launch: AppServerLauncher;
  readonly #onEvent: (event: AgentEvent) => void;
  readonly #version: string;
  readonly #now: () => Date;
  readonly #timeout: number;
  #conn: JsonRpcConnection | null = null;
  #proc: AppServerProcess | null = null;
  #starting: Promise<JsonRpcConnection> | null = null;
  #lastError: string | null = null;
  readonly #cwds = new Map<string, string>();
  readonly #bin: string;
  readonly #activeTurns = new Map<string, string>();
  /** requestId (our string form of the RPC id) → method, for pending approvals. */
  readonly #approvals = new Map<string, { rpcId: number | string; method: string }>();

  constructor(opts: CodexDriverOptions = {}) {
    const bin = opts.bin ?? 'codex';
    this.#bin = bin;
    const env = opts.env ?? process.env;
    this.#launch =
      opts.launch ??
      (() =>
        nodeSpawn(bin, ['app-server'], {
          shell: false,
          stdio: ['pipe', 'pipe', 'ignore'],
          env: Object.fromEntries(
            Object.entries(env).filter(([k]) => !/^(VIBEOS_|SLACK_)/.test(k)),
          ),
        }) as unknown as AppServerProcess);
    this.#onEvent = opts.onEvent ?? (() => {});
    this.#version = opts.clientVersion ?? '0.1.0';
    this.#now = opts.now ?? (() => new Date());
    this.#timeout = opts.requestTimeoutMs ?? 30_000;
  }

  /** Start the app-server once and perform the initialize handshake. */
  async #connection(): Promise<JsonRpcConnection> {
    if (this.#conn && !this.#conn.closed) return this.#conn;
    this.#starting ??= (async () => {
      const proc = this.#launch();
      this.#proc = proc;
      const conn = new JsonRpcConnection(proc.stdout, proc.stdin, {
        onNotification: (msg) => this.#handle(msg),
        onRequest: (msg) => this.#handleRequest(msg),
        onClose: () => {
          this.#conn = null;
          this.#activeTurns.clear();
          this.#approvals.clear();
        },
      });
      proc.on('error', (err) => {
        this.#lastError = err.message;
        conn.close(err);
      });
      proc.on('exit', () => conn.close());
      await conn.request(
        'initialize',
        { clientInfo: { name: 'vibeos', title: 'VibeOS', version: this.#version } },
        this.#timeout,
      );
      conn.notify('initialized');
      this.#conn = conn;
      this.#lastError = null;
      return conn;
    })().finally(() => {
      this.#starting = null;
    });
    return this.#starting;
  }

  #project = (threadId: string) => {
    const cwd = this.#cwds.get(threadId);
    return cwd ? basename(cwd) : '';
  };

  #handle(msg: RpcMessage): void {
    const p = obj(msg.params);
    const threadId = (p.threadId as string) ?? (obj(p.thread).id as string);
    if (msg.method === 'thread/started' && typeof obj(p.thread).cwd === 'string')
      this.#cwds.set(threadId, obj(p.thread).cwd as string);
    if (msg.method === 'turn/started') this.#activeTurns.set(threadId, obj(p.turn).id as string);
    if (msg.method === 'turn/completed') this.#activeTurns.delete(threadId);
    const event = normalizeCodexMessage(msg, this.#now(), this.#project);
    if (event) this.#onEvent(event);
  }

  #handleRequest(msg: RpcMessage & { id: number | string }): void {
    if (!APPROVAL_METHODS.has(msg.method)) {
      // e.g. item/tool/call (client-side tools): VibeOS provides none.
      this.#conn?.respondError(msg.id, -32601, 'not supported by VibeOS');
      return;
    }
    const requestId = String(msg.id);
    this.#approvals.set(requestId, { rpcId: msg.id, method: msg.method });
    const event = normalizeCodexMessage(msg, this.#now(), this.#project);
    if (event) {
      this.#onEvent({
        ...event,
        payload: { ...event.payload, requestId, decidable: DECIDABLE.has(msg.method) },
      });
    }
  }

  async capabilities(): Promise<ProviderCapabilities> {
    let skills: SkillInfo[] = [];
    let available = true;
    try {
      const conn = await this.#connection();
      const res = obj(
        await conn.request(
          'skills/list',
          { cwds: [...new Set(this.#cwds.values())] },
          this.#timeout,
        ),
      );
      const entries = Array.isArray(res.data) ? res.data : [];
      skills = entries.flatMap((entry) => {
        const list = obj(entry).skills;
        return (Array.isArray(list) ? list : [])
          .map(obj)
          .filter((s) => s.enabled !== false)
          .map((s) => ({
            name: String(s.name ?? ''),
            description: String(s.shortDescription ?? s.description ?? '').slice(0, 300),
            scope: String(s.scope ?? 'unknown'),
            path: typeof s.path === 'string' ? s.path : undefined,
          }));
      });
    } catch (err) {
      available = this.#conn !== null;
      if (!available) this.#lastError = (err as Error).message;
    }
    return {
      agent: this.agent,
      available,
      reason: available
        ? undefined
        : `codex app-server unavailable: ${this.#lastError ?? 'unknown'}`,
      createSession: true,
      sendMessage: true,
      resume: true,
      interrupt: true,
      approvals: true,
      skills,
      notes: [
        'controls only threads run by the VibeOS app-server; interactive sessions are observed via hooks',
        'approvals: command and file-change requests can be answered after user confirmation',
      ],
    };
  }

  knownCwd(sessionId: string): string | undefined {
    return this.#cwds.get(sessionId);
  }

  /** Interactive resume (ADR-023). Syntax from the Codex CLI docs; not yet run against a real install. */
  resumeCommand(sessionId: string): string[] {
    return [this.#bin, 'resume', sessionId];
  }

  async #startTurn(conn: JsonRpcConnection, threadId: string, prompt: string): Promise<string> {
    const res = obj(
      await conn.request(
        'turn/start',
        { threadId, input: [{ type: 'text', text: prompt, text_elements: [] }] },
        this.#timeout,
      ),
    );
    const turnId = String(obj(res.turn).id ?? randomUUID());
    this.#activeTurns.set(threadId, turnId);
    return turnId;
  }

  async createSession(input: CreateSessionInput): Promise<RunHandle> {
    const conn = await this.#connection();
    const params: Obj = { cwd: input.cwd };
    if (input.model) params.model = input.model;
    const res = obj(await conn.request('thread/start', params, this.#timeout));
    const threadId = String(obj(res.thread).id ?? '');
    if (!threadId) throw new Error('thread/start returned no thread id');
    this.#cwds.set(threadId, input.cwd);
    const runId = await this.#startTurn(conn, threadId, input.prompt);
    return { agent: this.agent, sessionId: threadId, runId, cwd: input.cwd };
  }

  async sendMessage(input: SendMessageInput): Promise<RunHandle> {
    const conn = await this.#connection();
    if (this.#activeTurns.has(input.sessionId)) throw new Error('thread is already running a turn');
    await conn.request(
      'thread/resume',
      { threadId: input.sessionId, cwd: input.cwd },
      this.#timeout,
    );
    this.#cwds.set(input.sessionId, input.cwd);
    const runId = await this.#startTurn(conn, input.sessionId, input.prompt);
    return { agent: this.agent, sessionId: input.sessionId, runId, cwd: input.cwd };
  }

  async interrupt(sessionId: string): Promise<boolean> {
    const turnId = this.#activeTurns.get(sessionId);
    if (!turnId || !this.#conn) return false;
    await this.#conn.request('turn/interrupt', { threadId: sessionId, turnId }, this.#timeout);
    return true;
  }

  /** Relay the user's decision. Only called by a confirmed action (ADR-017). */
  async resolveApproval(requestId: string, decision: ApprovalDecision): Promise<void> {
    const pending = this.#approvals.get(requestId);
    if (!pending || !this.#conn) throw new Error('no such pending approval');
    if (!DECIDABLE.has(pending.method))
      throw new Error(`${pending.method} cannot be answered from VibeOS`);
    this.#conn.respond(pending.rpcId, { decision });
    this.#approvals.delete(requestId);
  }

  async close(): Promise<void> {
    this.#conn?.close();
    this.#proc?.kill('SIGTERM');
  }
}
