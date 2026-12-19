import type { Session, StoredEvent } from '@vibeos/core';

/** A skill as the provider itself defines it. Claude and Codex skills are not interchangeable. */
export interface SkillInfo {
  name: string;
  description: string;
  /** Provider-specific scope, e.g. 'user', 'project', 'plugin', 'system'. */
  scope: string;
  path?: string;
}

/** What one provider can do right now. Differences between providers are explicit flags. */
export interface ProviderCapabilities {
  agent: string;
  available: boolean;
  /** Why the provider is unavailable (binary missing, not logged in, disabled in .env). */
  reason?: string;
  createSession: boolean;
  sendMessage: boolean;
  resume: boolean;
  /** Can interrupt sessions VibeOS started. Never the user's own interactive sessions. */
  interrupt: boolean;
  /** Can relay a user's approval decision back to the agent (always via a confirmed action). */
  approvals: boolean;
  skills: SkillInfo[];
  notes: string[];
}

export interface CreateSessionInput {
  cwd: string;
  prompt: string;
  model?: string;
}

export interface SendMessageInput {
  sessionId: string;
  prompt: string;
  /** Working directory of the session (Claude resumes per project directory). */
  cwd: string;
}

/** Returned as soon as a run has started; progress arrives as normal AgentEvents. */
export interface RunHandle {
  agent: string;
  sessionId: string;
  runId: string;
  cwd: string;
  /** Delivered into the session's open window instead of a VibeOS-run process (ADR-027). */
  live?: boolean;
}

export type ApprovalDecision = 'accept' | 'decline';

/**
 * The provider-specific half of an agent provider: everything that changes agent state.
 * Implemented in `packages/integrations/<agent>`. All methods are execute-level and are only
 * called by the server's action runner after user confirmation (ADR-017).
 */
export interface ProviderDriver {
  readonly agent: string;
  capabilities(): Promise<ProviderCapabilities>;
  createSession(input: CreateSessionInput): Promise<RunHandle>;
  sendMessage(input: SendMessageInput): Promise<RunHandle>;
  interrupt(sessionId: string): Promise<boolean>;
  /** cwd of a session this driver started or resumed, if known. */
  knownCwd(sessionId: string): string | undefined;
  /** argv that reopens a session interactively in a terminal (ADR-023). Fixed, never user text. */
  resumeCommand?(sessionId: string): string[];
  resolveApproval?(requestId: string, decision: ApprovalDecision): Promise<void>;
  close?(): Promise<void>;
}

/** Read access to normalized state, implemented once by the server store. */
export interface SessionReader {
  listSessions(): Session[];
  getSession(key: string): Session | undefined;
  listEvents(opts: { sessionKey: string; limit?: number }): StoredEvent[];
}

/** The common interface every agent provider exposes (ADR-016). */
export interface AgentProvider {
  readonly agent: string;
  getCapabilities(): Promise<ProviderCapabilities>;
  listSessions(): Promise<Session[]>;
  getSession(sessionId: string): Promise<Session | null>;
  getSessionEvents(sessionId: string, opts?: { limit?: number }): Promise<StoredEvent[]>;
  createSession(input: CreateSessionInput): Promise<RunHandle>;
  sendMessage(input: SendMessageInput): Promise<RunHandle>;
  interruptSession(sessionId: string): Promise<{ interrupted: boolean }>;
}

/**
 * Compose a provider from the shared, store-backed read side and a provider-specific driver.
 * Reads are identical for every agent because all agents feed the same normalized event log.
 */
export function createAgentProvider(driver: ProviderDriver, reader: SessionReader): AgentProvider {
  const agent = driver.agent;
  const key = (sessionId: string) => `${agent}:${sessionId}`;
  return {
    agent,
    getCapabilities: () => driver.capabilities(),
    listSessions: async () => reader.listSessions().filter((s) => s.agent === agent),
    getSession: async (sessionId) => reader.getSession(key(sessionId)) ?? null,
    getSessionEvents: async (sessionId, opts = {}) =>
      reader.listEvents({ sessionKey: key(sessionId), limit: opts.limit }),
    createSession: (input) => driver.createSession(input),
    sendMessage: (input) => driver.sendMessage(input),
    interruptSession: async (sessionId) => ({ interrupted: await driver.interrupt(sessionId) }),
  };
}

/** Best-known working directory of a session: the driver's memory, then session.started. */
export function sessionCwd(
  driver: ProviderDriver,
  reader: SessionReader,
  sessionId: string,
): string | undefined {
  const known = driver.knownCwd(sessionId);
  if (known) return known;
  const events = reader.listEvents({ sessionKey: `${driver.agent}:${sessionId}`, limit: 1000 });
  for (let i = events.length - 1; i >= 0; i -= 1) {
    const cwd = events[i]!.payload.cwd;
    if (typeof cwd === 'string' && cwd) return cwd;
  }
  return undefined;
}
