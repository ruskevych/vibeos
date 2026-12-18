import { timingSafeEqual } from 'node:crypto';
import type { FastifyReply, FastifyRequest } from 'fastify';

const LOOPBACK_IPS = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1']);
const LOOPBACK_HOSTNAMES = new Set(['localhost', '127.0.0.1', '[::1]']);

/**
 * A request is "local" when it comes from loopback AND its Host header names loopback.
 * The Host check blocks DNS-rebinding attacks from web pages open in a local browser.
 */
export function isLocalRequest(req: FastifyRequest): boolean {
  if (!LOOPBACK_IPS.has(req.socket.remoteAddress ?? '')) return false;
  const host = (req.headers.host ?? '').replace(/:\d+$/, '').toLowerCase();
  return LOOPBACK_HOSTNAMES.has(host);
}

function tokenMatches(given: string | undefined, expected: string | null): boolean {
  if (!given || !expected) return false;
  const a = Buffer.from(given);
  const b = Buffer.from(expected);
  return a.length === b.length && timingSafeEqual(a, b);
}

export function bearerToken(req: FastifyRequest): string | undefined {
  const h = req.headers.authorization;
  return h?.startsWith('Bearer ') ? h.slice(7).trim() : undefined;
}

/** Local requests pass; remote requests (e.g. the K10) need `Authorization: Bearer <token>`. */
export function requireLocalOrToken(deviceToken: string | null, allowQueryToken = false) {
  return async (req: FastifyRequest, reply: FastifyReply) => {
    if (isLocalRequest(req)) return;
    const queryToken = allowQueryToken ? (req.query as { token?: string }).token : undefined;
    if (tokenMatches(bearerToken(req) ?? queryToken, deviceToken)) return;
    return reply.code(401).send({ error: 'unauthorized' });
  };
}

export function requireLocal() {
  return async (req: FastifyRequest, reply: FastifyReply) => {
    if (!isLocalRequest(req)) return reply.code(403).send({ error: 'loopback only' });
  };
}
