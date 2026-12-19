import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import { ZodError, z } from 'zod';
import type { ConfirmationSurface } from '@vibeos/core';
import { APPROVAL_STATUSES, taskInputSchema } from '@vibeos/core';
import {
  McpAuthError,
  SlackFormatError,
  slackSearchInputSchema,
  slackThreadInputSchema,
  slackTriageInputSchema,
} from '@vibeos/slack';
import type { SpeechToText, TextToSpeech } from '@vibeos/voice';
import { COMMIT_PROMPT, isCommitCommand, parseWavHeader } from '@vibeos/voice';
import { isLocalRequest, requireLocal } from '../auth.ts';
import type { Orchestrator } from '../orchestrator.ts';
import { OrchestrationError } from '../orchestrator.ts';
import { BUSY, type VoiceGateway } from '../voice-gateway.ts';

type PreHandler = (req: FastifyRequest, reply: FastifyReply) => Promise<unknown>;

export interface OrchestrationRouteDeps {
  orch: Orchestrator;
  gateway: VoiceGateway;
  authed: PreHandler;
  stt?: SpeechToText | null;
  tts?: TextToSpeech | null;
  /** Public base URL for OAuth redirects, e.g. http://localhost:7420 */
  slackRedirectUri?: string;
}

const MAX_AUDIO_BYTES = 2 * 1024 * 1024;
const selectedSession = z.string().min(1).max(220).optional();
const LOOPBACK_ORIGIN = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/;

/**
 * Cross-site request guard for state-changing routes: a browser page on another origin can send
 * "simple" POSTs to localhost without CORS preflight. Reject any request whose Origin is not
 * loopback (the K10 sends no Origin). Combined with the Host check in auth.ts.
 */
export const sameOrigin: PreHandler = async (req, reply) => {
  const origin = req.headers.origin;
  if (origin && !LOOPBACK_ORIGIN.test(origin))
    return reply.code(403).send({ error: 'cross-origin request' });
};

/** Only these two surfaces can confirm; which one is derived from the connection, never the body. */
function surfaceOf(req: FastifyRequest): ConfirmationSurface {
  return isLocalRequest(req) ? 'dashboard' : 'device-button';
}

function fail(reply: FastifyReply, err: unknown) {
  if (err instanceof OrchestrationError) return reply.code(err.status).send({ error: err.message });
  if (err instanceof ZodError)
    return reply.code(400).send({ error: 'invalid input', issues: err.issues });
  if (err instanceof McpAuthError)
    return reply.code(401).send({ error: 'Slack not connected or token expired' });
  if (err instanceof SlackFormatError) return reply.code(502).send({ error: err.message });
  throw err;
}

const agentParam = z.object({ agent: z.enum(['claude-code', 'codex']) });
const sessionParams = agentParam.extend({ sessionId: z.string().min(1).max(200) });

export function registerOrchestrationRoutes(
  app: FastifyInstance,
  deps: OrchestrationRouteDeps,
): void {
  const { orch, gateway, authed } = deps;
  const write = { preHandler: [authed, sameOrigin] };

  // --- Registry & providers (read) ----------------------------------------------------------------

  app.get('/api/capabilities', { preHandler: authed }, async () => {
    const providers = await orch.providerCapabilities();
    return {
      capabilities: orch.registry.toJSON(),
      skills: Object.fromEntries(providers.map((p) => [p.agent, p.skills])),
      integrations: { slack: await orch.slackStatus() },
    };
  });
  app.get('/api/providers', { preHandler: authed }, async () => orch.providerCapabilities());
  app.get('/api/projects', { preHandler: authed }, async () => orch.projects());

  app.get<{ Params: { agent: string } }>(
    '/api/agents/:agent/sessions',
    { preHandler: authed },
    async (req, reply) => {
      const p = orch.provider(req.params.agent);
      if (!p) return reply.code(404).send({ error: 'unknown or disabled agent' });
      return p.listSessions();
    },
  );
  app.get<{ Params: { agent: string; sessionId: string } }>(
    '/api/agents/:agent/sessions/:sessionId',
    { preHandler: authed },
    async (req, reply) => {
      const p = orch.provider(req.params.agent);
      const session = p ? await p.getSession(req.params.sessionId) : null;
      if (!p || !session) return reply.code(404).send({ error: 'not found' });
      return { session, events: await p.getSessionEvents(req.params.sessionId, { limit: 200 }) };
    },
  );

  // --- Agent control: proposes pending actions (execute after confirmation) --------------------

  app.post<{ Params: { agent: string } }>(
    '/api/agents/:agent/sessions',
    write,
    async (req, reply) => {
      try {
        const { agent } = agentParam.parse(req.params);
        const body = (req.body ?? {}) as Record<string, unknown>;
        return reply
          .code(202)
          .send(orch.propose('agent.create_session', { ...body, agent }, requester(req)));
      } catch (err) {
        return fail(reply, err);
      }
    },
  );
  app.post<{ Params: { agent: string; sessionId: string } }>(
    '/api/agents/:agent/sessions/:sessionId/messages',
    write,
    async (req, reply) => {
      try {
        const params = sessionParams.parse(req.params);
        const body = (req.body ?? {}) as Record<string, unknown>;
        return reply
          .code(202)
          .send(orch.propose('agent.send_message', { ...body, ...params }, requester(req)));
      } catch (err) {
        return fail(reply, err);
      }
    },
  );
  app.post<{ Params: { agent: string; sessionId: string } }>(
    '/api/agents/:agent/sessions/:sessionId/interrupt',
    write,
    async (req, reply) => {
      try {
        return reply
          .code(202)
          .send(orch.propose('agent.interrupt', sessionParams.parse(req.params), requester(req)));
      } catch (err) {
        return fail(reply, err);
      }
    },
  );
  app.post<{ Params: { agent: string; sessionId: string } }>(
    '/api/agents/:agent/sessions/:sessionId/terminal',
    write,
    async (req, reply) => {
      try {
        return reply
          .code(202)
          .send(
            orch.propose('agent.open_terminal', sessionParams.parse(req.params), requester(req)),
          );
      } catch (err) {
        return fail(reply, err);
      }
    },
  );
  app.post('/api/handoffs', write, async (req, reply) => {
    try {
      return reply.code(202).send(orch.propose('agent.handoff', req.body, requester(req)));
    } catch (err) {
      return fail(reply, err);
    }
  });
  app.post('/api/approvals/resolve', write, async (req, reply) => {
    try {
      return reply.code(202).send(orch.propose('agent.resolve_approval', req.body, requester(req)));
    } catch (err) {
      return fail(reply, err);
    }
  });

  // --- Actions ----------------------------------------------------------------------------------

  app.get<{ Querystring: { status?: string } }>(
    '/api/actions',
    { preHandler: authed },
    async (req) => orch.actions.list(new Date(), { status: req.query.status as never }),
  );
  app.get<{ Params: { id: string } }>(
    '/api/actions/:id',
    { preHandler: authed },
    async (req, reply) => {
      const action = orch.actions.get(req.params.id, new Date());
      if (!action) return reply.code(404).send({ error: 'not found' });
      return { action, log: orch.actions.log(action.id) };
    },
  );
  app.post<{ Params: { id: string } }>('/api/actions/:id/confirm', write, async (req, reply) => {
    try {
      return await orch.confirm(req.params.id, surfaceOf(req));
    } catch (err) {
      return fail(reply, err);
    }
  });
  app.post<{ Params: { id: string } }>('/api/actions/:id/cancel', write, async (req, reply) => {
    try {
      return orch.cancel(req.params.id, surfaceOf(req));
    } catch (err) {
      return fail(reply, err);
    }
  });

  // --- Tasks (prepare) --------------------------------------------------------------------------

  app.get<{ Querystring: { approvalStatus?: string } }>(
    '/api/tasks',
    { preHandler: authed },
    async (req, reply) => {
      const status = req.query.approvalStatus;
      if (status && !(APPROVAL_STATUSES as readonly string[]).includes(status))
        return reply.code(400).send({ error: 'invalid approvalStatus' });
      return orch.tasks.list({ approvalStatus: status as never });
    },
  );
  app.post('/api/tasks', write, async (req, reply) => {
    try {
      const input = taskInputSchema.parse(req.body);
      const res = orch.createTask(input);
      return reply.code(res.duplicate ? 200 : 201).send(res);
    } catch (err) {
      return fail(reply, err);
    }
  });
  app.post<{ Params: { id: string } }>('/api/tasks/:id/review', write, async (req, reply) => {
    try {
      const { decision } = z.object({ decision: z.enum(['approved', 'rejected']) }).parse(req.body);
      return orch.reviewTask(req.params.id, decision);
    } catch (err) {
      return fail(reply, err);
    }
  });

  // --- Slack (read / prepare; connection management loopback-only) -----------------------------

  app.get('/api/integrations', { preHandler: authed }, async () => ({
    slack: await orch.slackStatus(),
  }));

  app.get(
    '/api/integrations/slack/connect',
    { preHandler: requireLocal() },
    async (_req, reply) => {
      if (!orch.slack?.oauth)
        return reply
          .code(409)
          .send({ error: 'Slack OAuth is not configured (SLACK_CLIENT_ID/SECRET)' });
      return reply.redirect(await orch.slack.oauth.begin());
    },
  );
  app.get<{ Querystring: { code?: string; state?: string; error?: string } }>(
    '/api/integrations/slack/callback',
    { preHandler: requireLocal() },
    async (req, reply) => {
      if (!orch.slack?.oauth)
        return reply.code(409).send({ error: 'Slack OAuth is not configured' });
      if (req.query.error || !req.query.code || !req.query.state)
        return reply
          .code(400)
          .send({ error: `Slack authorization failed: ${req.query.error ?? 'missing code'}` });
      try {
        await orch.slack.oauth.complete(req.query.code, req.query.state);
      } catch (err) {
        return reply.code(400).send({ error: (err as Error).message });
      }
      return reply.redirect('/?slack=connected');
    },
  );
  app.post(
    '/api/integrations/slack/disconnect',
    { preHandler: [requireLocal(), sameOrigin] },
    async (_req, reply) => {
      if (!orch.slack?.oauth)
        return reply.code(409).send({ error: 'Slack OAuth is not configured' });
      orch.slack.oauth.disconnect();
      return { connected: false };
    },
  );

  app.post('/api/integrations/slack/search', write, async (req, reply) => {
    if (!orch.slack) return reply.code(409).send({ error: 'Slack is not configured' });
    try {
      const q = slackSearchInputSchema.parse(req.body);
      return await orch.slack.reader.search({
        ...q,
        after: q.after ? new Date(q.after) : undefined,
        before: q.before ? new Date(q.before) : undefined,
      });
    } catch (err) {
      return fail(reply, err);
    }
  });
  app.post('/api/integrations/slack/thread', write, async (req, reply) => {
    if (!orch.slack) return reply.code(409).send({ error: 'Slack is not configured' });
    try {
      const q = slackThreadInputSchema.parse(req.body);
      return await orch.slack.reader.thread(q.channelId, q.ts);
    } catch (err) {
      return fail(reply, err);
    }
  });
  app.post('/api/integrations/slack/triage', write, async (req, reply) => {
    try {
      const q = slackTriageInputSchema.parse(req.body ?? {});
      const { result, proposed } = await orch.slackTriage({
        channels: q.channels,
        since: q.since ? new Date(q.since) : undefined,
      });
      return {
        proposed,
        duplicates: result.duplicates.map((d) => ({ title: d.candidate.input.title, of: d.of })),
        scannedMessages: result.scannedMessages,
        errors: result.errors,
      };
    } catch (err) {
      return fail(reply, err);
    }
  });

  // --- Voice gateway ----------------------------------------------------------------------------

  const deviceId = (req: FastifyRequest) =>
    String(req.headers['x-device-id'] ?? (isLocalRequest(req) ? 'dashboard' : 'unknown')).slice(
      0,
      64,
    );

  app.post('/api/voice/converse', write, async (req, reply) => {
    try {
      const body = z
        .object({
          text: z.string().max(500).optional(),
          sessionKey: selectedSession,
          intent: z.unknown().optional(),
          interrupt: z.boolean().optional(),
        })
        .parse(req.body ?? {});
      return await gateway.converse(deviceId(req), body);
    } catch (err) {
      return fail(reply, err);
    }
  });

  app.post('/api/voice/tts', write, async (req, reply) => {
    if (!deps.tts) return reply.code(503).send({ error: 'text-to-speech is not configured' });
    const { text } = z.object({ text: z.string().min(1).max(500) }).parse(req.body);
    const wav = await deps.tts.synthesize(text);
    return reply.type('audio/wav').send(Buffer.from(wav));
  });

  // Raw WAV upload → STT → gateway. Size-capped, header-checked, never persisted.
  app.addContentTypeParser(
    'audio/wav',
    { parseAs: 'buffer', bodyLimit: MAX_AUDIO_BYTES },
    (_req, body, done) => done(null, body),
  );
  app.post('/api/voice/audio', write, async (req, reply) => {
    if (!deps.stt)
      return reply
        .code(503)
        .send({ error: 'speech-to-text is not configured (VIBEOS_STT_COMMAND)' });
    const body = req.body;
    if (!Buffer.isBuffer(body)) return reply.code(415).send({ error: 'send audio/wav' });
    const info = parseWavHeader(body);
    if (!info) return reply.code(415).send({ error: 'not a PCM WAV file' });
    if (info.durationMs > 30_000) return reply.code(413).send({ error: 'audio longer than 30s' });
    const selection = z.object({ sessionKey: selectedSession }).safeParse(req.query);
    if (!selection.success) return fail(reply, selection.error);
    const text = await deps.stt.transcribe(body);
    const res = await gateway.converse(deviceId(req), {
      text,
      sessionKey: selection.data.sessionKey,
    });
    return { transcript: text, ...res };
  });

  // ADR-026/039: keep dictation verbatim except for the exact "yes commit" shortcut.
  app.post<{ Params: { key: string } }>('/api/voice/prompt/:key', write, async (req, reply) => {
    if (!deps.stt)
      return reply
        .code(503)
        .send({ error: 'speech-to-text is not configured (VIBEOS_STT_COMMAND)' });
    const session = orch.reader.getSession(req.params.key);
    if (!session) return reply.code(404).send({ error: 'unknown session' });
    if (BUSY.has(session.status))
      return reply.code(409).send({ error: `${session.project} is busy. Try when it is done.` });
    const body = req.body;
    if (!Buffer.isBuffer(body)) return reply.code(415).send({ error: 'send audio/wav' });
    const info = parseWavHeader(body);
    if (!info) return reply.code(415).send({ error: 'not a PCM WAV file' });
    if (info.durationMs > 30_000) return reply.code(413).send({ error: 'audio longer than 30s' });
    const text = (await deps.stt.transcribe(body)).trim();
    if (!text) return reply.code(422).send({ error: 'No speech heard.' });
    try {
      const action = orch.propose(
        'agent.send_message',
        {
          agent: session.agent,
          sessionId: session.sessionId,
          prompt: isCommitCommand(text) ? COMMIT_PROMPT : text,
        },
        requester(req),
      );
      return {
        transcript: text,
        speech: `${action.preview}. Hold B to send.`,
        deviceAction: { type: 'confirm_action', actionId: action.id, preview: action.preview },
      };
    } catch (err) {
      return fail(reply, err);
    }
  });

  // ADR-036: propose the session's suggested next prompt. The text comes from the server's own
  // session state, never the request, and is sent only after the confirm hold, like a dictation.
  app.post<{ Params: { key: string } }>('/api/next-prompt/:key', write, async (req, reply) => {
    const session = orch.reader.getSession(req.params.key);
    if (!session) return reply.code(404).send({ error: 'unknown session' });
    if (BUSY.has(session.status))
      return reply.code(409).send({ error: `${session.project} is busy. Try when it is done.` });
    if (!session.suggestion)
      return reply.code(409).send({ error: 'No suggested prompt any more.' });
    try {
      const action = orch.propose(
        'agent.send_message',
        { agent: session.agent, sessionId: session.sessionId, prompt: session.suggestion },
        requester(req),
      );
      return {
        speech: `${action.preview}. Hold B to send.`,
        deviceAction: { type: 'confirm_action', actionId: action.id, preview: action.preview },
      };
    } catch (err) {
      return fail(reply, err);
    }
  });
}

function requester(req: FastifyRequest): string {
  return isLocalRequest(req)
    ? 'dashboard'
    : `device:${String(req.headers['x-device-id'] ?? 'unknown').slice(0, 40)}`;
}
