/**
 * Minimal MCP client for the Streamable HTTP transport (JSON-RPC 2.0 over POST; the server may
 * answer with `application/json` or a `text/event-stream`). Only what VibeOS needs: initialize,
 * tools/list, tools/call. Verified against mcp.slack.com only up to the 401 + `resource_metadata`
 * challenge (no authenticated call yet).
 */
export const MCP_PROTOCOL_VERSION = '2025-06-18';

export type FetchLike = (url: string, init: RequestInit) => Promise<Response>;

export interface ToolResult {
  content: { type: string; text?: string }[];
  structuredContent?: unknown;
  isError?: boolean;
}

/** The access token is missing, expired or revoked: the user must (re)connect. */
export class McpAuthError extends Error {
  readonly resourceMetadata?: string;
  constructor(message: string, resourceMetadata?: string) {
    super(message);
    this.resourceMetadata = resourceMetadata;
  }
}

export class McpError extends Error {}

export interface McpToolCaller {
  callTool(name: string, args: Record<string, unknown>): Promise<ToolResult>;
}

export class McpHttpClient implements McpToolCaller {
  readonly #url: string;
  readonly #token: () => Promise<string | null>;
  readonly #fetch: FetchLike;
  readonly #timeoutMs: number;
  #sessionId: string | null = null;
  #initialized: Promise<void> | null = null;
  #nextId = 1;

  constructor(opts: {
    url: string;
    getToken: () => Promise<string | null>;
    fetch?: FetchLike;
    timeoutMs?: number;
  }) {
    this.#url = opts.url;
    this.#token = opts.getToken;
    this.#fetch = opts.fetch ?? ((u, i) => fetch(u, i));
    this.#timeoutMs = opts.timeoutMs ?? 20_000;
  }

  /** Forget the MCP session (e.g. after reconnecting with a new token). */
  reset(): void {
    this.#sessionId = null;
    this.#initialized = null;
  }

  async #post(body: Record<string, unknown>): Promise<unknown> {
    const token = await this.#token();
    if (!token) throw new McpAuthError('not connected');
    const headers: Record<string, string> = {
      'content-type': 'application/json',
      accept: 'application/json, text/event-stream',
      authorization: `Bearer ${token}`,
      'mcp-protocol-version': MCP_PROTOCOL_VERSION,
    };
    if (this.#sessionId) headers['mcp-session-id'] = this.#sessionId;
    const res = await this.#fetch(this.#url, {
      method: 'POST',
      headers,
      body: JSON.stringify({ jsonrpc: '2.0', ...body }),
      signal: AbortSignal.timeout(this.#timeoutMs),
    });
    if (res.status === 401 || res.status === 403) {
      const challenge = res.headers.get('www-authenticate') ?? '';
      const meta = /resource_metadata="([^"]+)"/.exec(challenge)?.[1];
      this.reset();
      throw new McpAuthError(`unauthorized (${res.status})`, meta);
    }
    if (res.status === 404 && this.#sessionId) {
      // Session expired on the server: start over once.
      this.reset();
      throw new McpError('mcp session expired');
    }
    const sid = res.headers.get('mcp-session-id');
    if (sid) this.#sessionId = sid;
    if (res.status === 202 || body.id === undefined) return undefined;
    if (!res.ok) throw new McpError(`mcp http ${res.status}`);
    const type = res.headers.get('content-type') ?? '';
    const text = await res.text();
    const msg = type.includes('text/event-stream')
      ? pickSseMessage(text, body.id)
      : JSON.parse(text);
    const rpc = msg as { result?: unknown; error?: { message?: string } } | undefined;
    if (!rpc) throw new McpError('no response message');
    if (rpc.error) throw new McpError(rpc.error.message ?? 'mcp error');
    return rpc.result;
  }

  #init(): Promise<void> {
    this.#initialized ??= (async () => {
      await this.#post({
        id: this.#nextId++,
        method: 'initialize',
        params: {
          protocolVersion: MCP_PROTOCOL_VERSION,
          capabilities: {},
          clientInfo: { name: 'vibeos', version: '0.1.0' },
        },
      });
      await this.#post({ method: 'notifications/initialized' });
    })().catch((err: unknown) => {
      this.#initialized = null;
      throw err;
    });
    return this.#initialized;
  }

  async listTools(): Promise<{ name: string; description?: string }[]> {
    await this.#init();
    const res = (await this.#post({ id: this.#nextId++, method: 'tools/list', params: {} })) as {
      tools?: { name: string; description?: string }[];
    };
    return res?.tools ?? [];
  }

  async callTool(name: string, args: Record<string, unknown>): Promise<ToolResult> {
    for (let attempt = 0; ; attempt += 1) {
      try {
        await this.#init();
        const res = (await this.#post({
          id: this.#nextId++,
          method: 'tools/call',
          params: { name, arguments: args },
        })) as ToolResult;
        return {
          content: res?.content ?? [],
          structuredContent: res?.structuredContent,
          isError: res?.isError,
        };
      } catch (err) {
        if (attempt === 0 && err instanceof McpError && err.message === 'mcp session expired')
          continue;
        throw err;
      }
    }
  }
}

/** Find the JSON-RPC response with `id` among SSE `data:` events. */
export function pickSseMessage(stream: string, id: unknown): unknown {
  for (const event of stream.split(/\r?\n\r?\n/)) {
    const data = event
      .split(/\r?\n/)
      .filter((l) => l.startsWith('data:'))
      .map((l) => l.slice(5).trimStart())
      .join('\n');
    if (!data) continue;
    try {
      const msg = JSON.parse(data) as { id?: unknown };
      if (msg.id === id) return msg;
    } catch {
      // ignore non-JSON events
    }
  }
  return undefined;
}
