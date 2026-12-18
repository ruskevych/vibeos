# Slack integration (official Slack MCP server, ADR-019)

Read-only. VibeOS reads Slack to propose tasks; it never posts, reacts, or creates anything in
Slack. Package: `packages/integrations/slack`.

## Verified facts (2026-12-18, public endpoints)

- MCP endpoint `https://mcp.slack.com/mcp` (streamable HTTP) answers `401` with
  `WWW-Authenticate: … resource_metadata=…`.
- Authorization server metadata: authorize `https://slack.com/oauth/v2_user/authorize`, token
  `https://slack.com/api/oauth.v2.user.access`, PKCE `S256`, `client_secret_post`,
  `refresh_token` grant. **No dynamic client registration** → a Slack app (client id + secret) is
  required.
- Tool names and parameters come from the Slack MCP tool schemas: `slack_search_public_and_private`
  (`query`, `sort`, `limit`, …), `slack_read_channel` (`channel_id`, `oldest`, `limit`),
  `slack_read_thread` (`channel_id`, `message_ts`), `slack_search_channels`.

**Not verified:** the exact format of tool results. `parseMessages` expects JSON text content with
a `messages` array and throws `SlackFormatError` otherwise, so a mismatch fails loudly instead of
producing wrong tasks. Capture a real sanitized result first (VOS-048).

## Setup

1. Create a Slack app (api.slack.com/apps), add user token scopes: `search:read.public`,
   `search:read.private`, `channels:history`, `groups:history`, `channels:read`, `groups:read`,
   `users:read`. Redirect URL: `http://localhost:7420/api/integrations/slack/callback`.
2. `.env`: `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `VIBEOS_SLACK_CHANNELS` (channel IDs),
   `VIBEOS_SLACK_WORKSPACE_URL` (for permalinks).
3. Open the dashboard on the Mac → Tasks → **Connect** (loopback only). The token is stored in
   `data/secrets/slack.json` (mode 0600) and refreshed automatically; **Disconnect** deletes it.

## Flow

```
"check the latest Slack messages" (voice) / Check Slack (dashboard) / POST /api/integrations/slack/triage
  → SlackReader.channelHistory(each channel, since last check or `since`)
  → extractTasks: redact secrets, strip mentions/greetings, score obligation/request/work signals,
    skip own messages and chatter, priority from urgency words, project from known project names
  → TaskRepo.create: dedup by source ref, then title similarity ≥ 0.7 among open tasks
  → tasks { approvalStatus: proposed, source: {integration: slack, ref, url (permalink), channel, excerpt} }
  → user approves/rejects on the dashboard
```

`/api/integrations/slack/search` (query, channel, user, after/before dates) and `/thread` expose
the reader directly. Last check time is kept in the `kv` table (`slack.lastCheck`).

## Security

- Read-only scopes only; no write tools are called or registered as capabilities.
- Tokens never leave the Mac: not in any API response, log, WS message or K10 payload.
- Agent processes started by VibeOS do not inherit `SLACK_*` variables.
- Message excerpts are truncated and redacted before storage.
