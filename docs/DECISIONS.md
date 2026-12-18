# Architecture decisions

Append-only. To change a decision, add a new entry that supersedes the old one.

### ADR-001 Repository in place, pnpm monorepo (2026-12-18)

The working directory was already named `vibeos`, so the repo root is that directory (no nested
`vibeos/vibeos`). pnpm workspaces: `apps/server`, `packages/*`, `packages/integrations/*`.

### ADR-002 No `packages/shared`; `core` holds the domain (2026-12-18)

The proposed split `core` + `shared` had no distinct content: the normalized model _is_ the
shared contract. One pure package (`@vibeos/core`) avoids an empty abstraction. Split later only
if a non-domain utility set appears.

### ADR-003 Run TypeScript via Node type stripping; no build step (2026-12-18)

Node 24 executes `.ts` directly. Packages export `./src/index.ts`; imports use `.ts` extensions;
`erasableSyntaxOnly` is enforced. `tsc` is only a type checker. Removes tsx/tsup/dist and
stale-build bugs. Constraint: no enums/namespaces/parameter properties. Requires Node ≥ 24.

### ADR-004 SQLite via built-in `node:sqlite`, hand-written SQL migrations (2026-12-18)

Avoids a native addon (better-sqlite3) and an ORM (Drizzle has no node:sqlite driver we rely
on). Two tables, simple queries; a 40-line forward-only migrator is enough. Revisit if queries
grow complex.

### ADR-005 TypeScript pinned to 6.0.x (2026-12-18)

TypeScript 7 is latest, but `typescript-eslint` 8.x supports `<6.1`. Upgrade both together.

### ADR-006 Claude Code via native `http` hooks (2026-12-18)

Claude Code supports `type: "http"` hooks that POST the same JSON as command hooks. No helper
script or `curl` needed. Non-2xx/timeouts are non-blocking by default; we never set `onFailure`,
use a 2s timeout and always answer `204` with no body. Installed into `~/.claude/settings.json`
by `pnpm hooks:install`, which merges non-destructively and backs up first.

### ADR-007 Event ids are adapter-chosen idempotency keys (2026-12-18)

Claude hooks carry no event id/timestamp. Id = `claude-code:<session>:<hook>:<tool_use_id>` for
tool events, else a hash of the raw payload. Server stamps receive time. Exact retries dedupe.

### ADR-008 Dashboard is static vanilla JS served by the server (2026-12-18)

The dashboard is a debug UI. No React/Vite: 3 static files, `// @ts-check` + JSDoc types checked
by `tsc`. Served from a fixed allowlist of routes. Revisit with an ADR if it grows past ~600 lines.

### ADR-009 K10 polls a compact snapshot over HTTP instead of WebSocket (2026-12-18)

Official K10 MicroPython docs show no HTTP or WebSocket client (only MQTT). Polling
`/api/device/summary` with a raw-socket HTTP/1.0 client needs only `socket` + `json`, survives
disconnects without event loss (state snapshot), and keeps the device stateless.

### ADR-010 Device auth: bearer token for all non-local requests (2026-12-18)

Default bind is `127.0.0.1`. To use the K10 the user sets `VIBEOS_HOST=0.0.0.0`; then every
non-loopback request needs the token from `.env`. Hook ingestion stays loopback-only. Host header
check blocks DNS rebinding. Server refuses LAN binding without a ≥ 24-char token.

### ADR-011 Codex: app-server first, read-only, mapper before client (2026-12-18)

Official integration is `codex app-server` (JSON-RPC over stdio). Codex CLI is not installed on
the dev machine, so only a docs-based mapper with tests exists. The client must be built against
`codex app-server generate-ts` output. Open question: app-server streams events only for threads
it runs; observing the user's interactive Codex TUI sessions may require Codex hooks or
`thread/list` polling instead (see docs/integrations/codex.md).

### ADR-012 Store minimal, redacted payloads (2026-12-18)

Prompts and messages truncated to ≤ 200 chars, `NAME=secret` patterns redacted, tool output never
stored. The DB is local but may be shared in bug reports; keep it boring.

### ADR-013 Voice: provider-independent intents, server-composed responses (2026-12-18)

Official K10 docs document no MicroPython speech recognition or TTS (ASR exists in Arduino and
Mind+; TTS only as a Mind+ block). So: (1) all voice front ends emit one normalized
`{intent, slots}` schema (`packages/voice`); (2) the Mac composes the spoken/displayed response,
keeping firmware small; (3) device actions are UI-only; (4) `SEND_AGENT_INSTRUCTION` is recognized
but never executed until a control ADR exists; (5) no hardware speech call is written until
`apps/k10/tools/probe.py` verifies it on the device; until then responses are shown on screen and
every voice command has a button equivalent. Whether to move the K10 client to Arduino for
documented ASR is deferred to VOS-023 (user decision).

### ADR-014 Codex: hooks for the user's sessions, app-server for VibeOS-run threads (2026-12-18)

Supersedes the open question in ADR-011. Verified with Codex 0.179.0: app-server streams events
only for threads loaded in its own process and has no method to subscribe to another process's
thread, so it cannot observe the user's interactive Codex sessions. Codex has Claude-style
lifecycle hooks (`~/.codex/hooks.json`) that run inside the user's own Codex process, but only
`command` handlers (no HTTP) and only after the user trusts them. Decision: primary channel =
an async command hook that forwards stdin to `POST /hooks/codex` on loopback (VOS-013); the
app-server client is secondary, for threads VibeOS starts and for `thread/list` discovery
(VOS-014). Neither channel ever answers approval requests.

### ADR-015 Answer agent questions from the K10 and dashboard (2026-12-18)

Supersedes the "always answer `204` with no body" rule of ADR-006 **for one new endpoint only**
(`POST /hooks/claude-code/ask`). Research: `docs/integrations/claude-code.md` and `codex.md`.

- **Scope: questions, not permissions.** VibeOS may deliver the user's answer to a question the
  agent asked with suggested options: Claude Code `AskUserQuestion` now; Codex
  `item/tool/requestUserInput` later, only for VibeOS-run app-server threads (VOS-033, after
  VOS-014). An answer gives information. It does not grant a capability. Tool permissions
  (Claude `PermissionRequest`, Codex approvals) are **out of scope** and stay terminal-only
  (ADR-014 unchanged); VOS-030 owns that design. The hook returns `permissionDecision: "allow"`,
  but only for the `AskUserQuestion` tool. Claude's docs require it to deliver `answers`, and
  the tool has no side effect. The server checks `tool_name` itself and never trusts the matcher.
- **Never auto-answered.** The server only relays an answer a person gave on a trusted surface.
  There is no default answer, and a timeout never picks one.
- **Trusted surfaces / auth.** The dashboard (loopback) and devices holding the bearer token
  (ADR-010). Same `requireLocalOrToken` guard. The hook endpoint stays loopback-only.
- **Confirmation.** K10: choose an option with B, then a confirm screen shows the choice, and
  **holding B (≥ 0.8 s)** sends it. A short press of B cancels. Dashboard: an explicit Send click
  per question set.
- **Timeout and fallback (fail-open).** The server holds the hook request for at most
  `VIBEOS_ANSWER_WINDOW_SECONDS` (default 60, max 280; 0 = never hold). The installed hook
  timeout is 300 s. The question can be answered only while its request is held, and the
  pending state lives only in memory. Any of these replies `204` (no decision), so Claude shows
  its normal terminal dialog: window expiry, "answer in terminal" (K10 or dashboard), the hook
  connection closing, or server shutdown. Server down = connection refused = non-blocking
  per Claude's docs. Opt-in: only `pnpm hooks:install --answers` adds the hook.
- **Known cost.** While the request is held, the terminal very likely cannot show the dialog
  (not documented; to verify in VOS-034). That is why the window is short and configurable, and
  why "answer in terminal" exists.
- **Idempotency.** Server-generated question id. The first valid answer wins. Resending the
  identical answer returns `200 {duplicate: true}`. A different answer, or any answer after
  release/expiry, returns `409`. Recently resolved ids are kept 10 min for this. A terminal
  answer cannot race a hook answer, because the terminal dialog only appears after release.
- **Custom answers: dashboard text field.** Two buttons and a 240×320 screen make text entry
  impractical. Generic presets ("yes", "you decide") add little over "answer in terminal". On-device
  speech recognition is blocked (VOS-023). So the K10 offers the agent's options plus "answer in
  terminal", and free text comes from the dashboard. Claude's docs say custom text goes in
  `answers`. Voice can later feed the same endpoint with `{text}`. K10 multi-select questions
  accept one option (a valid subset); the dashboard supports several.
- **Audit and minimization.** Answering records a `notification` event ("Answered from k10")
  without the answer text. Question texts are truncated and kept only in memory.
- **New core concept.** `packages/core/src/questions.ts` holds the agent-neutral question shape
  and answer validation, shared by Claude now and Codex later. Agent-specific parsing and the hook
  response live in `packages/integrations/claude-code/src/ask.ts`.
