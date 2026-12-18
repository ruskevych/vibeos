# Architecture

## Data flow

```
Claude Code ──HTTP hooks──▶ POST /hooks/claude-code ─┐
Claude Code ─AskUserQuestion─▶ POST /hooks/claude-code/ask (held ≤ window) ◀── answer from
             K10 / dashboard via POST /api/questions/:id/answer (QuestionBroker, in memory)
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

## Modules

| Path                                | Responsibility                                                                | Key files                                                                                                                                                                                                           |
| ----------------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `packages/core`                     | Normalized model and pure logic. No I/O, no agent specifics.                  | `model.ts` (schema, statuses, event types), `reducer.ts` (status/attention rules), `summary.ts` (attention queue, overview, indicator, device summary), `questions.ts` (agent-neutral question + answer validation) |
| `packages/integrations/claude-code` | Hook payload → `AgentEvent`; settings.json merge; AskUserQuestion answer body | `normalize.ts`, `settings.ts`, `ask.ts`, `fixtures/` (real payloads)                                                                                                                                                |
| `packages/voice`                    | Voice intents, rules parser, spoken responses (pure)                          | `intents.ts`, `parse.ts`, `respond.ts`                                                                                                                                                                              |
| `packages/integrations/codex`       | hook payload and app-server message → `AgentEvent`; hooks.json merge          | `hook.ts`, `normalize.ts`, `hooks-config.ts`                                                                                                                                                                        |
| `apps/server`                       | Fastify app, auth, SQLite store, WS broadcast, dashboard hosting              | `app.ts` (all routes), `questions.ts` (held agent questions), `db/store.ts`, `auth.ts`, `config.ts`, `migrations/`                                                                                                  |
| `apps/dashboard/public`             | Static debug UI (vanilla JS, no build)                                        | `app.js`                                                                                                                                                                                                            |
| `apps/k10`                          | MicroPython device client                                                     | `main.py` (hardware), `ui.py` (pure logic)                                                                                                                                                                          |
| `scripts`                           | bootstrap, hook installer, demo events                                        |                                                                                                                                                                                                                     |

## Normalized model (`packages/core/src/model.ts`)

`AgentEvent { id, agent, sessionId, project, eventType, timestamp, payload }`

- `id` is an idempotency key chosen by the adapter; duplicates are ignored (`INSERT OR IGNORE`).
- `eventType` ∈ `session.started|ended`, `prompt.submitted`, `turn.started|completed|failed|interrupted`,
  `tool.started|completed|failed`, `approval.requested|resolved`, `input.requested`,
  `status.changed`, `notification`, `error`.
- `payload` conventions: `summary`, `text`, `tool`, `message`, `status`, `reason`. Adapters store
  short, truncated, redacted values only.

`Session` = reduction of its events: `status` (starting, working, waiting_for_input,
waiting_for_approval, completed, failed, interrupted, idle, unknown), `currentTask`, `lastAction`,
`attention {kind: approval|input|error|review, reason, since}`, timestamps, `eventCount`.

Attention priority: approval > input > error > review (completed, awaiting review). Attention is
cleared by subsequent agent activity, by session end, or by user dismissal (`POST
/api/sessions/:key/dismiss`; status is left unchanged). Sessions idle for 2h or ended are inactive.

## HTTP API (apps/server/src/app.ts)

| Method | Path                                   | Auth                       | Purpose                                                                                                       |
| ------ | -------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------- |
| GET    | `/health`                              | none                       | liveness + DB ping                                                                                            |
| POST   | `/hooks/claude-code`                   | loopback only              | Claude hook target; always `204`, empty body                                                                  |
| POST   | `/hooks/claude-code/ask`               | loopback only              | opt-in AskUserQuestion hook: held ≤ answer window; `200` answer body only after a person answered, else `204` |
| POST   | `/hooks/codex`                         | loopback only              | Codex hook target (curl forwarder); always `204`, empty body                                                  |
| POST   | `/api/events`                          | local or token             | ingest a normalized event (`202 {seq}` / `{duplicate}`)                                                       |
| GET    | `/api/overview`                        | local or token             | overview + attention + sessions + 50 recent events                                                            |
| GET    | `/api/sessions`, `/api/sessions/:key`  | local or token             | sessions; one session + its events                                                                            |
| POST   | `/api/sessions/:key/dismiss`           | local or token             | clear attention flag                                                                                          |
| GET    | `/api/attention`                       | local or token             | attention queue                                                                                               |
| GET    | `/api/events?since=&limit=&session=`   | local or token             | event log (cursor = `seq`)                                                                                    |
| GET    | `/api/device/summary`                  | local or token             | compact K10 snapshot (+ `questions`, per-session `q`); records `X-Device-Id`                                  |
| GET    | `/api/questions`, `/api/questions/:id` | local or token             | pending agent questions (truncated)                                                                           |
| POST   | `/api/questions/:id/answer`            | local or token             | `{answers:[{option}                                                                                           | {options} | {text}], source?}`→`200`; identical resend `duplicate`; else `409` |
| POST   | `/api/questions/:id/release`           | local or token             | give the question back to the agent's own UI (`204` to the hook)                                              |
| POST   | `/api/voice/intent`                    | local or token             | `{intent, slots}` or `{text}` → `{speech, deviceAction?, supported, requiresConfirmation}` (read-only)        |
| GET    | `/api/system`                          | local or token             | db stats, WS clients, devices last seen                                                                       |
| WS     | `/ws`                                  | local or token (`?token=`) | `hello`, then `{type:'event', event, session}` / `{type:'session'}` / `{type:'questions', questions}`         |
| GET    | `/`, `/app.js`, `/styles.css`          | none                       | dashboard files (no data)                                                                                     |

Clients resync with `GET /api/overview` on every (re)connect; `seq` lets them detect gaps.
The K10 polls a full snapshot, so it cannot miss state while disconnected.

## Storage

SQLite via `node:sqlite` (built into Node ≥ 22.13), WAL mode, file at `VIBEOS_DB_PATH`
(default `data/vibeos.db`, gitignored). Tables: `events` (append-only log), `sessions` (JSON of
the reduced `Session`), `schema_migrations`. Ingest = one transaction: insert event, re-reduce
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
- No endpoint executes commands or approves tool permissions. `dismiss` only changes VibeOS
  display state.
- Data minimization: prompts/messages truncated (≤ 200 chars), obvious `NAME=secret` redacted,
  tool output never stored.
- Future agent control (approve/deny, interrupt) requires an ADR (VOS-030); destructive operations
  are never auto-approved.

## Integration boundaries

Adapters are pure functions from agent payloads to `AgentEvent | null` plus (for Codex) a process
client that owns the transport. Adding an agent never changes the server routes except to mount
its ingestion transport. Details: `docs/integrations/claude-code.md`, `docs/integrations/codex.md`.
