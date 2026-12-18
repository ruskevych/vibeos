/**
 * Read-only Slack access through the Slack MCP server's tools. Tool names and parameters match
 * the Slack MCP tool schemas as exposed to Claude (checked 2026-12-18):
 * `slack_search_public_and_private` {keywords[], filters, natural_language_query, after, before,
 * limit≤20, sort}, `slack_read_channel` {channel_id, oldest, latest, limit≤100},
 * `slack_read_thread` {channel_id, message_ts}, `slack_search_channels` {keywords,
 * natural_language_query}.
 *
 * NOT verified: the shape of tool results. The parser accepts structured content or JSON text
 * with common Slack field names and throws SlackFormatError otherwise, so an unexpected format
 * fails loudly instead of producing junk tasks. Capture a sanitized real result (VOS-048).
 */
import type { McpToolCaller, ToolResult } from './mcp-client.ts';

export interface SlackMessage {
  channelId: string;
  channelName?: string;
  ts: string;
  threadTs?: string;
  userId?: string;
  userName?: string;
  text: string;
  permalink?: string;
  replyCount?: number;
  isBot?: boolean;
}

export interface SlackChannel {
  id: string;
  name: string;
  topic?: string;
}

export class SlackFormatError extends Error {}

export interface SearchOptions {
  keywords?: string[];
  /** Natural-language question for Slack's semantic re-ranking. */
  question?: string;
  channelId?: string;
  userId?: string;
  after?: Date;
  before?: Date;
  limit?: number;
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj =>
  v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : {};
const s = (v: unknown): string | undefined =>
  typeof v === 'string' && v ? v : typeof v === 'number' ? String(v) : undefined;

const ymd = (d: Date) => d.toISOString().slice(0, 10);
const SLACK_ID = /^[A-Z0-9]{6,20}$/;

/** Slack modifiers for date/channel/user search; ids are validated so input can't inject syntax. */
export function searchFilters(o: SearchOptions): string {
  const parts: string[] = [];
  if (o.channelId) {
    if (!SLACK_ID.test(o.channelId)) throw new Error('invalid channel id');
    parts.push(`in:<#${o.channelId}>`);
  }
  if (o.userId) {
    if (!SLACK_ID.test(o.userId)) throw new Error('invalid user id');
    parts.push(`from:<@${o.userId}>`);
  }
  if (o.after) parts.push(`after:${ymd(o.after)}`);
  if (o.before) parts.push(`before:${ymd(o.before)}`);
  return parts.join(' ');
}

/** `https://<workspace>.slack.com/archives/<channel>/p<ts without dot>[?thread_ts=…]`. */
export function buildPermalink(
  workspaceUrl: string,
  m: Pick<SlackMessage, 'channelId' | 'ts' | 'threadTs'>,
): string {
  const base = workspaceUrl.replace(/\/+$/, '');
  const url = `${base}/archives/${m.channelId}/p${m.ts.replace('.', '')}`;
  return m.threadTs && m.threadTs !== m.ts
    ? `${url}?thread_ts=${m.threadTs}&cid=${m.channelId}`
    : url;
}

function toMessage(raw: Obj, fallbackChannel?: string): SlackMessage | null {
  const channel = obj(raw.channel);
  const channelId = s(raw.channel_id) ?? s(channel.id) ?? s(raw.channel) ?? fallbackChannel;
  const ts = s(raw.ts) ?? s(raw.message_ts);
  const text = s(raw.text) ?? s(raw.message);
  if (!channelId || !ts || text === undefined) return null;
  const user = obj(raw.user_profile ?? raw.user);
  return {
    channelId,
    channelName: s(raw.channel_name) ?? s(channel.name),
    ts,
    threadTs: s(raw.thread_ts),
    userId: s(raw.user_id) ?? (typeof raw.user === 'string' ? raw.user : s(user.id)),
    userName: s(raw.user_name) ?? s(raw.username) ?? s(user.name) ?? s(user.real_name),
    text,
    permalink: s(raw.permalink),
    replyCount: typeof raw.reply_count === 'number' ? raw.reply_count : undefined,
    isBot: Boolean(raw.bot_id) || raw.subtype === 'bot_message',
  };
}

function candidates(value: unknown): Obj[] {
  if (Array.isArray(value)) return value.map(obj);
  const o = obj(value);
  for (const key of ['messages', 'results', 'matches', 'items']) {
    const inner = o[key];
    if (Array.isArray(inner)) return inner.map(obj);
    if (inner && typeof inner === 'object') {
      const nested = candidates(inner);
      if (nested.length) return nested;
    }
  }
  return [];
}

function payloads(result: ToolResult): unknown[] {
  if (result.isError) {
    const msg = result.content
      .map((c) => c.text ?? '')
      .join(' ')
      .slice(0, 200);
    throw new Error(`slack tool error: ${msg || 'unknown'}`);
  }
  const out: unknown[] = [];
  if (result.structuredContent !== undefined) out.push(result.structuredContent);
  for (const c of result.content) {
    if (c.type !== 'text' || !c.text) continue;
    try {
      out.push(JSON.parse(c.text));
    } catch {
      // Non-JSON text: handled by the caller (format error unless nothing was expected).
    }
  }
  return out;
}

export function parseMessages(result: ToolResult, fallbackChannel?: string): SlackMessage[] {
  const parsed = payloads(result);
  const hasText = result.content.some((c) => c.type === 'text' && c.text?.trim());
  if (parsed.length === 0 && hasText)
    throw new SlackFormatError('unrecognized Slack MCP result format (expected JSON)');
  return parsed
    .flatMap(candidates)
    .map((m) => toMessage(m, fallbackChannel))
    .filter((m): m is SlackMessage => m !== null);
}

export function parseChannels(result: ToolResult): SlackChannel[] {
  const parsed = payloads(result);
  const hasText = result.content.some((c) => c.type === 'text' && c.text?.trim());
  if (parsed.length === 0 && hasText)
    throw new SlackFormatError('unrecognized channel list format');
  return parsed
    .flatMap((p) => {
      const o = obj(p);
      return Array.isArray(p)
        ? p.map(obj)
        : Array.isArray(o.channels)
          ? o.channels.map(obj)
          : candidates(p);
    })
    .map((c) => ({
      id: s(c.id) ?? '',
      name: s(c.name) ?? '',
      topic: s(obj(c.topic).value) ?? s(c.topic),
    }))
    .filter((c) => c.id && c.name);
}

export class SlackReader {
  readonly #mcp: McpToolCaller;
  readonly #workspaceUrl?: string;

  constructor(mcp: McpToolCaller, opts: { workspaceUrl?: string } = {}) {
    this.#mcp = mcp;
    this.#workspaceUrl = opts.workspaceUrl;
  }

  #withPermalinks(messages: SlackMessage[]): SlackMessage[] {
    return messages.map((m) =>
      m.permalink || !this.#workspaceUrl
        ? m
        : { ...m, permalink: buildPermalink(this.#workspaceUrl, m) },
    );
  }

  /** Search messages by keywords, date range, channel and author. */
  async search(o: SearchOptions): Promise<SlackMessage[]> {
    const filters = searchFilters(o);
    if (!o.keywords?.length && !filters) throw new Error('search needs keywords or filters');
    const args: Record<string, unknown> = {
      keywords: o.keywords ?? [],
      filters,
      natural_language_query: o.question ?? '',
      limit: Math.min(Math.max(o.limit ?? 20, 1), 20),
      sort: 'timestamp',
      include_context: false,
    };
    if (o.after) args.after = String(Math.floor(o.after.getTime() / 1000));
    if (o.before) args.before = String(Math.floor(o.before.getTime() / 1000));
    return this.#withPermalinks(
      parseMessages(await this.#mcp.callTool('slack_search_public_and_private', args)),
    );
  }

  /** Channel history, newest first. */
  async channelHistory(
    channelId: string,
    o: { oldest?: Date; limit?: number } = {},
  ): Promise<SlackMessage[]> {
    if (!SLACK_ID.test(channelId)) throw new Error('invalid channel id');
    const args: Record<string, unknown> = {
      channel_id: channelId,
      limit: Math.min(Math.max(o.limit ?? 50, 1), 100),
    };
    if (o.oldest) args.oldest = (o.oldest.getTime() / 1000).toFixed(6);
    return this.#withPermalinks(
      parseMessages(await this.#mcp.callTool('slack_read_channel', args), channelId),
    );
  }

  /** Parent message and all replies. */
  async thread(channelId: string, ts: string): Promise<SlackMessage[]> {
    if (!SLACK_ID.test(channelId)) throw new Error('invalid channel id');
    if (!/^\d+\.\d+$/.test(ts)) throw new Error('invalid message ts');
    const messages = parseMessages(
      await this.#mcp.callTool('slack_read_thread', { channel_id: channelId, message_ts: ts }),
      channelId,
    );
    return this.#withPermalinks(messages.map((m) => ({ ...m, threadTs: m.threadTs ?? ts })));
  }

  /** Permalink for a message: from Slack if it gave one, else built from the workspace URL. */
  permalink(m: SlackMessage): string | undefined {
    return m.permalink ?? (this.#workspaceUrl ? buildPermalink(this.#workspaceUrl, m) : undefined);
  }

  async findChannels(name: string): Promise<SlackChannel[]> {
    return parseChannels(
      await this.#mcp.callTool('slack_search_channels', {
        keywords: [name],
        natural_language_query: name,
        limit: 10,
      }),
    );
  }
}
