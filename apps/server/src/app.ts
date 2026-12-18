import { appendFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import Fastify, { LogController } from 'fastify';
import websocket from '@fastify/websocket';
import type { WebSocket } from 'ws';
import type { AgentEvent, PendingAction, Session, StoredEvent, Task } from '@vibeos/core';
import { agentEventSchema, attentionQueue, deviceSummary, overview } from '@vibeos/core';
import { normalizeHook } from '@vibeos/claude-code';
import { normalizeCodexHook } from '@vibeos/codex';
import { parseIntent, respond, voiceIntentSchema } from '@vibeos/voice';
import type { Config } from './config.ts';
import { VERSION } from './config.ts';
import type { IngestResult, Store } from './db/store.ts';
import { requireLocal, requireLocalOrToken } from './auth.ts';
import { registerDashboard } from './dashboard.ts';
import { Orchestrator } from './orchestrator.ts';
import { registerOrchestrationRoutes } from './routes/orchestration.ts';
import type { SpeechToText, TextToSpeech } from '@vibeos/voice';
import { VoiceGateway } from './voice-gateway.ts';

export interface AppDeps {
  store: Store;
  config: Pick<Config, 'deviceToken'> & Partial<Pick<Config, 'captureDir'>>;
  logger?: boolean;
  now?: () => Date;
  /** Orchestration layer (providers, actions, tasks, Slack). Defaults to one with no drivers. */
  orchestrator?: Orchestrator;
  stt?: SpeechToText | null;
  tts?: TextToSpeech | null;
  /** Receives the app's ingest function (for events produced outside HTTP, e.g. agent drivers). */
  bindIngest?: (ingest: (event: AgentEvent) => void) => void;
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
  | { type: 'task'; task: Task };

export async function buildApp({
  store,
  config,
  logger = false,
  now = () => new Date(),
  orchestrator,
  stt = null,
  tts = null,
  bindIngest,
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

  /**
   * Agent hook targets (loopback only). Always answer 204 with an empty body so a hook can never
   * block or alter the agent (Claude reads a JSON body as a hook decision; Codex's curl forwarder
   * discards output anyway).
   */
  const hookRoute = (
    agent: string,
    normalize: (raw: unknown, receivedAt: Date) => AgentEvent | null,
  ) =>
    app.post(`/hooks/${agent}`, { preHandler: requireLocal() }, async (req, reply) => {
      try {
        if (config.captureDir) {
          // Debug aid for mapping work. Raw payloads are unredacted: keep local.
          mkdirSync(config.captureDir, { recursive: true });
          appendFileSync(
            join(config.captureDir, `${agent}.jsonl`),
            `${JSON.stringify(req.body)}\n`,
          );
        }
        const event = normalize(req.body, now());
        if (event) ingest(event);
        else req.log.warn(`ignored ${agent} hook payload`);
      } catch (err) {
        req.log.error(err, `failed to ingest ${agent} hook`);
      }
      return reply.code(204).send();
    });
  hookRoute('claude-code', normalizeHook);
  hookRoute('codex', normalizeCodexHook);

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
    return deviceSummary(store.listSessions(), now());
  });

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

  const orch = orchestrator ?? new Orchestrator({ store, drivers: [], projectRoots: [], now });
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
  return app;
}
