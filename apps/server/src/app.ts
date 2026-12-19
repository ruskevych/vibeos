import { appendFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import Fastify, { LogController } from 'fastify';
import websocket from '@fastify/websocket';
import type { WebSocket } from 'ws';
import type { AgentEvent, PendingAction, Session, StoredEvent, Task } from '@vibeos/core';
import {
  agentEventSchema,
  answerSubmissionSchema,
  attentionQueue,
  deviceSummary,
  overview,
  sessionKey,
  truncate,
} from '@vibeos/core';
import {
  INBOX_HEADER,
  STATUS_PATH,
  askHookAnswer,
  limitsFromStatusLine,
  normalizeHook,
  parseAskUserQuestion,
  parsePermissionRequest,
  permissionHookDecision,
  settledPermission,
  settledQuestion,
  statusLineText,
  validInboxPath,
} from '@vibeos/claude-code';
import { LimitsProbe, LimitsStore } from './limits.ts';
import { normalizeCodexHook } from '@vibeos/codex';
import { parseIntent, respond, voiceIntentSchema } from '@vibeos/voice';
import type { Config } from './config.ts';
import {
  DEFAULT_ANSWER_WINDOW_SECONDS,
  DEFAULT_APPROVAL_WINDOW_SECONDS,
  VERSION,
} from './config.ts';
import type { IngestResult, Store } from './db/store.ts';
import { isLocalRequest, requireLocal, requireLocalOrToken } from './auth.ts';
import { registerDashboard } from './dashboard.ts';
import { Orchestrator } from './orchestrator.ts';
import { registerOrchestrationRoutes, sameOrigin } from './routes/orchestration.ts';
import type { SpeechToText, TextToSpeech } from '@vibeos/voice';
import { VoiceGateway } from './voice-gateway.ts';
import type { QuestionView } from './questions.ts';
import { QuestionBroker } from './questions.ts';
import type { PermissionView } from './permissions.ts';
import { PermissionBroker } from './permissions.ts';

export interface AppDeps {
  store: Store;
  config: Pick<Config, 'deviceToken'> &
    Partial<Pick<Config, 'captureDir' | 'answerWindowSeconds' | 'approvalWindowSeconds'>>;
  logger?: boolean;
  now?: () => Date;
  /** Orchestration layer (providers, actions, tasks, Slack). Defaults to one with no drivers. */
  orchestrator?: Orchestrator;
  stt?: SpeechToText | null;
  tts?: TextToSpeech | null;
  /** Receives the app's ingest function (for events produced outside HTTP, e.g. agent drivers). */
  bindIngest?: (ingest: (event: AgentEvent) => void) => void;
  /** Receives Claude sessions' inbox sockets from the observation hook (ADR-027). */
  claudeInbox?: ClaudeInbox;
  /** Latest Claude usage limits (ADR-028). Shared with the Claude driver. */
  limits?: LimitsStore;
  /** Runs one tiny Claude call that reports limits (ADR-028); absent = never probe. */
  probeLimits?: () => Promise<unknown>;
  limitsProbeMinutes?: number;
}

export interface ClaudeInbox {
  noteInbox(sessionId: string, socketPath: string): void;
  /** `socketPath` is the ending process's socket ('' if unknown). */
  forgetInbox(sessionId: string, socketPath: string): void;
}

interface DeviceInfo {
  id: string;
  ip: string;
  lastSeen: string;
}

/** Messages pushed over /ws. Clients resync via GET /api/overview on (re)connect. */
export type ServerMessage =
  | { type: 'hello'; version: string; serverTime: string }
  | { type: 'event'; event: StoredEvent; session: Session }
  | { type: 'session'; session: Session }
  | { type: 'action'; action: PendingAction }
  | { type: 'task'; task: Task }
  | { type: 'questions'; questions: QuestionView[] }
  | { type: 'permissions'; permissions: PermissionView[] };

export async function buildApp({
  store,
  config,
  logger = false,
  now = () => new Date(),
  orchestrator,
  stt = null,
  tts = null,
  bindIngest,
  claudeInbox,
  limits = new LimitsStore(),
  probeLimits,
  limitsProbeMinutes = 0,
}: AppDeps) {
  const app = Fastify({
    logger,
    logController: new LogController({ disableRequestLogging: true }),
    bodyLimit: 256 * 1024,
  });
  const startedAt = now();
  const sockets = new Set<WebSocket>();
  const devices = new Map<string, DeviceInfo>();
  const authed = requireLocalOrToken(config.deviceToken);

  function broadcast(msg: ServerMessage): void {
    const data = JSON.stringify(msg);
    for (const ws of sockets) if (ws.readyState === ws.OPEN) ws.send(data);
  }

  const orch = orchestrator ?? new Orchestrator({ store, drivers: [], projectRoots: [], now });
  const questions = new QuestionBroker({
    now: () => now().getTime(),
    onChange: () => broadcast({ type: 'questions', questions: questions.list() }),
  });
  const answerWindowMs = (config.answerWindowSeconds ?? DEFAULT_ANSWER_WINDOW_SECONDS) * 1000;
  const permissions = new PermissionBroker({
    now: () => now().getTime(),
    onChange: () => broadcast({ type: 'permissions', permissions: permissions.list() }),
  });
  const approvalWindowMs = (config.approvalWindowSeconds ?? DEFAULT_APPROVAL_WINDOW_SECONDS) * 1000;
  // Held answer requests must not delay shutdown; releasing them replies "no decision".
  app.addHook('preClose', async () => {
    questions.releaseAll('shutdown');
    permissions.releaseAll('shutdown');
  });

  function ingest(event: AgentEvent): IngestResult {
    const result = store.ingest(event, now());
    if (!result.duplicate)
      broadcast({ type: 'event', event: result.event, session: result.session });
    return result;
  }
  bindIngest?.((event) => void ingest(event));

  await app.register(websocket);

  app.get('/health', async () => ({
    status: store.ping() ? 'ok' : 'degraded',
    version: VERSION,
    uptimeSeconds: Math.round((now().getTime() - startedAt.getTime()) / 1000),
  }));

  // --- Ingestion -----------------------------------------------------------------------------

  /** Generic ingestion of already-normalized events (adapters, scripts, tests). */
  app.post('/api/events', { preHandler: authed }, async (req, reply) => {
    const parsed = agentEventSchema.safeParse(req.body);
    if (!parsed.success)
      return reply.code(400).send({ error: 'invalid event', issues: parsed.error.issues });
    const result = ingest(parsed.data);
    return reply
      .code(202)
      .send(result.duplicate ? { duplicate: true } : { duplicate: false, seq: result.event.seq });
  });

  function capture(agent: string, body: unknown): void {
    if (!config.captureDir) return;
    // Debug aid for mapping work. Raw payloads are unredacted: keep local.
    mkdirSync(config.captureDir, { recursive: true });
    appendFileSync(join(config.captureDir, `${agent}.jsonl`), `${JSON.stringify(body)}\n`);
  }

  /**
   * Agent observation hook targets (loopback only). Always answer 204 with an empty body so these
   * hooks can never block or alter the agent (Claude reads a JSON body as a hook decision; Codex's
   * curl forwarder discards output anyway). Only `/ask` and `/permission` below may answer.
   */
  const hookRoute = (
    agent: string,
    normalize: (raw: unknown, receivedAt: Date) => AgentEvent | null,
    onEvent?: (event: AgentEvent, headers: Record<string, unknown>, raw: unknown) => void,
  ) =>
    app.post(`/hooks/${agent}`, { preHandler: requireLocal() }, async (req, reply) => {
      try {
        capture(agent, req.body);
        const event = normalize(req.body, now());
        if (event) {
          ingest(event);
          onEvent?.(event, req.headers, req.body);
        } else req.log.warn(`ignored ${agent} hook payload`);
      } catch (err) {
        req.log.error(err, `failed to ingest ${agent} hook`);
      }
      return reply.code(204).send();
    });
  hookRoute('claude-code', normalizeHook, (event, headers, raw) => {
    // The terminal answered a held permission prompt first, or the turn is over (ADR-040).
    const settled = settledPermission(raw);
    if (settled) permissions.settle(sessionKey('claude-code', settled.sessionId), settled.callKey);
    // Claude's own question dialog answered first, or the turn is over (ADR-042).
    const asked = settledQuestion(raw);
    if (asked) questions.settle(sessionKey('claude-code', asked.sessionId));
    if (!claudeInbox) return;
    const header = headers[INBOX_HEADER];
    if (event.eventType === 'session.ended') {
      return claudeInbox.forgetInbox(event.sessionId, typeof header === 'string' ? header : '');
    }
    const socket = validInboxPath(header);
    if (socket) claudeInbox.noteInbox(event.sessionId, socket);
  });
  hookRoute('codex', normalizeCodexHook);

  /**
   * Claude Code status line (ADR-028, loopback only). The input carries the session's cwd and
   * costs too: keep only `rate_limits`, never capture the body. Answers the text the status line
   * prints ("5h 48% · 7d 31%", or empty). Not a hook, so the body is not a decision.
   */
  app.post(STATUS_PATH, { preHandler: requireLocal() }, async (req, reply) => {
    const seen = limitsFromStatusLine(req.body);
    if (seen) limits.update(seen, now());
    return reply.type('text/plain; charset=utf-8').send(statusLineText(limits.current(now())));
  });

  /**
   * Claude Code AskUserQuestion answer hook (ADR-015, opt-in via `hooks:install --answers`).
   * A PermissionRequest is held while the question is offered on the K10/dashboard; Claude's own
   * dialog stays answerable meanwhile (ADR-042). Replies 200 with the documented `allow` +
   * `updatedInput.answers` body ONLY after a person answered; every other outcome (window
   * expired, "answer in terminal", the dialog answered first, hook connection closed, shutdown,
   * any other tool or payload) replies 204 = no decision. A PreToolUse from an older install is
   * never held: Claude shows the dialog only after PreToolUse hooks return.
   */
  app.post('/hooks/claude-code/ask', { preHandler: requireLocal() }, async (req, reply) => {
    let ask = null;
    try {
      capture('claude-code', req.body);
      // Same id as the observation hook's event for this tool call, so whichever lands first wins.
      const event = normalizeHook(req.body, now());
      if (event) ingest(event);
      ask = parseAskUserQuestion(req.body);
    } catch (err) {
      req.log.error(err, 'failed to read AskUserQuestion hook');
    }
    if (!ask || ask.event !== 'PermissionRequest' || answerWindowMs <= 0)
      return reply.code(204).send();

    const key = sessionKey('claude-code', ask.sessionId);
    const { id, outcome } = questions.open(
      {
        sessionKey: key,
        agent: 'claude-code',
        sessionId: ask.sessionId,
        project: ask.project,
        questions: ask.questions,
      },
      answerWindowMs,
    );
    // Claude closes the connection when its dialog is dismissed or the turn is interrupted.
    reply.raw.on('close', () => {
      if (!reply.raw.writableEnded) questions.release(id, 'cancelled');
    });
    const result = await outcome;
    if (result.kind !== 'answered') return reply.code(204).send();
    try {
      return reply.code(200).send(askHookAnswer(ask, result.answers));
    } catch (err) {
      req.log.error(err, 'failed to build AskUserQuestion answer');
      return reply.code(204).send();
    }
  });

  /**
   * Claude Code permission hook (ADR-040, opt-in via `hooks:install --approvals`). Holds the
   * request while the call is offered on the K10/dashboard; the terminal dialog stays usable the
   * whole time. Replies 200 with allow or deny ONLY after a person decided; every other outcome
   * (window expired, the terminal answered, connection closed, shutdown, a tool VibeOS never
   * decides, any other payload) replies 204 = no decision.
   */
  app.post('/hooks/claude-code/permission', { preHandler: requireLocal() }, async (req, reply) => {
    let request = null;
    try {
      capture('claude-code', req.body);
      // Same id as the observation hook's event for this payload, so whichever lands first wins.
      const event = normalizeHook(req.body, now());
      if (event) ingest(event);
      request = parsePermissionRequest(req.body);
    } catch (err) {
      req.log.error(err, 'failed to read PermissionRequest hook');
    }
    if (!request || approvalWindowMs <= 0) return reply.code(204).send();

    const { id, outcome } = permissions.open(
      {
        sessionKey: sessionKey('claude-code', request.sessionId),
        agent: 'claude-code',
        sessionId: request.sessionId,
        project: request.project,
        tool: request.tool,
        preview: request.preview,
        detail: request.detail,
        complete: request.complete,
        callKey: request.callKey,
      },
      approvalWindowMs,
    );
    // Claude closes the connection when the terminal answers "No" (verified, 2.1.170).
    reply.raw.on('close', () => {
      if (!reply.raw.writableEnded) permissions.release(id, 'cancelled');
    });
    const result = await outcome;
    if (result.kind !== 'decided') return reply.code(204).send();
    return reply.code(200).send(permissionHookDecision(result.behavior));
  });

  // --- Read APIs -----------------------------------------------------------------------------

  app.get('/api/overview', { preHandler: authed }, async () => {
    const sessions = store.listSessions();
    return {
      overview: overview(sessions, now()),
      attention: attentionQueue(sessions),
      sessions,
      recent: store.listEvents({ limit: 50 }),
    };
  });

  app.get('/api/sessions', { preHandler: authed }, async () => store.listSessions());

  app.get<{ Params: { key: string } }>(
    '/api/sessions/:key',
    { preHandler: authed },
    async (req, reply) => {
      const session = store.getSession(req.params.key);
      if (!session) return reply.code(404).send({ error: 'not found' });
      return { session, events: store.listEvents({ sessionKey: session.key, limit: 200 }) };
    },
  );

  app.post<{ Params: { key: string } }>(
    '/api/sessions/:key/dismiss',
    { preHandler: authed },
    async (req, reply) => {
      const session = store.dismissAttention(req.params.key);
      if (!session) return reply.code(404).send({ error: 'not found' });
      broadcast({ type: 'session', session });
      return { session };
    },
  );

  app.get('/api/attention', { preHandler: authed }, async () =>
    attentionQueue(store.listSessions()),
  );

  app.get<{ Querystring: { since?: string; limit?: string; session?: string } }>(
    '/api/events',
    { preHandler: authed },
    async (req) => {
      const since = req.query.since !== undefined ? Number(req.query.since) : undefined;
      return store.listEvents({
        sinceSeq: Number.isFinite(since) ? since : undefined,
        limit: req.query.limit ? Number(req.query.limit) : undefined,
        sessionKey: req.query.session,
      });
    },
  );

  /** Compact polling endpoint for the K10. `X-Device-Id` is recorded for connection health. */
  app.get('/api/device/summary', { preHandler: authed }, async (req) => {
    const id = String(req.headers['x-device-id'] ?? 'unknown').slice(0, 64);
    devices.set(id, { id, ip: req.ip, lastSeen: now().toISOString() });
    const at = now();
    // Only relevant sessions (ADR-034); one with an open question or permission prompt stays.
    const asked = new Set(
      [...questions.list(), ...permissions.list()].map((item) => item.sessionKey),
    );
    const summary = deviceSummary(store.listSessions(), at, 12, asked);
    // `q`: id of a question the device can answer for that session (ADR-015); `qe`: seconds
    // left to answer it. `actions`: pending execute actions the K10 can confirm with a hold
    // (ADR-017, ADR-024). `pa`: id of a held permission prompt the device can allow or deny
    // (ADR-040); `pe`: seconds left.
    return {
      ...summary,
      questions: questions.list().length,
      actions: deviceActions(orch.actions.list(at, { status: 'pending', limit: 20 }), at),
      // `lim`: Claude usage limits, percent used and seconds to reset (ADR-028); null if unknown.
      lim: limits.forDevice(at),
      sessions: summary.sessions.map((s) => {
        const q = questions.forSession(s.k);
        const pa = permissions.forSession(s.k);
        return {
          ...s,
          q,
          qe: q ? (questions.get(q)?.expiresInS ?? 0) : null,
          ...(pa ? { pa, pe: permissions.get(pa)?.expiresInS ?? 0 } : {}),
        };
      }),
    };
  });

  // --- Agent questions (ADR-015) -------------------------------------------------------------

  app.get('/api/questions', { preHandler: authed }, async () => questions.list());

  app.get<{ Params: { id: string } }>(
    '/api/questions/:id',
    { preHandler: authed },
    async (req, reply) => {
      const view = questions.get(req.params.id);
      return view ?? reply.code(404).send({ error: 'unknown or closed question' });
    },
  );

  /** Deliver a person's answer. First valid answer wins; an identical resend is a no-op. */
  app.post<{ Params: { id: string } }>(
    '/api/questions/:id/answer',
    { preHandler: authed },
    async (req, reply) => {
      const parsed = answerSubmissionSchema.safeParse(req.body);
      if (!parsed.success)
        return reply.code(400).send({ error: 'invalid answer', issues: parsed.error.issues });
      const source = parsed.data.source ?? 'dashboard';
      const res = questions.answer(req.params.id, parsed.data.answers, source);
      if (!res.ok) return reply.code(res.code).send({ error: res.error });
      if (res.duplicate) return { status: 'answered', duplicate: true };
      const ctx = res.context;
      // Audit trail without the answer text (ADR-012).
      ingest({
        id: `vibeos:question:${req.params.id}:answered`,
        agent: ctx.agent,
        sessionId: ctx.sessionId,
        project: ctx.project,
        eventType: 'notification',
        timestamp: now().toISOString(),
        payload: { kind: 'question.answered', summary: `Answered from ${source}`, source },
      });
      return { status: 'answered', duplicate: false };
    },
  );

  /** Give the question back to the agent's own UI (e.g. the Claude terminal dialog). */
  app.post<{ Params: { id: string } }>(
    '/api/questions/:id/release',
    { preHandler: authed },
    async (req, reply) => {
      if (questions.release(req.params.id, 'terminal')) return { status: 'released' };
      const state = questions.state(req.params.id);
      if (state === 'unknown') return reply.code(404).send({ error: 'unknown question' });
      return reply.code(409).send({ error: `question already ${state}` });
    },
  );

  // --- Claude permission prompts (ADR-040) ----------------------------------------------------

  app.get('/api/permissions', { preHandler: authed }, async () => permissions.list());

  app.get<{ Params: { id: string } }>(
    '/api/permissions/:id',
    { preHandler: authed },
    async (req, reply) => {
      const view = permissions.get(req.params.id);
      return view ?? reply.code(404).send({ error: 'unknown or closed permission request' });
    },
  );

  /**
   * A person's allow or deny. The surface comes from the connection (loopback = dashboard,
   * token = K10), never from the body. No other code path calls `permissions.decide`.
   */
  app.post<{ Params: { id: string } }>(
    '/api/permissions/:id/decide',
    { preHandler: [authed, sameOrigin] },
    async (req, reply) => {
      const behavior = (req.body as { behavior?: unknown } | null)?.behavior;
      if (behavior !== 'allow' && behavior !== 'deny')
        return reply.code(400).send({ error: 'behavior must be allow or deny' });
      const source = isLocalRequest(req) ? 'dashboard' : 'k10';
      const res = permissions.decide(req.params.id, behavior, source);
      if (!res.ok) return reply.code(res.code).send({ error: res.error });
      if (res.duplicate)
        return { status: behavior === 'allow' ? 'allowed' : 'denied', duplicate: true };
      const ctx = res.context;
      const verb = behavior === 'allow' ? 'Allowed' : 'Denied';
      // Audit trail: the decision, where it came from and a redacted one-line preview.
      ingest({
        id: `vibeos:permission:${req.params.id}:decided`,
        agent: ctx.agent,
        sessionId: ctx.sessionId,
        project: ctx.project,
        eventType: 'notification',
        timestamp: now().toISOString(),
        payload: {
          kind: 'permission.decided',
          summary: truncate(`${verb} from ${source}: ${ctx.preview}`, 200),
          decision: behavior,
          source,
          tool: ctx.tool,
        },
      });
      return { status: behavior === 'allow' ? 'allowed' : 'denied', duplicate: false };
    },
  );

  app.get('/api/system', { preHandler: authed }, async () => ({
    version: VERSION,
    startedAt: startedAt.toISOString(),
    db: store.stats(),
    websocketClients: sockets.size,
    devices: [...devices.values()],
  }));

  // --- Voice ---------------------------------------------------------------------------------

  /**
   * Answer a voice request. Body: a normalized intent `{intent, slots}` (K10 offline commands)
   * or `{text}` (a transcript from any speech-to-text engine, parsed by the rules parser).
   * Read-only: responses may carry UI-only device actions, never agent actions.
   */
  app.post('/api/voice/intent', { preHandler: authed }, async (req, reply) => {
    const body = (req.body ?? {}) as { text?: unknown };
    let intent;
    if (typeof body.text === 'string') {
      intent = parseIntent(body.text.slice(0, 500));
      if (!intent) return { understood: false, speech: "Sorry, I didn't get that." };
    } else {
      const parsed = voiceIntentSchema.safeParse(req.body);
      if (!parsed.success)
        return reply.code(400).send({ error: 'invalid intent', issues: parsed.error.issues });
      intent = parsed.data;
    }
    return { understood: true, ...respond(intent, store.listSessions(), now()) };
  });

  // --- Live updates --------------------------------------------------------------------------

  app.get(
    '/ws',
    { websocket: true, preHandler: requireLocalOrToken(config.deviceToken, true) },
    (socket) => {
      sockets.add(socket);
      socket.send(
        JSON.stringify({
          type: 'hello',
          version: VERSION,
          serverTime: now().toISOString(),
        } satisfies ServerMessage),
      );
      socket.on('close', () => sockets.delete(socket));
    },
  );

  // --- Orchestration (ADR-016..020) ---------------------------------------------------------------

  orch.listener = {
    onAction: (action) => broadcast({ type: 'action', action }),
    onTask: (task) => broadcast({ type: 'task', task }),
  };
  registerOrchestrationRoutes(app, {
    orch,
    gateway: new VoiceGateway(orch, now),
    authed,
    stt,
    tts,
  });

  registerDashboard(app);

  // Keep Claude limits fresh for a polling K10 when no session reports them (ADR-028).
  if (probeLimits && limitsProbeMinutes > 0) {
    const probe = new LimitsProbe(limits, probeLimits, limitsProbeMinutes);
    const timer = setInterval(() => {
      const seen = [...devices.values()]
        .filter((d) => d.id !== 'unknown')
        .map((d) => Date.parse(d.lastSeen));
      void probe.tick(now(), seen.length ? Math.max(...seen) : null);
    }, 60_000);
    timer.unref();
    app.addHook('onClose', async () => clearInterval(timer));
  }
  return app;
}

/** Pending actions for the K10 (ADR-024): newest first, at most 3, one-line previews, seconds left. */
export function deviceActions(
  actions: PendingAction[],
  at: Date,
): Array<{ id: string; preview: string; exp: number }> {
  return actions.slice(0, 3).map((a) => ({
    id: a.id,
    preview: truncate(a.preview, 600),
    exp: Math.max(0, Math.round((Date.parse(a.expiresAt) - at.getTime()) / 1000)),
  }));
}
