import { z } from 'zod';
import type { PermissionLevel } from '@vibeos/core';
import { KNOWN_AGENTS, taskInputSchema } from '@vibeos/core';

/**
 * A thing VibeOS can do, described once for every surface (dashboard, voice, device, agents).
 * `requiredPermissions` lists external scopes (e.g. Slack OAuth scopes) the integration needs.
 */
export interface CapabilityDescriptor {
  id: string;
  title: string;
  description: string;
  kind: 'tool' | 'workflow';
  level: PermissionLevel;
  /** Owning integration: 'vibeos', 'claude-code', 'codex', 'slack', ... */
  integration: string;
  /** Agents that can serve it (empty = not agent-specific). */
  providers: string[];
  requiredPermissions: string[];
  input: z.ZodType;
  output: z.ZodType;
  /** For shared workflows: how each provider implements it. */
  implementations?: Record<string, string>;
}

export interface CapabilityJson extends Omit<CapabilityDescriptor, 'input' | 'output'> {
  inputSchema: unknown;
  outputSchema: unknown;
}

export class CapabilityRegistry {
  readonly #items = new Map<string, CapabilityDescriptor>();

  register(...items: CapabilityDescriptor[]): this {
    for (const item of items) {
      if (this.#items.has(item.id)) throw new Error(`capability ${item.id} already registered`);
      this.#items.set(item.id, item);
    }
    return this;
  }

  get(id: string): CapabilityDescriptor | undefined {
    return this.#items.get(id);
  }

  list(filter: { integration?: string; level?: PermissionLevel } = {}): CapabilityDescriptor[] {
    return [...this.#items.values()].filter(
      (c) =>
        (!filter.integration || c.integration === filter.integration) &&
        (!filter.level || c.level === filter.level),
    );
  }

  /** Validate input for a capability; throws a ZodError on bad input. */
  parseInput(id: string, input: unknown): Record<string, unknown> {
    const cap = this.#items.get(id);
    if (!cap) throw new Error(`unknown capability ${id}`);
    return cap.input.parse(input) as Record<string, unknown>;
  }

  toJSON(): CapabilityJson[] {
    return this.list().map(({ input, output, ...rest }) => ({
      ...rest,
      inputSchema: z.toJSONSchema(input, { io: 'input', unrepresentable: 'any' }),
      outputSchema: z.toJSONSchema(output, { unrepresentable: 'any' }),
    }));
  }
}

// --- Built-in VibeOS capabilities ------------------------------------------------------------

export const agentIdSchema = z.enum(KNOWN_AGENTS);
const prompt = z.string().trim().min(1).max(4000);
const sessionId = z.string().min(1).max(200);

export const createSessionInputSchema = z
  .object({
    agent: agentIdSchema,
    prompt,
    /** Absolute path inside an allowed project root, or a project name resolved against roots. */
    cwd: z.string().max(500).optional(),
    project: z.string().max(200).optional(),
    model: z.string().max(80).optional(),
  })
  .refine((v) => v.cwd || v.project, 'cwd or project is required');
export const sendMessageInputSchema = z.object({
  agent: agentIdSchema,
  sessionId,
  prompt,
  cwd: z.string().max(500).optional(),
});
export const interruptInputSchema = z.object({ agent: agentIdSchema, sessionId });
/** ADR-023: the id ends up in a shell script, so only plain characters are accepted. */
export const openTerminalInputSchema = z.object({
  agent: agentIdSchema,
  sessionId: z.string().regex(/^[\w.:-]{1,128}$/, 'unsupported session id'),
});
export const handoffInputSchema = z.object({
  fromSessionKey: z.string().min(1).max(250),
  toAgent: agentIdSchema,
  instruction: z.string().max(2000).optional(),
});
export const resolveApprovalInputSchema = z.object({
  agent: agentIdSchema,
  requestId: z.string().min(1).max(200),
  decision: z.enum(['accept', 'decline']),
});

const runHandleSchema = z.object({
  agent: z.string(),
  sessionId: z.string(),
  runId: z.string(),
  cwd: z.string(),
});
const sessionsSchema = z.array(z.record(z.string(), z.unknown()));
const nothing = z.object({});

export const BUILTIN_CAPABILITIES: CapabilityDescriptor[] = [
  {
    id: 'agent.list_sessions',
    title: 'List agent sessions',
    description: 'Sessions observed from all agents, newest first.',
    kind: 'tool',
    level: 'read',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: z.object({ agent: agentIdSchema.optional() }),
    output: sessionsSchema,
  },
  {
    id: 'agent.create_session',
    title: 'Start an agent session',
    description: 'Start a new Claude Code or Codex session in a project with a first prompt.',
    kind: 'tool',
    level: 'execute',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: createSessionInputSchema,
    output: runHandleSchema,
  },
  {
    id: 'agent.send_message',
    title: 'Send a prompt to a session',
    description: 'Resume an existing session with a new prompt.',
    kind: 'tool',
    level: 'execute',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: sendMessageInputSchema,
    output: runHandleSchema,
  },
  {
    id: 'agent.interrupt',
    title: 'Interrupt a session',
    description: 'Stop the current turn of a session VibeOS started.',
    kind: 'tool',
    level: 'execute',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: interruptInputSchema,
    output: z.object({ interrupted: z.boolean() }),
  },
  {
    id: 'agent.open_terminal',
    title: 'Open a session in a terminal',
    description:
      'Open a new terminal window on the Mac that resumes the session interactively (ADR-023).',
    kind: 'tool',
    level: 'execute',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: openTerminalInputSchema,
    output: z.object({ opened: z.boolean() }),
  },
  {
    id: 'agent.resolve_approval',
    title: 'Answer an agent approval request',
    description:
      'Relay the user decision for a pending approval of a VibeOS-run thread. Never automatic.',
    kind: 'tool',
    level: 'execute',
    integration: 'vibeos',
    providers: ['codex'],
    requiredPermissions: [],
    input: resolveApprovalInputSchema,
    output: nothing,
  },
  {
    id: 'agent.handoff',
    title: 'Hand a session over to another agent',
    description:
      'Summarize a session (project, task, last action) and start the other agent on it.',
    kind: 'workflow',
    level: 'execute',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: handoffInputSchema,
    output: runHandleSchema,
    implementations: {
      'claude-code': 'claude -p with the handoff prompt in the source project directory',
      codex: 'app-server thread/start + turn/start with the handoff prompt',
    },
  },
  {
    id: 'tasks.list',
    title: 'List tasks',
    description: 'Unified tasks from Slack, voice and the dashboard.',
    kind: 'tool',
    level: 'read',
    integration: 'vibeos',
    providers: [],
    requiredPermissions: [],
    input: z.object({ approvalStatus: z.enum(['proposed', 'approved', 'rejected']).optional() }),
    output: sessionsSchema,
  },
  {
    id: 'tasks.create',
    title: 'Propose a task',
    description: 'Create a task in the proposed state (needs approval).',
    kind: 'tool',
    level: 'prepare',
    integration: 'vibeos',
    providers: [],
    requiredPermissions: [],
    input: taskInputSchema,
    output: z.record(z.string(), z.unknown()),
  },
  {
    id: 'tasks.review',
    title: 'Approve or reject a task',
    description: 'Record the user decision on a proposed task. Does not run it.',
    kind: 'tool',
    level: 'prepare',
    integration: 'vibeos',
    providers: [],
    requiredPermissions: [],
    input: z.object({ id: z.string(), decision: z.enum(['approved', 'rejected']) }),
    output: z.record(z.string(), z.unknown()),
  },
  {
    id: 'workflow.status_report',
    title: 'Status report',
    description: 'Spoken summary of what agents are doing and what needs the user.',
    kind: 'workflow',
    level: 'read',
    integration: 'vibeos',
    providers: [...KNOWN_AGENTS],
    requiredPermissions: [],
    input: nothing,
    output: z.object({ speech: z.string() }),
    implementations: {
      'claude-code': 'hook events in the VibeOS store',
      codex: 'hook / app-server events in the VibeOS store',
    },
  },
];

export function builtinRegistry(): CapabilityRegistry {
  return new CapabilityRegistry().register(...BUILTIN_CAPABILITIES);
}
