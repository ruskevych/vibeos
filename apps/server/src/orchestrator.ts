import { readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import type { ConfirmationSurface, PendingAction, Session, Task, TaskInput } from '@vibeos/core';
import { confirmError, truncate } from '@vibeos/core';
import type {
  AgentProvider,
  CapabilityDescriptor,
  Project,
  ProviderCapabilities,
  ProviderDriver,
  SessionReader,
} from '@vibeos/orchestration';
import {
  builtinRegistry,
  composeHandoffPrompt,
  createAgentProvider,
  isWithin,
  listProjects,
  resolveProjectCwd,
  sessionCwd,
} from '@vibeos/orchestration';
import type { SlackOAuth, SlackReader, TriageResult } from '@vibeos/slack';
import { SLACK_CAPABILITIES, runSlackTriage } from '@vibeos/slack';
import type { Store } from './db/store.ts';
import { ActionRepo, KvRepo, TaskRepo } from './db/work.ts';
import { openInTerminal } from './terminal.ts';

const AGENT_LABEL: Record<string, string> = { 'claude-code': 'Claude', codex: 'Codex' };
const label = (agent: string) => AGENT_LABEL[agent] ?? agent;

export class OrchestrationError extends Error {
  readonly status: number;
  constructor(message: string, status = 400) {
    super(message);
    this.status = status;
  }
}

export interface SlackSetup {
  reader: SlackReader;
  oauth: SlackOAuth | null;
  channels: string[];
  selfUserId?: string;
}

export interface OrchestratorDeps {
  store: Store;
  drivers: ProviderDriver[];
  projectRoots: string[];
  slack?: SlackSetup | null;
  now?: () => Date;
  /** Lists child directory names of a root (injectable for tests). */
  listDirs?: (root: string) => string[];
  onAction?: (action: PendingAction) => void;
  onTask?: (task: Task) => void;
  /** Opens argv in cwd in a terminal window (ADR-023); injectable for tests. */
  openTerminal?: (cwd: string, argv: readonly string[]) => Promise<void>;
  /** process.platform, injectable for tests. */
  platform?: string;
}

export type ChangeListener = { onAction?: (a: PendingAction) => void; onTask?: (t: Task) => void };

function defaultListDirs(root: string): string[] {
  try {
    return readdirSync(root).filter((d) => {
      try {
        return statSync(join(root, d)).isDirectory();
      } catch {
        return false;
      }
    });
  } catch {
    return [];
  }
}

/**
 * Server-side orchestration: capability registry, agent providers, confirmed actions, tasks and
 * the Slack workflow. Execute-level work only runs through propose() → confirm() (ADR-017), and
 * everything a confirmation runs (cwd, prompt, target session) is resolved at proposal time so
 * the user confirms exactly what executes.
 */
export class Orchestrator {
  readonly registry = builtinRegistry().register(...(SLACK_CAPABILITIES as CapabilityDescriptor[]));
  readonly tasks: TaskRepo;
  readonly actions: ActionRepo;
  readonly kv: KvRepo;
  readonly #store: Store;
  readonly #drivers = new Map<string, ProviderDriver>();
  readonly #providers = new Map<string, AgentProvider>();
  readonly #roots: string[];
  readonly #listDirs: (root: string) => string[];
  readonly #now: () => Date;
  readonly slack: SlackSetup | null;
  readonly #openTerminal: (cwd: string, argv: readonly string[]) => Promise<void>;
  readonly #platform: string;
  listener: ChangeListener;

  constructor(deps: OrchestratorDeps) {
    this.#store = deps.store;
    this.tasks = new TaskRepo(deps.store.db);
    this.actions = new ActionRepo(deps.store.db);
    this.kv = new KvRepo(deps.store.db);
    this.#roots = deps.projectRoots;
    this.#listDirs = deps.listDirs ?? defaultListDirs;
    this.#now = deps.now ?? (() => new Date());
    this.slack = deps.slack ?? null;
    this.#openTerminal = deps.openTerminal ?? openInTerminal;
    this.#platform = deps.platform ?? process.platform;
    this.listener = { onAction: deps.onAction, onTask: deps.onTask };
    const reader: SessionReader = {
      listSessions: () => deps.store.listSessions(),
      getSession: (k) => deps.store.getSession(k),
      listEvents: (o) => deps.store.listEvents(o),
    };
    for (const d of deps.drivers) {
      this.#drivers.set(d.agent, d);
      this.#providers.set(d.agent, createAgentProvider(d, reader));
    }
  }

  get reader(): SessionReader {
    return {
      listSessions: () => this.#store.listSessions(),
      getSession: (k) => this.#store.getSession(k),
      listEvents: (o) => this.#store.listEvents(o),
    };
  }

  provider(agent: string): AgentProvider | undefined {
    return this.#providers.get(agent);
  }

  async providerCapabilities(): Promise<ProviderCapabilities[]> {
    return Promise.all([...this.#drivers.values()].map((d) => d.capabilities()));
  }

  /** Child directories of the roots plus session working directories inside the roots. */
  projects(): Project[] {
    const out = listProjects(this.#roots, this.#listDirs);
    const names = new Set(out.map((p) => p.cwd));
    for (const s of this.#store.listSessions()) {
      const driver = this.#drivers.get(s.agent);
      const cwd = driver ? sessionCwd(driver, this.reader, s.sessionId) : undefined;
      if (cwd && !names.has(cwd) && this.#roots.some((r) => isWithin(r, cwd))) {
        names.add(cwd);
        out.push({ name: s.project || cwd, cwd });
      }
    }
    return out;
  }

  #driver(agent: string): ProviderDriver {
    const d = this.#drivers.get(agent);
    if (!d) throw new OrchestrationError(`${label(agent)} is not enabled`, 409);
    return d;
  }

  #cwdFor(agent: string, session: Session, explicit?: string): string {
    const driver = this.#driver(agent);
    const candidates = [
      explicit,
      sessionCwd(driver, this.reader, session.sessionId),
      this.projects().find((p) => p.name === session.project)?.cwd,
    ].filter((c): c is string => Boolean(c));
    const cwd = candidates[0];
    if (!cwd)
      throw new OrchestrationError(`unknown working directory for ${session.project || 'session'}`);
    if (!this.#roots.some((r) => isWithin(r, cwd)))
      throw new OrchestrationError('cwd is outside the project roots');
    return cwd;
  }

  /**
   * Validate and resolve an execute-level request into a pending action. Nothing runs here.
   */
  propose(capabilityId: string, raw: unknown, requestedBy: string): PendingAction {
    const cap = this.registry.get(capabilityId);
    if (!cap) throw new OrchestrationError(`unknown capability ${capabilityId}`, 404);
    if (cap.level !== 'execute')
      throw new OrchestrationError(`${capabilityId} is not an execute action`);
    let params: Record<string, unknown>;
    try {
      params = this.registry.parseInput(capabilityId, raw);
    } catch (err) {
      throw new OrchestrationError(`invalid input: ${(err as Error).message.slice(0, 300)}`);
    }
    const { resolved, preview } = this.#resolve(capabilityId, params);
    const action = this.actions.propose(
      { capability: capabilityId, params: resolved, preview, requestedBy },
      this.#now(),
    );
    this.listener.onAction?.(action);
    return action;
  }

  #resolve(
    id: string,
    p: Record<string, unknown>,
  ): { resolved: Record<string, unknown>; preview: string } {
    const agent = String(p.agent ?? p.toAgent ?? '');
    switch (id) {
      case 'agent.create_session': {
        this.#driver(agent);
        const r = resolveProjectCwd(this.#roots, this.projects(), {
          cwd: p.cwd as string | undefined,
          project: p.project as string | undefined,
        });
        if ('error' in r) throw new OrchestrationError(r.error);
        const project = r.cwd.split('/').pop();
        return {
          resolved: { agent, cwd: r.cwd, prompt: p.prompt, model: p.model },
          preview: `Start ${label(agent)} in ${project}: "${truncate(String(p.prompt), 80)}"`,
        };
      }
      case 'agent.send_message': {
        const session = this.#store.getSession(`${agent}:${String(p.sessionId)}`);
        if (!session) throw new OrchestrationError('unknown session', 404);
        const cwd = this.#cwdFor(agent, session, p.cwd as string | undefined);
        return {
          resolved: { agent, sessionId: p.sessionId, cwd, prompt: p.prompt },
          // The whole prompt (up to 300 characters): the confirming person must see what is sent.
          preview: `Send to ${label(agent)} (${session.project}): "${truncate(String(p.prompt), 300)}"`,
        };
      }
      case 'agent.interrupt': {
        this.#driver(agent);
        const session = this.#store.getSession(`${agent}:${String(p.sessionId)}`);
        if (!session) throw new OrchestrationError('unknown session', 404);
        return { resolved: p, preview: `Interrupt ${label(agent)} in ${session.project}` };
      }
      case 'agent.open_terminal': {
        if (this.#platform !== 'darwin')
          throw new OrchestrationError('opening a terminal works only on macOS', 409);
        const driver = this.#driver(agent);
        if (!driver.resumeCommand)
          throw new OrchestrationError(`${label(agent)} sessions cannot be resumed`, 409);
        const session = this.#store.getSession(`${agent}:${String(p.sessionId)}`);
        if (!session) throw new OrchestrationError('unknown session', 404);
        if (this.#roots.length === 0)
          throw new OrchestrationError('no project roots configured (VIBEOS_PROJECT_ROOTS)', 409);
        // Only the session's own recorded folder: a project-name guess could pick the wrong one.
        const cwd = sessionCwd(driver, this.reader, session.sessionId);
        if (!cwd)
          throw new OrchestrationError(
            `the folder of ${session.project || 'this session'} is not known yet (it is recorded from the next prompt)`,
            409,
          );
        if (!this.#roots.some((r) => isWithin(r, cwd)))
          throw new OrchestrationError('cwd is outside the project roots', 409);
        return {
          resolved: {
            agent,
            sessionId: session.sessionId,
            cwd,
            argv: driver.resumeCommand(session.sessionId),
          },
          preview: `Open ${label(agent)} (${session.project || cwd}) in a terminal`,
        };
      }
      case 'agent.resolve_approval': {
        const driver = this.#driver(agent);
        if (!driver.resolveApproval)
          throw new OrchestrationError(
            `${label(agent)} approvals cannot be answered from VibeOS`,
            409,
          );
        return {
          resolved: p,
          preview: `${p.decision === 'accept' ? 'Approve' : 'Decline'} ${label(agent)} request ${String(p.requestId)}`,
        };
      }
      case 'agent.handoff': {
        const from = this.#store.getSession(String(p.fromSessionKey));
        if (!from) throw new OrchestrationError('unknown source session', 404);
        this.#driver(agent);
        const cwd = this.#cwdFor(from.agent, from);
        const events = this.#store.listEvents({ sessionKey: from.key, limit: 50 });
        const prompt = composeHandoffPrompt(from, events, p.instruction as string | undefined);
        return {
          resolved: { fromSessionKey: from.key, toAgent: agent, cwd, prompt },
          preview: `Hand ${from.project} from ${label(from.agent)} to ${label(agent)}`,
        };
      }
      default:
        throw new OrchestrationError(`${id} cannot be proposed`, 400);
    }
  }

  /** Run a pending action after a trusted confirmation. */
  async confirm(id: string, surface: ConfirmationSurface): Promise<PendingAction> {
    const now = this.#now();
    const action = this.actions.get(id, now);
    if (!action) throw new OrchestrationError('unknown action', 404);
    const err = confirmError(action, surface, now);
    if (err) throw new OrchestrationError(err, 409);
    let current = this.actions.transition(
      action,
      { status: 'running', confirmedBy: surface, confirmedAt: now.toISOString() },
      surface,
      null,
      now,
    );
    this.listener.onAction?.(current);
    try {
      const result = await this.#execute(current);
      current = this.actions.transition(
        current,
        { status: 'succeeded', result, finishedAt: this.#now().toISOString() },
        'system',
        null,
        this.#now(),
      );
    } catch (e) {
      const message = truncate((e as Error).message, 300);
      current = this.actions.transition(
        current,
        { status: 'failed', error: message, finishedAt: this.#now().toISOString() },
        'system',
        message,
        this.#now(),
      );
    }
    this.listener.onAction?.(current);
    return current;
  }

  cancel(id: string, actor: string): PendingAction {
    const now = this.#now();
    const action = this.actions.get(id, now);
    if (!action) throw new OrchestrationError('unknown action', 404);
    if (action.status !== 'pending')
      throw new OrchestrationError(`action is ${action.status}`, 409);
    const next = this.actions.transition(action, { status: 'cancelled' }, actor, null, now);
    this.listener.onAction?.(next);
    return next;
  }

  async #execute(a: PendingAction): Promise<Record<string, unknown>> {
    const p = a.params;
    switch (a.capability) {
      case 'agent.create_session':
        return {
          ...(await this.#driver(String(p.agent)).createSession({
            cwd: String(p.cwd),
            prompt: String(p.prompt),
            model: p.model as string | undefined,
          })),
        };
      case 'agent.send_message':
        return {
          ...(await this.#driver(String(p.agent)).sendMessage({
            sessionId: String(p.sessionId),
            cwd: String(p.cwd),
            prompt: String(p.prompt),
          })),
        };
      case 'agent.interrupt':
        return { interrupted: await this.#driver(String(p.agent)).interrupt(String(p.sessionId)) };
      case 'agent.open_terminal':
        await this.#openTerminal(String(p.cwd), (p.argv as unknown[]).map(String));
        return { opened: true };
      case 'agent.resolve_approval':
        await this.#driver(String(p.agent)).resolveApproval!(
          String(p.requestId),
          p.decision as 'accept' | 'decline',
        );
        return {};
      case 'agent.handoff':
        return {
          ...(await this.#driver(String(p.toAgent)).createSession({
            cwd: String(p.cwd),
            prompt: String(p.prompt),
          })),
        };
      default:
        throw new Error(`no executor for ${a.capability}`);
    }
  }

  // --- Tasks (prepare level) --------------------------------------------------------------------

  createTask(input: TaskInput): { task: Task; duplicate: boolean } {
    const res = this.tasks.create(input, this.#now());
    if (!res.duplicate) this.listener.onTask?.(res.task);
    return res;
  }

  reviewTask(id: string, decision: 'approved' | 'rejected'): Task {
    const t = this.tasks.update(id, { approvalStatus: decision }, this.#now());
    if (!t) throw new OrchestrationError('unknown task', 404);
    this.listener.onTask?.(t);
    return t;
  }

  // --- Slack (read + prepare) ---------------------------------------------------------------------

  async slackStatus(): Promise<{
    configured: boolean;
    connected: boolean;
    teamName?: string;
    channels: number;
  }> {
    if (!this.slack) return { configured: false, connected: false, channels: 0 };
    const status = this.slack.oauth?.status() ?? { connected: false };
    return { configured: true, ...status, channels: this.slack.channels.length };
  }

  /**
   * "Check the latest Slack messages": triage, then save new candidates as proposed tasks.
   * Never sends anything to Slack.
   */
  async slackTriage(opts: { channels?: string[]; since?: Date } = {}): Promise<{
    result: TriageResult;
    proposed: Task[];
  }> {
    if (!this.slack) throw new OrchestrationError('Slack is not configured', 409);
    const now = this.#now();
    const last = this.kv.get('slack.lastCheck');
    const since =
      opts.since ?? (last ? new Date(last) : new Date(now.getTime() - 24 * 3600 * 1000));
    const channels = opts.channels ?? this.slack.channels;
    if (channels.length === 0)
      throw new OrchestrationError('no Slack channels configured (VIBEOS_SLACK_CHANNELS)');
    const result = await runSlackTriage(this.slack.reader, this.tasks.list({ limit: 1000 }), {
      channels,
      since,
      selfUserId: this.slack.selfUserId,
      projects: this.projects().map((p) => p.name),
    });
    const proposed: Task[] = [];
    for (const c of result.candidates) {
      const { task, duplicate } = this.createTask(c.input);
      if (!duplicate) proposed.push(task);
    }
    if (result.errors.length < channels.length)
      this.kv.set('slack.lastCheck', now.toISOString(), now);
    return { result, proposed };
  }
}
