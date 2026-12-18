/**
 * OAuth for the Slack MCP server, following the MCP authorization spec:
 * 401 → protected-resource metadata → authorization-server metadata → authorization code + PKCE.
 *
 * Verified 2026-12-18 (public metadata only): resource `https://mcp.slack.com`, authorization
 * server `https://mcp.slack.com` with authorization_endpoint `https://slack.com/oauth/v2_user/authorize`,
 * token_endpoint `https://slack.com/api/oauth.v2.user.access`, PKCE S256, `client_secret_post`,
 * refresh tokens, and NO dynamic client registration — a Slack app's client id/secret is required.
 * The token response shape is Slack's (`ok`, `access_token`, ...) and is not yet verified live.
 */
import { createHash, randomBytes } from 'node:crypto';
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import type { FetchLike } from './mcp-client.ts';

export interface AuthServerMetadata {
  issuer: string;
  authorization_endpoint: string;
  token_endpoint: string;
  code_challenge_methods_supported?: string[];
  token_endpoint_auth_methods_supported?: string[];
}

export interface SlackTokens {
  accessToken: string;
  refreshToken?: string;
  /** ISO time; absent = does not expire. */
  expiresAt?: string;
  scope?: string;
  teamId?: string;
  teamName?: string;
  userId?: string;
}

/** Read-only scopes VibeOS asks for. Nothing that writes (chat:write etc.). */
export const DEFAULT_SLACK_SCOPES = [
  'search:read.public',
  'search:read.private',
  'channels:history',
  'groups:history',
  'channels:read',
  'groups:read',
  'users:read',
];

export async function discoverAuthServer(
  mcpUrl: string,
  fetchFn: FetchLike = (u, i) => fetch(u, i),
): Promise<{ resource: string; metadata: AuthServerMetadata }> {
  const origin = new URL(mcpUrl).origin;
  const prRes = await fetchFn(`${origin}/.well-known/oauth-protected-resource`, { method: 'GET' });
  if (!prRes.ok) throw new Error(`protected-resource metadata: http ${prRes.status}`);
  const pr = (await prRes.json()) as { resource?: string; authorization_servers?: string[] };
  const issuer = pr.authorization_servers?.[0];
  if (!issuer) throw new Error('no authorization server advertised');
  const asRes = await fetchFn(`${new URL(issuer).origin}/.well-known/oauth-authorization-server`, {
    method: 'GET',
  });
  if (!asRes.ok) throw new Error(`authorization-server metadata: http ${asRes.status}`);
  const metadata = (await asRes.json()) as AuthServerMetadata;
  if (!metadata.authorization_endpoint || !metadata.token_endpoint)
    throw new Error('incomplete authorization-server metadata');
  if (!metadata.code_challenge_methods_supported?.includes('S256'))
    throw new Error('authorization server does not support PKCE S256');
  return { resource: pr.resource ?? origin, metadata };
}

export function createPkce(): { verifier: string; challenge: string } {
  const verifier = randomBytes(32).toString('base64url');
  const challenge = createHash('sha256').update(verifier).digest('base64url');
  return { verifier, challenge };
}

export function buildAuthorizeUrl(p: {
  metadata: AuthServerMetadata;
  clientId: string;
  redirectUri: string;
  scopes: string[];
  state: string;
  codeChallenge: string;
  resource: string;
}): string {
  const url = new URL(p.metadata.authorization_endpoint);
  url.searchParams.set('response_type', 'code');
  url.searchParams.set('client_id', p.clientId);
  url.searchParams.set('redirect_uri', p.redirectUri);
  // Slack's user-token flow reads `user_scope`; `scope` is the OAuth standard. Send both.
  url.searchParams.set('scope', p.scopes.join(' '));
  url.searchParams.set('user_scope', p.scopes.join(','));
  url.searchParams.set('state', p.state);
  url.searchParams.set('code_challenge', p.codeChallenge);
  url.searchParams.set('code_challenge_method', 'S256');
  url.searchParams.set('resource', p.resource);
  return url.toString();
}

/** Parse a Slack (or standard OAuth) token response into SlackTokens. */
export function parseTokenResponse(body: Record<string, unknown>, now: Date): SlackTokens {
  if (body.ok === false || typeof body.error === 'string')
    throw new Error(`token request failed: ${String(body.error ?? 'unknown')}`);
  const user = (body.authed_user ?? {}) as Record<string, unknown>;
  const accessToken = (body.access_token ?? user.access_token) as string | undefined;
  if (!accessToken) throw new Error('token response has no access_token');
  const expiresIn = Number(body.expires_in ?? user.expires_in);
  const team = (body.team ?? {}) as Record<string, unknown>;
  return {
    accessToken,
    refreshToken: (body.refresh_token ?? user.refresh_token) as string | undefined,
    expiresAt: Number.isFinite(expiresIn)
      ? new Date(now.getTime() + expiresIn * 1000).toISOString()
      : undefined,
    scope: (body.scope ?? user.scope) as string | undefined,
    teamId: team.id as string | undefined,
    teamName: team.name as string | undefined,
    userId: (body.user_id ?? user.id) as string | undefined,
  };
}

async function tokenRequest(
  endpoint: string,
  form: Record<string, string>,
  fetchFn: FetchLike,
  now: Date,
): Promise<SlackTokens> {
  const res = await fetchFn(endpoint, {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams(form).toString(),
  });
  if (!res.ok) throw new Error(`token endpoint http ${res.status}`);
  return parseTokenResponse((await res.json()) as Record<string, unknown>, now);
}

/** Tokens on disk under data/secrets (gitignored), readable only by the user. */
export class TokenFile {
  readonly path: string;
  constructor(path: string) {
    this.path = path;
  }
  load(): SlackTokens | null {
    if (!existsSync(this.path)) return null;
    try {
      return JSON.parse(readFileSync(this.path, 'utf8')) as SlackTokens;
    } catch {
      return null;
    }
  }
  save(tokens: SlackTokens): void {
    mkdirSync(dirname(this.path), { recursive: true, mode: 0o700 });
    writeFileSync(this.path, JSON.stringify(tokens), { mode: 0o600 });
    chmodSync(this.path, 0o600);
  }
  clear(): void {
    rmSync(this.path, { force: true });
  }
}

export interface SlackOAuthConfig {
  mcpUrl: string;
  clientId: string;
  clientSecret: string;
  redirectUri: string;
  scopes?: string[];
}

const STATE_TTL_MS = 10 * 60 * 1000;

/**
 * Connection manager: starts the authorization flow, completes it on callback, stores and
 * refreshes tokens. Never exposes tokens: `status()` returns only non-secret metadata.
 */
export class SlackOAuth {
  readonly #cfg: SlackOAuthConfig;
  readonly #store: TokenFile;
  readonly #fetch: FetchLike;
  readonly #now: () => Date;
  readonly #pending = new Map<string, { verifier: string; expires: number }>();
  #discovered: { resource: string; metadata: AuthServerMetadata } | null = null;
  #refreshing: Promise<SlackTokens | null> | null = null;

  constructor(cfg: SlackOAuthConfig, store: TokenFile, fetchFn?: FetchLike, now?: () => Date) {
    this.#cfg = cfg;
    this.#store = store;
    this.#fetch = fetchFn ?? ((u, i) => fetch(u, i));
    this.#now = now ?? (() => new Date());
  }

  async #discover() {
    this.#discovered ??= await discoverAuthServer(this.#cfg.mcpUrl, this.#fetch);
    return this.#discovered;
  }

  /** Returns the URL to open in the user's browser. */
  async begin(): Promise<string> {
    const { metadata, resource } = await this.#discover();
    const now = this.#now().getTime();
    for (const [k, v] of this.#pending) if (v.expires < now) this.#pending.delete(k);
    const state = randomBytes(16).toString('base64url');
    const { verifier, challenge } = createPkce();
    this.#pending.set(state, { verifier, expires: now + STATE_TTL_MS });
    return buildAuthorizeUrl({
      metadata,
      resource,
      clientId: this.#cfg.clientId,
      redirectUri: this.#cfg.redirectUri,
      scopes: this.#cfg.scopes ?? DEFAULT_SLACK_SCOPES,
      state,
      codeChallenge: challenge,
    });
  }

  /** Completes the flow. Throws on unknown/expired state (CSRF protection). */
  async complete(code: string, state: string): Promise<void> {
    const pending = this.#pending.get(state);
    this.#pending.delete(state);
    if (!pending || pending.expires < this.#now().getTime())
      throw new Error('invalid or expired state');
    const { metadata } = await this.#discover();
    const tokens = await tokenRequest(
      metadata.token_endpoint,
      {
        grant_type: 'authorization_code',
        code,
        redirect_uri: this.#cfg.redirectUri,
        client_id: this.#cfg.clientId,
        client_secret: this.#cfg.clientSecret,
        code_verifier: pending.verifier,
      },
      this.#fetch,
      this.#now(),
    );
    this.#store.save(tokens);
  }

  /** A valid access token, refreshing it when it is about to expire; null if not connected. */
  async accessToken(): Promise<string | null> {
    const tokens = this.#store.load();
    if (!tokens) return null;
    const expiring =
      tokens.expiresAt && Date.parse(tokens.expiresAt) - 60_000 <= this.#now().getTime();
    if (!expiring) return tokens.accessToken;
    if (!tokens.refreshToken) return null;
    this.#refreshing ??= this.#refresh(tokens).finally(() => (this.#refreshing = null));
    return (await this.#refreshing)?.accessToken ?? null;
  }

  async #refresh(tokens: SlackTokens): Promise<SlackTokens | null> {
    try {
      const { metadata } = await this.#discover();
      const next = await tokenRequest(
        metadata.token_endpoint,
        {
          grant_type: 'refresh_token',
          refresh_token: tokens.refreshToken!,
          client_id: this.#cfg.clientId,
          client_secret: this.#cfg.clientSecret,
        },
        this.#fetch,
        this.#now(),
      );
      const merged = { ...tokens, ...next, refreshToken: next.refreshToken ?? tokens.refreshToken };
      this.#store.save(merged);
      return merged;
    } catch {
      return null;
    }
  }

  status(): { connected: boolean; teamName?: string; scope?: string; expiresAt?: string } {
    const t = this.#store.load();
    return t
      ? { connected: true, teamName: t.teamName, scope: t.scope, expiresAt: t.expiresAt }
      : { connected: false };
  }

  disconnect(): void {
    this.#store.clear();
  }
}
