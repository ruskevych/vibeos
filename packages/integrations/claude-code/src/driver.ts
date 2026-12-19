/**
 * Claude Code provider driver: runs `claude -p` (headless mode, the supported programmatic CLI)
 * for sessions VibeOS starts or resumes. Progress reaches VibeOS through the existing HTTP hooks;
 * the driver only adds what hooks miss in headless mode (session cwd, failed/denied runs).
 *
 * Verified with Claude Code 2.1.170: `--session-id <uuid>` is honored; stream-json emits
 * `system/init` {session_id, cwd, permissionMode} and `result` {subtype, is_error,
 * permission_denials}. The prompt goes over stdin so it can never be parsed as a flag, and the
 * process is spawned without a shell.
 */
import { spawn as nodeSpawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { basename } from 'node:path';
import type { Readable, Writable } from 'node:stream';
import type { AgentEvent } from '@vibeos/core';
import { truncate } from '@vibeos/core';
import type {
  CreateSessionInput,
  ProviderCapabilities,
  ProviderDriver,
  RunHandle,
  SendMessageInput,
  SkillInfo,
} from '@vibeos/orchestration';
import type { InboxPoster } from './inbox.ts';
import { inboxText, postToInbox } from './inbox.ts';
import type { ClaudeLimits } from './limits.ts';
import { limitsFromStreamEvent } from './limits.ts';
import { AGENT_ID } from './normalize.ts';

export interface ChildLike {
  stdin: Writable | null;
  stdout: Readable | null;
  stderr: Readable | null;
  kill(signal?: NodeJS.Signals): boolean;
  on(event: 'exit', listener: (code: number | null, signal: NodeJS.Signals | null) => void): this;
  on(event: 'error', listener: (err: Error) => void): this;
}

export type Spawner = (
  command: string,
  args: string[],
  opts: { cwd: string; env: NodeJS.ProcessEnv },
) => ChildLike;

export const PERMISSION_MODES = ['default', 'acceptEdits', 'plan'] as const;
export type ClaudePermissionMode = (typeof PERMISSION_MODES)[number];

export interface ClaudeDriverOptions {
  /** Path or name of the claude binary. */
  bin?: string;
  /**
   * Permission mode for VibeOS-run sessions. `bypassPermissions` is deliberately not allowed:
   * VibeOS never removes the agent's own safety prompts (ADR-017).
   */
  permissionMode?: ClaudePermissionMode;
  spawn?: Spawner;
  /** Receives the few events the driver itself produces. */
  onEvent?: (event: AgentEvent) => void;
  /** Returns the binary's version or null when it cannot run. */
  probe?: () => Promise<string | null>;
  /** Discovers skills (see skills.ts). */
  skills?: () => SkillInfo[];
  env?: NodeJS.ProcessEnv;
  now?: () => Date;
  /** Posts to a session's inbox socket (ADR-027). */
  postToInbox?: InboxPoster;
  /** Receives the account's usage limits seen in a run's output (ADR-028). */
  onLimits?: (limits: ClaudeLimits) => void;
}

interface Run {
  runId: string;
  child: ChildLike;
  cwd: string;
}

/** The limits probe: no tools, no settings sources, no persistence (see probeLimits). */
export const PROBE_ARGS = [
  '-p',
  '--model',
  'haiku',
  '--setting-sources',
  '',
  '--strict-mcp-config',
  '--tools',
  '',
  '--system-prompt',
  'Reply with one word.',
  '--no-session-persistence',
  '--max-turns',
  '1',
  '--output-format',
  'stream-json',
  '--verbose',
];

const defaultSpawn: Spawner = (command, args, opts) =>
  nodeSpawn(command, args, { ...opts, shell: false, stdio: ['pipe', 'pipe', 'pipe'] });

/**
 * Never hand VibeOS's own secrets (device token, Slack credentials) to an agent process. The
 * user's other variables pass through unchanged: the agent runs as the user, as it would in a
 * terminal.
 */
export function agentEnv(env: NodeJS.ProcessEnv): NodeJS.ProcessEnv {
  return Object.fromEntries(Object.entries(env).filter(([k]) => !/^(VIBEOS_|SLACK_)/.test(k)));
}

export class ClaudeCodeDriver implements ProviderDriver {
  readonly agent = AGENT_ID;
  readonly #bin: string;
  readonly #mode: ClaudePermissionMode;
  readonly #spawn: Spawner;
  readonly #onEvent: (event: AgentEvent) => void;
  readonly #probe: () => Promise<string | null>;
  readonly #skills: () => SkillInfo[];
  readonly #env: NodeJS.ProcessEnv;
  readonly #now: () => Date;
  readonly #runs = new Map<string, Run>();
  readonly #cwds = new Map<string, string>();
  readonly #inboxes = new Map<string, string>();
  readonly #post: InboxPoster;
  readonly #onLimits: (limits: ClaudeLimits) => void;

  constructor(opts: ClaudeDriverOptions = {}) {
    this.#bin = opts.bin ?? 'claude';
    this.#mode = opts.permissionMode ?? 'default';
    this.#spawn = opts.spawn ?? defaultSpawn;
    this.#onEvent = opts.onEvent ?? (() => {});
    this.#probe = opts.probe ?? (() => probeVersion(this.#bin, this.#spawn));
    this.#skills = opts.skills ?? (() => []);
    this.#env = agentEnv(opts.env ?? process.env);
    this.#now = opts.now ?? (() => new Date());
    this.#post = opts.postToInbox ?? postToInbox;
    this.#onLimits = opts.onLimits ?? (() => {});
  }

  async capabilities(): Promise<ProviderCapabilities> {
    const version = await this.#probe();
    return {
      agent: this.agent,
      available: version !== null,
      reason: version === null ? `${this.#bin} not found or not runnable` : undefined,
      createSession: true,
      sendMessage: true,
      resume: true,
      interrupt: true,
      approvals: false,
      skills: this.#skills(),
      notes: [
        'messages go live into the open window when its hook reported an inbox socket (ADR-027)',
        `otherwise runs \`claude -p\` (permission mode ${this.#mode}); tools that need approval are denied, not prompted`,
        'interrupt works only for runs VibeOS started, not interactive sessions',
        'approvals cannot be answered: hooks must never return a decision (ADR-006)',
        ...(version ? [`version ${version}`] : []),
      ],
    };
  }

  knownCwd(sessionId: string): string | undefined {
    return this.#cwds.get(sessionId);
  }

  /** Interactive resume, for the user's own terminal (ADR-023). */
  resumeCommand(sessionId: string): string[] {
    return [this.#bin, '--resume', sessionId];
  }

  async createSession(input: CreateSessionInput): Promise<RunHandle> {
    const sessionId = randomUUID();
    const args = ['--session-id', sessionId];
    if (input.model) args.push('--model', input.model);
    return this.#run(sessionId, input.cwd, input.prompt, args);
  }

  /**
   * Remember the inbox socket a session's hook reported (ADR-027). Ignored while VibeOS runs
   * that session itself: that socket belongs to the short-lived `claude -p` process, not to the
   * window the user has open. A path claimed by a newer session is taken from the older one, so
   * a reused process id never routes a prompt to the wrong session.
   */
  noteInbox(sessionId: string, socketPath: string): void {
    if (this.#runs.has(sessionId)) return;
    for (const [other, path] of this.#inboxes) {
      if (path === socketPath && other !== sessionId) this.#inboxes.delete(other);
    }
    this.#inboxes.set(sessionId, socketPath);
  }

  /**
   * A process of this session ended. Stop delivering live only if it was the one whose socket we
   * hold (or it did not say), so the end of a VibeOS `claude -p` run leaves the window's socket.
   */
  forgetInbox(sessionId: string, socketPath = ''): void {
    const known = this.#inboxes.get(sessionId);
    if (known && (socketPath === '' || socketPath === known)) this.#inboxes.delete(sessionId);
  }

  /**
   * Deliver live into the open window when its inbox is known and accepts the message; otherwise
   * (window closed, socket gone, frame refused) resume headlessly with `claude -p`.
   */
  async sendMessage(input: SendMessageInput): Promise<RunHandle> {
    if (this.#runs.has(input.sessionId)) throw new Error('session is already running a turn');
    const inbox = this.#inboxes.get(input.sessionId);
    if (inbox) {
      try {
        await this.#post(inbox, inboxText(input.prompt));
        this.#cwds.set(input.sessionId, input.cwd);
        return {
          agent: this.agent,
          sessionId: input.sessionId,
          runId: randomUUID(),
          cwd: input.cwd,
          live: true,
        };
      } catch {
        this.#inboxes.delete(input.sessionId);
      }
    }
    return this.#run(input.sessionId, input.cwd, input.prompt, ['--resume', input.sessionId]);
  }

  /**
   * Read the account's usage limits with the smallest possible call (ADR-028): Haiku, no tools,
   * no settings (so no hooks, MCP servers or status line), a one-line system prompt, nothing
   * saved to session history. It still counts a few hundred tokens against the limit it reads.
   * Needs a Claude Code that reports `unifiedWindows` (2.1.170 does not; 2.1.337 does).
   */
  probeLimits(cwd: string, timeoutMs = 60_000): Promise<ClaudeLimits | null> {
    return new Promise((resolve) => {
      let found: ClaudeLimits | null = null;
      let child: ChildLike;
      try {
        child = this.#spawn(this.#bin, PROBE_ARGS, { cwd, env: this.#env });
      } catch {
        resolve(null);
        return;
      }
      const timer = setTimeout(() => child.kill('SIGTERM'), timeoutMs);
      let buffer = '';
      child.stdout?.setEncoding('utf8');
      child.stdout?.on('data', (chunk: string) => {
        buffer += chunk;
        let nl: number;
        while ((nl = buffer.indexOf('\n')) >= 0) {
          const line = buffer.slice(0, nl);
          buffer = buffer.slice(nl + 1);
          try {
            found = limitsFromStreamEvent(JSON.parse(line)) ?? found;
          } catch {
            // Not JSON: ignore.
          }
        }
      });
      child.on('error', () => {
        clearTimeout(timer);
        resolve(null);
      });
      child.on('exit', () => {
        clearTimeout(timer);
        if (found) this.#onLimits(found);
        resolve(found);
      });
      child.stdin?.end('ok');
    });
  }

  async interrupt(sessionId: string): Promise<boolean> {
    const run = this.#runs.get(sessionId);
    if (!run) return false;
    return run.child.kill('SIGINT');
  }

  async close(): Promise<void> {
    for (const run of this.#runs.values()) run.child.kill('SIGTERM');
  }

  #emit(
    sessionId: string,
    cwd: string,
    runId: string,
    part: string,
    type: AgentEvent['eventType'],
    payload: Record<string, unknown>,
  ): void {
    this.#onEvent({
      id: `${AGENT_ID}:${sessionId}:vibeos-run:${runId}:${part}`,
      agent: AGENT_ID,
      sessionId,
      project: basename(cwd),
      eventType: type,
      timestamp: this.#now().toISOString(),
      payload,
    });
  }

  async #run(sessionId: string, cwd: string, prompt: string, extra: string[]): Promise<RunHandle> {
    const runId = randomUUID();
    const args = [
      '-p',
      '--output-format',
      'stream-json',
      '--verbose',
      '--permission-mode',
      this.#mode,
      ...extra,
    ];
    const child = this.#spawn(this.#bin, args, { cwd, env: this.#env });
    this.#runs.set(sessionId, { runId, child, cwd });
    this.#cwds.set(sessionId, cwd);

    let buffer = '';
    let sawResult = false;
    child.stdout?.setEncoding('utf8');
    child.stdout?.on('data', (chunk: string) => {
      buffer += chunk;
      let nl: number;
      while ((nl = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (!line) continue;
        let msg: Record<string, unknown>;
        try {
          msg = JSON.parse(line) as Record<string, unknown>;
        } catch {
          continue;
        }
        const limits = limitsFromStreamEvent(msg);
        if (limits) this.#onLimits(limits);
        if (msg.type === 'system' && msg.subtype === 'init') {
          this.#emit(sessionId, cwd, runId, 'init', 'session.started', {
            source: 'vibeos',
            cwd: typeof msg.cwd === 'string' ? msg.cwd : cwd,
            summary: 'Started by VibeOS',
          });
        } else if (msg.type === 'result') {
          sawResult = true;
          const denials = Array.isArray(msg.permission_denials) ? msg.permission_denials.length : 0;
          if (msg.is_error === true || msg.subtype !== 'success') {
            this.#emit(sessionId, cwd, runId, 'result', 'turn.failed', {
              summary: truncate(`Run failed: ${String(msg.subtype ?? 'error')}`, 120),
            });
          } else if (denials > 0) {
            this.#emit(sessionId, cwd, runId, 'denied', 'notification', {
              summary: `${denials} tool call${denials === 1 ? ' was' : 's were'} denied (permission mode ${this.#mode})`,
            });
          }
        }
      }
    });
    child.on('error', (err) => {
      this.#runs.delete(sessionId);
      this.#emit(sessionId, cwd, runId, 'spawn', 'error', {
        summary: truncate(`Could not start Claude: ${err.message}`, 160),
      });
    });
    child.on('exit', (code, signal) => {
      this.#runs.delete(sessionId);
      if (signal === 'SIGINT') {
        this.#emit(sessionId, cwd, runId, 'exit', 'turn.interrupted', {
          summary: 'Interrupted by VibeOS',
        });
      } else if (!sawResult && code !== 0) {
        this.#emit(sessionId, cwd, runId, 'exit', 'turn.failed', {
          summary: `Claude exited with code ${code ?? 'unknown'}`,
        });
      }
    });
    child.stdin?.end(prompt);
    return { agent: this.agent, sessionId, runId, cwd };
  }
}

/** `claude --version`, or null if the binary cannot run within 5s. */
export function probeVersion(bin: string, spawn: Spawner): Promise<string | null> {
  return new Promise((resolve) => {
    let out = '';
    let child: ChildLike;
    try {
      child = spawn(bin, ['--version'], { cwd: process.cwd(), env: agentEnv(process.env) });
    } catch {
      resolve(null);
      return;
    }
    const timer = setTimeout(() => {
      child.kill('SIGTERM');
      resolve(null);
    }, 5000);
    child.stdout?.setEncoding('utf8');
    child.stdout?.on('data', (c: string) => (out += c));
    child.on('error', () => {
      clearTimeout(timer);
      resolve(null);
    });
    child.on('exit', (code) => {
      clearTimeout(timer);
      resolve(code === 0 ? out.trim().split('\n')[0] || 'unknown' : null);
    });
  });
}
