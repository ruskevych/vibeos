# Architecture

## Data flow

```
Claude Code ──HTTP hooks──▶ POST /hooks/claude-code ─┐
Claude Code ─AskUserQuestion─▶ POST /hooks/claude-code/ask (held ≤ window) ◀── answer from
             K10 / dashboard via POST /api/questions/:id/answer (QuestionBroker, in memory)
Claude Code ─PermissionRequest─▶ POST /hooks/claude-code/permission (held ≤ window, terminal
             dialog stays usable) ◀── allow/deny via POST /api/permissions/:id/decide (ADR-040)
Codex ──hook → curl──────▶ POST /hooks/codex ───────┤
Codex app-server ─JSON-RPC─▶ (codex client, todo) ───┤   normalize*()    ┌────────────┐
scripts / tests ───────────▶ POST /api/events ───────┴──▶ AgentEvent ───▶│ Store      │
                                                                         │ events (log)│
                                                    applyEvent() (core) ─│ sessions   │
                                                                         └─────┬──────┘
                        GET /api/* (snapshot) ◀────────────────────────────────┤
Dashboard (browser) ◀── WS /ws (push: event+session) ◀─────────────────────────┤
K10 (MicroPython)  ◀── GET /api/device/summary (poll, bearer token) ◀──────────┘
```

### Control path (ADR-016/017): propose → confirm → execute

```
voice (K10 text/WAV, dashboard box) ─▶ VoiceGateway (per-device context) ─┐
dashboard / API POST /api/agents/…, /api/handoffs, /api/approvals/resolve ─┤
                                                                           ▼
                     Orchestrator.propose(capability, params)  — resolves cwd/prompt/target now,
                       registry.parseInput (zod)                 checks project roots + provider
                                  │ level read/prepare → run now (tasks, Slack reads)
                                  │ level execute      → PendingAction (status pending, TTL 2 min)
                                  ▼
       confirm on a trusted surface: loopback dashboard ('dashboard') or token device ('device-button')
                                  ▼
       AgentProvider (createAgentProvider(driver, reader)) ─▶ ClaudeCodeDriver (`claude -p` stream-json)
                                                          └─▶ CodexAppServerDriver (JSON-RPC stdio)
       driver output ─▶ AgentEvent ─▶ same ingest path as hooks (store, reducer, WS)
```

Slack: `SlackReader` ─HTTP (MCP streamable)─▶ mcp.slack.com, user OAuth token from
`data/secrets/slack.json`. `runSlackTriage` reads channels → `extractTasks` → `TaskRepo.create`
(dedup) → tasks with `approvalStatus: proposed` for review. Nothing is ever posted to Slack.

## Modules

| Path                                | Responsibility                                                                                                                                                                         | Key files                                                                                                                                                                                     |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `packages/core`                     | Normalized model and pure logic. No I/O, no agent specifics.                                                                                                                           | `model.ts` (schema, statuses, event types), `reducer.ts` (status/attention rules), `summary.ts` (attention queue, overview, indicator, device summary)                                        |
| `packages/core` (control)           | Permission levels, pending actions, unified tasks, dedup                                                                                                                               | `permissions.ts`, `task.ts`                                                                                                                                                                   |
| `packages/orchestration`            | Provider-neutral agent control and capability registry                                                                                                                                 | `provider.ts` (`ProviderDriver`, `AgentProvider`), `registry.ts` (`BUILTIN_CAPABILITIES`), `projects.ts`, `handoff.ts`                                                                        |
| `packages/integrations/claude-code` | Hook payload → `AgentEvent`; settings.json merge; `claude -p` driver + live inbox delivery (ADR-027); skill discovery; AskUserQuestion answer body; permission decision body (ADR-040) | `normalize.ts`, `settings.ts`, `ask.ts`, `permission.ts`, `driver.ts`, `inbox.ts`, `skills.ts`, `fixtures/` (real payloads)                                                                   |
| `packages/voice`                    | Voice intents, rules parser, conversation context, spoken responses, WAV helpers (pure)                                                                                                | `intents.ts`, `parse.ts`, `respond.ts`, `conversation.ts`, `speech.ts`                                                                                                                        |
| `packages/integrations/codex`       | hook payload and app-server message → `AgentEvent`; hooks.json merge; JSON-RPC app-server driver                                                                                       | `hook.ts`, `normalize.ts`, `hooks-config.ts`, `rpc.ts`, `app-server.ts`                                                                                                                       |
| `packages/integrations/slack`       | Slack MCP client, OAuth PKCE + token file, reader, task extraction, triage                                                                                                             | `mcp-client.ts`, `oauth.ts`, `reader.ts`, `extract.ts`, `triage.ts`, `capabilities.ts`                                                                                                        |
| `apps/server`                       | Fastify app, auth, SQLite store, WS broadcast, dashboard hosting, orchestration wiring, held agent questions and permission prompts                                                    | `app.ts`, `questions.ts`, `permissions.ts`, `routes/orchestration.ts`, `orchestrator.ts`, `voice-gateway.ts`, `speech.ts`, `db/store.ts`, `db/work.ts`, `auth.ts`, `config.ts`, `migrations/` |
| `apps/dashboard/public`             | Terminal-style confirmation UI (vanilla ES modules, no build, ADR-021)                                                                                                                 | `app.js`, `question.js`, `panels.js`, `dom.js`, `robot.js` (mascot, ADR-022; art in `assets/robot/`)                                                                                          |
| `apps/k10-alt`                      | Beacon, default K10 client (ADR-025). Installer and ZIP use `K10_DIR` in `scripts/lib/k10.ts`.                                                                                         | `main.py` (hardware), `ui.py` (gestures and state), `view.py` (display bands), `tools/preview.py` (gallery and comparison)                                                                    |
| `apps/k10`                          | Classic K10 client and preview fixtures (ADR-024), including optional touch                                                                                                            | `main.py` (hardware), `ui.py` (state), `view.py` (layout + dirty-rect painter), `faces.py`, `tools/preview.py`                                                                                |
| `scripts`                           | bootstrap, hook installer, demo events                                                                                                                                                 |                                                                                                                                                                                               |

## Normalized model (`packages/core/src/model.ts`)

`AgentEvent { id, agent, sessionId, project, eventType, timestamp, payload }`

- `id` is an idempotency key chosen by the adapter; duplicates are ignored (`INSERT OR IGNORE`).
- `eventType` ∈ `session.started|ended`, `prompt.submitted`, `turn.started|completed|failed|interrupted`,
  `tool.started|completed|failed`, `approval.requested|resolved`, `input.requested`,
  `status.changed`, `notification`, `error`.
- `payload` conventions: `summary`, `text`, `tool`, `message`, `status`, `reason`, `next`
  (turn.completed: the prompt the agent suggests next, ADR-036). Adapters store
  short, truncated, redacted values only.

`Session` = reduction of its events: `status` (starting, working, waiting_for_input,
waiting_for_approval, completed, failed, interrupted, idle, unknown), `currentTask`, `lastAction`,
`attention {kind: approval|input|error|review, reason, since}`, timestamps, `eventCount`,
`suggestion` (the last turn's `next`, cleared by any later activity; K10 summary key `nx`).

Attention priority: approval > input > error > review (completed, awaiting review). Attention is
cleared by subsequent agent activity, by session end, or by user dismissal (`POST
/api/sessions/:key/dismiss`; status is left unchanged). Sessions idle for 2h or ended are inactive.
The K10 summary lists only relevant sessions (ADR-034, `isRelevant()`): attention or an open
question always; otherwise not ended and active within 30 min (running) or 15 min (other).

## HTTP API (apps/server/src/app.ts)

| Method   | Path                                                                                                                                              | Auth                        | Purpose                                                                                                                                                            |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| GET      | `/health`                                                                                                                                         | none                        | liveness + DB ping                                                                                                                                                 |
| POST     | `/hooks/claude-code`                                                                                                                              | loopback only               | Claude hook target; always `204`, empty body                                                                                                                       |
| POST     | `/hooks/claude-code/ask`                                                                                                                          | loopback only               | opt-in AskUserQuestion PermissionRequest hook (ADR-015/042): held ≤ answer window; `200` answer body only after a person answered, else `204`                      |
| POST     | `/hooks/claude-code/permission`                                                                                                                   | loopback only               | opt-in PermissionRequest hook (ADR-040): held ≤ approval window; `200` allow/deny body only after a person decided, else `204`                                     |
| POST     | `/hooks/claude-code/status`                                                                                                                       | loopback only               | status line input (ADR-028): keeps only `rate_limits`, answers the line it prints, e.g. `5h 48% · 7d 31%`                                                          |
| POST     | `/hooks/codex`                                                                                                                                    | loopback only               | Codex hook target (curl forwarder); always `204`, empty body                                                                                                       |
| POST     | `/api/events`                                                                                                                                     | local or token              | ingest a normalized event (`202 {seq}` / `{duplicate}`)                                                                                                            |
| GET      | `/api/overview`                                                                                                                                   | local or token              | overview + attention + sessions + 50 recent events                                                                                                                 |
| GET      | `/api/sessions`, `/api/sessions/:key`                                                                                                             | local or token              | sessions; one session + its events                                                                                                                                 |
| POST     | `/api/sessions/:key/dismiss`                                                                                                                      | local or token              | clear attention flag                                                                                                                                               |
| GET      | `/api/attention`                                                                                                                                  | local or token              | attention queue                                                                                                                                                    |
| GET      | `/api/events?since=&limit=&session=`                                                                                                              | local or token              | event log (cursor = `seq`)                                                                                                                                         |
| GET      | `/api/device/summary`                                                                                                                             | local or token              | compact K10 snapshot; records `X-Device-Id` (+ `questions`, per-session `q`, permission `pa`/`pe`, pending `actions` ≤3 `{id, preview, exp}`, Claude limits `lim`) |
| GET      | `/api/questions`, `/api/questions/:id`                                                                                                            | local or token              | pending agent questions (truncated, ADR-015)                                                                                                                       |
| POST     | `/api/questions/:id/answer`                                                                                                                       | local or token              | answer with options and/or free text; only a person, never VibeOS itself                                                                                           |
| POST     | `/api/questions/:id/release`                                                                                                                      | local or token              | give the question back to the agent's own UI (`204` to the hook)                                                                                                   |
| GET      | `/api/permissions`, `/api/permissions/:id`                                                                                                        | local or token              | held Claude permission prompts: tool, one-line preview, full redacted call, `complete` (ADR-040)                                                                   |
| POST     | `/api/permissions/:id/decide`                                                                                                                     | local or token, same-origin | `{behavior: allow\|deny}` from a person; surface from the connection; allow refused when the call is too long to show                                              |
| POST     | `/api/voice/intent`                                                                                                                               | local or token              | `{intent, slots}` or `{text}` → `{speech, deviceAction?, supported, requiresConfirmation}` (read-only)                                                             |
| GET      | `/api/system`                                                                                                                                     | local or token              | db stats, WS clients, devices last seen                                                                                                                            |
| GET      | `/api/capabilities`, `/api/providers`, `/api/projects`                                                                                            | local or token              | registry (with JSON schemas, levels, required permissions), provider capabilities + skills, projects under roots                                                   |
| GET      | `/api/agents/:agent/sessions[/:id]`                                                                                                               | local or token              | sessions and events for one provider                                                                                                                               |
| POST     | `/api/agents/:agent/sessions`, `…/:id/messages`, `…/:id/interrupt`, `…/:id/terminal` (ADR-023), `/api/handoffs`, `/api/approvals/resolve`         | local or token, same-origin | **propose** an execute action → `202` PendingAction (nothing runs)                                                                                                 |
| GET      | `/api/actions[/:id]`                                                                                                                              | local or token              | pending/finished actions; `:id` includes the audit log                                                                                                             |
| POST     | `/api/actions/:id/confirm`, `/cancel`                                                                                                             | local or token, same-origin | confirm (surface derived from the connection) runs the stored request once; cancel                                                                                 |
| GET/POST | `/api/tasks`, POST `/api/tasks/:id/review`                                                                                                        | local or token, same-origin | unified tasks (dedup on create); approve/reject                                                                                                                    |
| GET      | `/api/integrations`                                                                                                                               | local or token              | Slack configured/connected/team/channel count (never tokens)                                                                                                       |
| GET/POST | `/api/integrations/slack/connect`, `/callback`, `/disconnect`                                                                                     | **loopback only**           | OAuth connection management                                                                                                                                        |
| POST     | `/api/integrations/slack/search`, `/thread`, `/triage`                                                                                            | local or token, same-origin | read-only Slack search/thread; triage → proposed tasks                                                                                                             |
| POST     | `/api/voice/converse`                                                                                                                             | local or token              | `{text}` / `{intent}` / `{interrupt}` with per-device context → `{kind, speech, deviceAction?, pendingAction?}`                                                    |
| POST     | `/api/voice/audio`, `/api/voice/tts`                                                                                                              | local or token              | WAV (≤ 2 MB, ≤ 30 s) → STT → converse; text → WAV (16 kHz stereo)                                                                                                  |
| POST     | `/api/voice/prompt/:sessionKey`                                                                                                                   | local or token              | WAV → STT → transcript as spoken becomes a pending `agent.send_message` for that session (`confirm_action`); 409 if busy (ADR-026)                                 |
| POST     | `/api/next-prompt/:sessionKey`                                                                                                                    | local or token, same-origin | the session's own `suggestion` becomes a pending `agent.send_message` (`confirm_action`); no body read; 409 if busy or none (ADR-036)                              |
| WS       | `/ws`                                                                                                                                             | local or token (`?token=`)  | `hello`, then `{type:'event', event, session}` / `{type:'session'}` / `{type:'action'}` / `{type:'task'}` Also `{type:'questions'}`.                               |
| GET      | `/`, `/styles.css`, `/app.js`, `/dom.js`, `/panels.js`, `/question.js`, `/robot.js`, `/assets/robot/{faces,head}.json`, `/assets/robot/head.webp` | none                        | dashboard files (no data); fixed allowlist in `dashboard.ts`                                                                                                       |

Clients resync with `GET /api/overview` on every (re)connect; `seq` lets them detect gaps.
The K10 polls a full snapshot, so it cannot miss state while disconnected.

## Storage

SQLite via `node:sqlite` (built into Node ≥ 22.13), WAL mode, file at `VIBEOS_DB_PATH`
(default `data/vibeos.db`, gitignored). Tables: `events` (append-only log), `sessions` (JSON of
the reduced `Session`), `tasks`, `actions` (pending actions with resolved params), `action_log`
(audit trail of every transition and actor), `kv` (e.g. last Slack check), `schema_migrations`. Ingest = one transaction: insert event, re-reduce
session, upsert. No retention policy yet (BACKLOG).

## Security model

- Trust boundary is the Mac user account. Loopback requests with a loopback `Host` header are
  trusted; anything else needs `Authorization: Bearer <VIBEOS_DEVICE_TOKEN>` (timing-safe compare).
- The Host check defeats DNS-rebinding pages reading local data; no CORS headers are sent.
- The server refuses to bind a non-loopback host without a token of ≥ 24 chars.
- The Claude observation hook endpoint is loopback-only and can never influence Claude (always
  empty `204`; HTTP hook failures are non-blocking per Claude Code docs; timeout 2s).
- Exception (ADR-015, opt-in): `/hooks/claude-code/ask` returns an `AskUserQuestion` answer, only
  after a person answered on the dashboard or a token-holding device (K10 confirms by holding B).
  It never answers another tool and never picks an answer itself. Expiry, release, disconnect or
  shutdown → `204`, and Claude asks in the terminal. Pending questions live only in memory.
- Exception (ADR-040, opt-in): `/hooks/claude-code/permission` returns allow or deny for that one
  tool call, only after a person decided (K10 B hold on the confirm screen, or a dashboard
  click). Never `updatedInput`/`updatedPermissions`/`interrupt`; `AskUserQuestion` and
  `ExitPlanMode` are never decided. The terminal dialog stays usable while it is held; the first
  answer wins. Expiry, disconnect, the call settling in the terminal, or shutdown → `204`.
- `/hooks/claude-code/status` (ADR-028) is a status line command, not a hook: Claude does not
  read its reply as a decision. It answers the line the status bar prints and keeps only
  `rate_limits`.
- No endpoint executes arbitrary commands. Agent control is limited to the registry's execute
  capabilities, which are only proposed by an API call and run after confirmation on the local
  dashboard or a token-authenticated device button (ADR-017). A spoken "yes" never confirms;
  actions expire after 2 minutes; params (cwd, prompt, target) are fixed at proposal time.
- Agents run only inside `VIBEOS_PROJECT_ROOTS` (`/` and the home dir are refused), with a
  scrubbed environment (no `VIBEOS_*`/`SLACK_*`), never with `bypassPermissions`.
- Write routes reject cross-site browser requests (`Origin` must match the Host).
- Slack: read-only user scopes; token file `data/secrets/slack.json` (0600); connect/disconnect
  are loopback-only; no API returns tokens; the K10 only ever sees speech and action previews.
- Data minimization: prompts/messages truncated (≤ 200 chars), obvious `NAME=secret` redacted,
  tool output never stored.
- Codex approval requests are relayed only as a confirmed `agent.resolve_approval` action; nothing
  is auto-approved. Claude permission prompts are not answerable from VibeOS (`-p` mode reports
  denials instead).

## Integration boundaries

Adapters are pure functions from agent payloads to `AgentEvent | null` plus (for Codex) a process
client that owns the transport. Adding an agent never changes the server routes except to mount
its ingestion transport. Details: `docs/integrations/claude-code.md`, `docs/integrations/codex.md`.
