import { createHash } from 'node:crypto';
import { mkdtempSync, statSync } from 'node:fs';
import type { IncomingMessage, Server, ServerResponse } from 'node:http';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import type { Task } from '@vibeos/core';
import type { SlackMessage } from './index.ts';
import {
  McpAuthError,
  McpHttpClient,
  SlackFormatError,
  SlackOAuth,
  SlackReader,
  TokenFile,
  buildPermalink,
  extractTasks,
  parseMessages,
  pickSseMessage,
  plainText,
  redactSlackText,
  runSlackTriage,
  searchFilters,
} from './index.ts';

/**
 * Mock of the Slack MCP server + its OAuth endpoints on a local port. Metadata mirrors the real
 * documents published by mcp.slack.com (fetched 2026-12-18); tool *results* are an assumed JSON
 * shape — the real format is not verified yet (VOS-048).
 */
const VALID_TOKEN = 'xoxe-test-access';
let server: Server;
let origin = '';
const calls: { name: string; args: Record<string, unknown> }[] = [];
let challenge = '';
let useSse = false;

const MESSAGES: Record<string, unknown[]> = {
  C0ENG001: [
    {
      channel_id: 'C0ENG001',
      channel_name: 'eng',
      ts: '1797600000.000100',
      user: 'U0AAA111',
      user_name: 'dana',
      text: 'Hey <@U0ME0000> can you fix the login redirect on Safari? It fails since yesterday, urgent',
      reply_count: 2,
    },
    { channel_id: 'C0ENG001', ts: '1797600100.000200', user: 'U0BBB222', text: 'thanks!' },
    {
      channel_id: 'C0ENG001',
      ts: '1797600200.000300',
      bot_id: 'B1',
      text: 'Deploy failed: please check the build',
    },
    {
      channel_id: 'C0ENG001',
      ts: '1797600300.000400',
      user: 'U0CCC333',
      text: 'We need to update the billing docs for the new plans, no rush',
    },
  ],
};

function body(req: IncomingMessage): Promise<string> {
  return new Promise((resolve) => {
    let b = '';
    req.on('data', (c) => (b += c));
    req.on('end', () => resolve(b));
  });
}

function json(
  res: ServerResponse,
  status: number,
  value: unknown,
  headers: Record<string, string> = {},
) {
  res.writeHead(status, { 'content-type': 'application/json', ...headers });
  res.end(JSON.stringify(value));
}

async function handle(req: IncomingMessage, res: ServerResponse) {
  const url = new URL(req.url ?? '/', origin);
  if (url.pathname === '/.well-known/oauth-protected-resource')
    return json(res, 200, { resource: origin, authorization_servers: [origin] });
  if (url.pathname === '/.well-known/oauth-authorization-server')
    return json(res, 200, {
      issuer: origin,
      authorization_endpoint: `${origin}/oauth/v2_user/authorize`,
      token_endpoint: `${origin}/api/oauth.v2.user.access`,
      code_challenge_methods_supported: ['S256'],
      token_endpoint_auth_methods_supported: ['client_secret_post'],
    });
  if (url.pathname === '/api/oauth.v2.user.access') {
    const form = new URLSearchParams(await body(req));
    if (form.get('client_secret') !== 'shh')
      return json(res, 200, { ok: false, error: 'invalid_client' });
    if (form.get('grant_type') === 'refresh_token')
      return json(res, 200, { ok: true, access_token: VALID_TOKEN, expires_in: 3600 });
    const verifier = form.get('code_verifier') ?? '';
    if (
      createHash('sha256').update(verifier).digest('base64url') !== challenge ||
      form.get('code') !== 'c0de'
    )
      return json(res, 200, { ok: false, error: 'invalid_grant' });
    return json(res, 200, {
      ok: true,
      access_token: VALID_TOKEN,
      refresh_token: 'xoxe-1-refresh',
      expires_in: 43200,
      scope: 'search:read.public,channels:history',
      team: { id: 'T1', name: 'Acme' },
      user_id: 'U0ME0000',
    });
  }
  if (url.pathname === '/mcp') {
    if (req.headers.authorization !== `Bearer ${VALID_TOKEN}`) {
      res.writeHead(401, {
        'www-authenticate': `Bearer resource_metadata="${origin}/.well-known/oauth-protected-resource"`,
      });
      return res.end('{}');
    }
    const msg = JSON.parse(await body(req)) as {
      id?: number;
      method: string;
      params?: { name: string; arguments: Record<string, unknown> };
    };
    if (msg.method === 'initialize')
      return json(
        res,
        200,
        { jsonrpc: '2.0', id: msg.id, result: { protocolVersion: '2025-06-18' } },
        { 'mcp-session-id': 'sess-1' },
      );
    if (req.headers['mcp-session-id'] !== 'sess-1') return json(res, 400, { error: 'no session' });
    if (msg.method === 'notifications/initialized') {
      res.writeHead(202);
      return res.end();
    }
    if (msg.method === 'tools/call') {
      const { name, arguments: args } = msg.params!;
      calls.push({ name, args });
      let payload: unknown = { messages: [] };
      if (name === 'slack_read_channel')
        payload = { messages: MESSAGES[String(args.channel_id)] ?? [] };
      if (name === 'slack_read_thread')
        payload = {
          messages: [
            { ts: args.message_ts, user: 'U0AAA111', text: 'parent' },
            {
              ts: '1797600050.000150',
              thread_ts: args.message_ts,
              user: 'U0DDD444',
              text: 'Could someone also add a regression test for the redirect?',
            },
          ],
        };
      if (name === 'slack_search_public_and_private')
        payload = {
          results: {
            messages: [
              {
                channel: { id: 'C0ENG001', name: 'eng' },
                ts: '1797600000.000100',
                text: 'found',
                permalink: 'https://acme.slack.com/archives/C0ENG001/p1797600000000100',
              },
            ],
          },
        };
      const rpc = {
        jsonrpc: '2.0',
        id: msg.id,
        result: { content: [{ type: 'text', text: JSON.stringify(payload) }] },
      };
      if (useSse) {
        res.writeHead(200, { 'content-type': 'text/event-stream' });
        return res.end(
          `event: message\ndata: {"jsonrpc":"2.0","method":"notifications/progress"}\n\ndata: ${JSON.stringify(rpc)}\n\n`,
        );
      }
      return json(res, 200, rpc);
    }
  }
  json(res, 404, {});
}

beforeAll(async () => {
  server = createServer((req, res) => void handle(req, res));
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  origin = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
});
afterAll(() => new Promise<void>((r) => server.close(() => r())));

function oauth(now = () => new Date('2026-12-18T12:00:00.000Z')) {
  const file = new TokenFile(
    join(mkdtempSync(join(tmpdir(), 'vibeos-slack-')), 'secrets', 'slack.json'),
  );
  const auth = new SlackOAuth(
    {
      mcpUrl: `${origin}/mcp`,
      clientId: 'cid',
      clientSecret: 'shh',
      redirectUri: 'http://localhost:7420/cb',
    },
    file,
    undefined,
    now,
  );
  return { file, auth };
}

async function connect(auth: SlackOAuth) {
  const url = new URL(await auth.begin());
  challenge = url.searchParams.get('code_challenge')!;
  await auth.complete('c0de', url.searchParams.get('state')!);
}

describe('Slack OAuth (MCP discovery + PKCE, mocked server)', () => {
  it('discovers endpoints, builds a PKCE authorize URL and stores tokens privately', async () => {
    const { file, auth } = oauth();
    const url = new URL(await auth.begin());
    expect(url.pathname).toBe('/oauth/v2_user/authorize');
    expect(url.searchParams.get('client_id')).toBe('cid');
    expect(url.searchParams.get('code_challenge_method')).toBe('S256');
    expect(url.searchParams.get('scope')).toContain('search:read.public');
    expect(url.searchParams.get('scope')).not.toContain('chat:write');
    challenge = url.searchParams.get('code_challenge')!;
    await expect(auth.complete('c0de', 'forged-state')).rejects.toThrow(/invalid or expired state/);
    await auth.complete('c0de', url.searchParams.get('state')!);
    expect(statSync(file.path).mode & 0o777).toBe(0o600);
    expect(auth.status()).toEqual({
      connected: true,
      teamName: 'Acme',
      scope: 'search:read.public,channels:history',
      expiresAt: '2026-12-19T00:00:00.000Z',
    });
    expect(JSON.stringify(auth.status())).not.toContain('xoxe');
    expect(await auth.accessToken()).toBe(VALID_TOKEN);
    // A state is single-use.
    await expect(auth.complete('c0de', url.searchParams.get('state')!)).rejects.toThrow();
    auth.disconnect();
    expect(auth.status()).toEqual({ connected: false });
  });

  it('refreshes an expiring token', async () => {
    let now = new Date('2026-12-18T12:00:00.000Z');
    const { file, auth } = oauth(() => now);
    await connect(auth);
    file.save({ ...file.load()!, accessToken: 'old', expiresAt: '2026-12-18T12:00:30.000Z' });
    expect(await auth.accessToken()).toBe(VALID_TOKEN);
    expect(file.load()?.refreshToken).toBe('xoxe-1-refresh');
    now = new Date('2026-12-20T00:00:00.000Z');
    file.save({ accessToken: 'old', expiresAt: '2026-12-19T00:00:00.000Z' });
    expect(await auth.accessToken()).toBeNull();
  });
});

describe('MCP client + Slack reader (mocked server)', () => {
  it('rejects bad tokens with the resource-metadata challenge', async () => {
    const mcp = new McpHttpClient({ url: `${origin}/mcp`, getToken: async () => 'wrong' });
    const err = await mcp
      .callTool('slack_read_channel', { channel_id: 'C0ENG001' })
      .catch((e: unknown) => e);
    expect(err).toBeInstanceOf(McpAuthError);
    expect((err as McpAuthError).resourceMetadata).toBe(
      `${origin}/.well-known/oauth-protected-resource`,
    );
    const none = new McpHttpClient({ url: `${origin}/mcp`, getToken: async () => null });
    await expect(none.callTool('x', {})).rejects.toThrow(/not connected/);
  });

  it('reads channels, threads and searches with date/channel/user filters (JSON and SSE)', async () => {
    const mcp = new McpHttpClient({ url: `${origin}/mcp`, getToken: async () => VALID_TOKEN });
    const reader = new SlackReader(mcp, { workspaceUrl: 'https://acme.slack.com/' });
    const history = await reader.channelHistory('C0ENG001', {
      oldest: new Date('2026-12-17T00:00:00Z'),
    });
    expect(history).toHaveLength(4);
    expect(history[0]).toMatchObject({
      channelId: 'C0ENG001',
      channelName: 'eng',
      userId: 'U0AAA111',
      userName: 'dana',
      replyCount: 2,
      permalink: 'https://acme.slack.com/archives/C0ENG001/p1797600000000100',
    });
    expect(history[2]!.isBot).toBe(true);
    expect(calls.at(-1)).toEqual({
      name: 'slack_read_channel',
      args: { channel_id: 'C0ENG001', limit: 50, oldest: '1797465600.000000' },
    });

    useSse = true;
    const thread = await reader.thread('C0ENG001', '1797600000.000100');
    useSse = false;
    expect(thread[1]).toMatchObject({
      threadTs: '1797600000.000100',
      permalink: expect.stringContaining('?thread_ts=1797600000.000100'),
    });

    const found = await reader.search({
      keywords: ['login'],
      channelId: 'C0ENG001',
      userId: 'U0AAA111',
      after: new Date('2026-12-01T00:00:00Z'),
      before: new Date('2026-12-18T00:00:00Z'),
    });
    expect(found[0]).toMatchObject({
      channelName: 'eng',
      permalink: expect.stringContaining('p1797600000000100'),
    });
    expect(calls.at(-1)?.args).toMatchObject({
      keywords: ['login'],
      filters: 'in:<#C0ENG001> from:<@U0AAA111> after:2026-12-01 before:2026-12-18',
      after: '1796083200',
      limit: 20,
    });
    await expect(reader.channelHistory('general; drop')).rejects.toThrow(/invalid channel/);
    await expect(reader.search({})).rejects.toThrow(/keywords or filters/);
  });

  it('fails loudly on an unrecognized result format', () => {
    expect(() =>
      parseMessages({ content: [{ type: 'text', text: '# Results\n- hello' }] }),
    ).toThrow(SlackFormatError);
    expect(parseMessages({ content: [] })).toEqual([]);
    expect(() =>
      parseMessages({ content: [{ type: 'text', text: 'boom' }], isError: true }),
    ).toThrow(/slack tool error: boom/);
  });

  it('helpers', () => {
    expect(() => searchFilters({ userId: 'x> in:<#C1' })).toThrow(/invalid user id/);
    expect(buildPermalink('https://a.slack.com', { channelId: 'C1', ts: '1.000200' })).toBe(
      'https://a.slack.com/archives/C1/p1000200',
    );
    expect(pickSseMessage('data: {"id":2}\n\ndata: {"id":3,"result":1}\n\n', 3)).toEqual({
      id: 3,
      result: 1,
    });
    expect(plainText('<@U1|dana> see <https://x.io|the doc> in <#C1|eng> &amp; more')).toBe(
      '@dana see the doc in #eng & more',
    );
    expect(redactSlackText('token=abc123 and xoxb-1234567890-abcdef')).toBe('token=*** and ***');
    expect(redactSlackText('api_key: sk-live-0123456789abcdefghij')).toBe('api_key: ***');
  });
});

describe('task extraction and triage', () => {
  const msg = (over: Partial<SlackMessage>): SlackMessage => ({
    channelId: 'C0ENG001',
    ts: '1797600000.000100',
    text: '',
    ...over,
  });

  it('extracts requests and problems with priority, project and source refs; skips noise', () => {
    const { candidates } = extractTasks(
      [
        msg({
          text: 'Hey <@U0ME0000> can you fix the login redirect in vibeos? It fails, urgent',
          userName: 'dana',
          permalink: 'https://acme.slack.com/archives/C0ENG001/p1797600000000100',
        }),
        msg({ ts: '2.0', text: 'lgtm' }),
        msg({ ts: '3.0', text: 'Lunch at noon today everyone, see you there' }),
        msg({ ts: '4.0', text: 'Please review the billing PR when you have time', isBot: true }),
        msg({ ts: '5.0', text: 'Please review the billing PR when you have time' }),
      ],
      [],
      { selfUserId: 'U0ME0000', projects: ['vibeos', 'billing'] },
    );
    expect(candidates).toHaveLength(2);
    expect(candidates[0]!.input).toMatchObject({
      title: 'Can you fix the login redirect in vibeos?',
      priority: 'high',
      project: 'vibeos',
      suggestedAgent: 'claude-code',
      suggestedAction: 'Investigate and fix',
      source: {
        integration: 'slack',
        ref: 'C0ENG001:1797600000.000100',
        url: 'https://acme.slack.com/archives/C0ENG001/p1797600000000100',
        author: 'dana',
        at: '2026-12-18T13:20:00.000Z',
      },
    });
    expect(candidates[0]!.signals).toContain('mentions-me');
    expect(candidates[1]!.input).toMatchObject({ priority: 'low', project: 'billing' });
  });

  it('skips duplicates of existing tasks and within a thread', () => {
    const existing = [
      {
        id: 't9',
        title: 'Fix login redirect in vibeos',
        source: { integration: 'voice' },
        dedupKey: 'title:fix login redirect vibeos',
        approvalStatus: 'approved',
        executionStatus: 'not_started',
      } as Task,
    ];
    const { candidates, duplicates } = extractTasks(
      [
        msg({ text: 'Can you fix the login redirect in vibeos?' }),
        msg({
          ts: '9.0',
          threadTs: '1797600000.000100',
          text: 'Please also fix the login redirect in vibeos asap!',
        }),
      ],
      existing,
    );
    expect(candidates).toEqual([]);
    expect(duplicates).toEqual([{ candidate: expect.anything(), of: 't9' }]);
  });

  it('runs the triage workflow end to end against the mocked MCP server', async () => {
    const mcp = new McpHttpClient({ url: `${origin}/mcp`, getToken: async () => VALID_TOKEN });
    const reader = new SlackReader(mcp, { workspaceUrl: 'https://acme.slack.com' });
    const result = await runSlackTriage(reader, [], {
      channels: ['C0ENG001', 'C0MISSING'],
      since: new Date('2026-12-17T00:00:00Z'),
      selfUserId: 'U0ME0000',
    });
    expect(result.scannedMessages).toBe(5);
    expect(result.errors).toEqual([]);
    expect(result.candidates.map((c) => c.input.title)).toEqual([
      'Can you fix the login redirect on Safari?',
      'We need to update the billing docs for the new plans, no rush',
    ]);
    // The thread reply about a regression test merges into the thread's task (same source ref).
    expect(result.candidates[0]!.input.source.ref).toBe('C0ENG001:1797600000.000100');
  });
});
