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

### ADR-015 Answer agent questions from the K10 and dashboard (2026-12-18) — permission scope superseded by ADR-040, hook event by ADR-042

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

### ADR-016 Agent orchestration: one provider interface, shared reads, per-agent drivers (2026-12-18)

VibeOS gains a control layer (`@vibeos/orchestration`). Every agent is exposed through one
`AgentProvider` interface (`listSessions`, `getSession`, `getSessionEvents`, `createSession`,
`sendMessage`, `interruptSession`, `getCapabilities`). Reads are implemented once, from the
normalized store, because all agents already feed the same event log. Only the state-changing half
is agent-specific: a `ProviderDriver` in `packages/integrations/<agent>`. Claude Code: `claude -p
--output-format stream-json` (headless CLI; `--session-id` for new sessions, `--resume` for
existing ones; prompt over stdin; no shell; `bypassPermissions` not allowed). Codex: `codex
app-server` stdio JSON-RPC (`thread/start|resume`, `turn/start|interrupt`, `skills/list`), per
ADR-014 only for threads VibeOS runs. Differences are explicit capability flags (e.g. Claude cannot
answer approvals because hooks must never return a decision, ADR-006; interrupt only works for runs
VibeOS started). Agents only start inside `VIBEOS_PROJECT_ROOTS`. Agent processes never receive
`VIBEOS_*`/`SLACK_*` variables. No new runtime dependency (Agent SDK not needed: the CLI is the
supported programmatic interface and is already installed).

### ADR-017 Permission levels and confirmed actions (2026-12-18)

Supersedes ADR-013 point (4) and fulfils the design part of VOS-030. Every capability declares a
level: **read** (no side effects), **prepare** (VibeOS-local drafts: proposed tasks, pending
actions), **execute** (changes agent or external state). Execute never runs directly: the request
becomes a `PendingAction` (capability, validated params, one-line preview, requester, 2-minute
expiry) stored in the `actions` table with an append-only `action_log`. It runs only after
`POST /api/actions/:id/confirm` from a trusted surface — the local dashboard (loopback) or a
physical K10 button press (bearer token). A spoken "yes" never confirms (misrecognition risk): the
device asks the user to press A. Agent approval requests are never answered automatically; relaying
a user decision (Codex, VibeOS-run threads only) is itself an execute action. External write actions
(e.g. sending Slack messages) are not registered at all in this phase. Secrets stay in `.env` /
`data/secrets/` (mode 0600) on the Mac; no API returns them and nothing secret is sent to the K10.

### ADR-018 Unified task model (2026-12-18)

Tasks from Slack, voice, the dashboard or agents share one model (`packages/core/src/task.ts`):
title, description, priority, source {integration, ref, url, author, channel, excerpt}, project,
suggested agent/action, approval status (proposed/approved/rejected) and execution status. Tasks are
always created `proposed`; approving does not run anything — running a task with an agent is a
separate execute action. Duplicates: same source ref (e.g. Slack channel + thread ts) or title token
Jaccard ≥ 0.7 against open tasks; rejected tasks still block exact-source duplicates. Stored in the
`tasks` table (migration 002).

### ADR-019 Slack via the official Slack MCP server, read-only (2026-12-18)

Slack is an external integration reached through the official Slack MCP server (remote, Streamable
HTTP) rather than the Web API, so VibeOS uses the same tools and scopes the user already grants to
MCP clients. A small built-in MCP client (JSON-RPC `initialize` + `tools/call`, JSON or SSE
responses) avoids a dependency; OAuth follows the MCP authorization spec (protected-resource and
authorization-server metadata discovery, authorization code + PKCE) with the client id/secret in
`.env` and tokens in `data/secrets/slack.json` (0600). Connect/callback routes are loopback-only.
Only read tools are used (search, channel history, thread, channel search); permalinks come from
results or are built from the workspace URL. Task extraction is rule-based and pure (an LLM extractor
may be added behind the same interface). Unverified until a real connection: the MCP URL, its OAuth
metadata, and the text format of tool results (parser accepts structured JSON and text).

### ADR-020 Voice gateway: conversation context, provider-neutral speech (2026-12-18)

`/api/voice/converse` adds a short per-device context (last 6 turns, 2-minute TTL, in memory) on
top of the stateless intent layer (ADR-013 points 1–3 stand). Utterances are classified as command,
question, conversation, confirm, cancel or correction; follow-ups ("and Codex?") and corrections
("no, the web one") reuse the previous intent with a new target. Interrupt/cancel stops speech on the
device and cancels the device's pending action. Speech-to-text and text-to-speech sit behind provider
interfaces configured only in `.env`: TTS defaults to macOS `say` (built in), STT is a configured
local command (e.g. whisper.cpp) with fixed argv and no shell, or none. Audio is never persisted.

### ADR-021 Dashboard as a few ES modules, terminal-style UI (2026-12-18)

Supersedes ADR-008's "3 static files" and its ~600-line trigger. The dashboard is now the
everyday confirmation surface (questions, actions, tasks), not just a debug page, and grew past
600 lines. It stays dependency-free with no build step, `// @ts-check` + JSDoc, `h()` only. It is
split into native ES modules: `app.js` (state, WS, layout), `question.js` (AskUserQuestion
picker), `panels.js` (activity/tasks/system/session detail) and `dom.js` (helpers). Each module
is a fixed entry in the `apps/server/src/dashboard.ts` allowlist (no path parameters), and a
server test checks that every imported module is served. Look: monospace, dark, like the Claude
Code terminal (`❯` cursor, numbered options, a status line, a prompt box), with real buttons for
every keyboard action. Revisit (framework or build step, via a new ADR) only if one module passes
~600 lines or the module count passes ~8.

### ADR-022 Robot mascot: shared art in `assets/robot/`, served at the same path (2026-12-18)

Extends ADR-021. The dashboard and the K10 show an original robot head whose pixel face reflects
agent state (VOS-052). Art lives in `assets/robot/`: `build_robot.py` (Blender generation script,
the source; no `.blend` is committed), its renders (`<mood>.webp`, `head.webp` ~7 KB each) and
`head.json` (screen and lamp position in `head.webp`), and `faces.json` (16x10 pixel faces, the
single source for the moods). Allowlist rule: entries in `apps/server/src/dashboard.ts` are now
paths relative to the repo root, still fixed and parameter-free; only `faces.json`, `head.json`
(`application/json`) and `head.webp` (`image/webp`) are served, at `/assets/robot/…`. The
dashboard imports the JSON as native JSON modules (`with { type: 'json' }`) via a relative path
that resolves to the same file in the browser and in TypeScript, so there is no copy to drift.
The K10 cannot import it and holds a Python copy that a test compares. Moods are derived on each
client from data it already has; no server API change. Mood order (both clients): offline >
pending prompt/action (dashboard: thinking; K10: alert) > short reaction > approval or pending
action = alert > question or input = asking > error attention = sad > working = thinking > no
sessions = sleepy > review or all completed = happy > idle. The K10 draws the head with
`screen.draw_rect` (documented in the official examples; no image API is documented for
MicroPython) and falls back to an ASCII face.

### ADR-023 Open a session in a terminal window (2026-12-18)

Extends ADR-016/017; refines the AGENTS.md rule "never expose shell execution". The dashboard can
open an observed Claude Code or Codex session interactively in a new terminal window on the Mac
(VOS-054). It is a new execute capability, `agent.open_terminal {agent, sessionId}`, so it is
only proposed and runs after confirmation on a trusted surface (ADR-017); requested from the
dashboard (`POST /api/agents/:agent/sessions/:sessionId/terminal`). Everything is resolved at
proposal time: the session must exist; its working directory (driver memory, else the newest
event `cwd`, recorded since VOS-053) must be inside `VIBEOS_PROJECT_ROOTS` (ADR-016); the command
comes from the agent's driver (`resumeCommand(sessionId)`: `claude --resume <id>`, `codex resume
<id>`), never from request text; the session id must match `[\w.:-]{1,128}`. Execution (macOS
only) writes a 0700 `.command` script into a fresh private temp directory (`cd -- '<cwd>'` and
`exec` of the shell-quoted argv; it deletes itself, and the folder is removed after 60 s) and runs
`open <file>` via `execFile` (no shell), so the user's default terminal app starts it in their own
login shell, which does not inherit the server's environment (`open` also gets the env without
`VIBEOS_*`/`SLACK_*`). VibeOS sends nothing into the session; the user drives it in the window.
Not offered when the project roots are unset, the agent's driver is disabled, or off macOS.

### ADR-024 K10 as its own tier: a pocket controller, two keys, touch behind a combo (2026-12-18)

Extends ADR-022 (robot) and ADR-009 (polling). Tightens, does not loosen, ADR-015/017. Design of
VOS-055. Hardware facts and sources: `apps/k10/README.md` "API assumptions" (DFRobot
`K10_Micropython` v0.9.8 source + wiki/spec pages).

- **Place in the hierarchy.** The dashboard (ADR-021) stays the full debug and command surface.
  The K10 is a separate client tier: a glance-and-act controller carried in a pocket or on a
  carabiner. It **shows** the robot's mood and what it says, "who needs you" (pending actions,
  questions, attention), one session, connection state. It **controls**: confirm/cancel a pending
  execute action, answer a question from its options (ADR-015), dismiss attention, mute/focus, and
  push-to-talk voice. **Dashboard-only**: activity log, tasks/Slack triage, free-text or
  multi-option answers, proposing new agent work by hand, open-in-terminal (ADR-023).
- **Screens.** Home (robot + speech bubble, "needs you" rule, the highlighted item as a big card,
  the next rows below), Question and Send-answer, Confirm (execute action), Session, Voice
  (listening/thinking/speaking), System (info + Mute/Focus/Back). Offline is Home with the offline
  robot (A retries, B opens System).
- **Two keys everywhere.** Every screen ends in two soft keys that mirror the physical buttons: A
  (left) moves or leaves, B (right) picks; **only a hold of B sends** (confirm action, send answer,
  dismiss). The keys show their label, a hold progress bar and a pressed state. Chords: **A+B tap**
  = push-to-talk, **A+B hold 1 s** = touch lock on/off.
- **Touch: not on the stock board, so behind a flag and a combo.** The K10's spec lists a plain
  ILI9341 LCD and the firmware has no touch code. Touch is a capability (`config.TOUCH` +
  a user-supplied `touch_driver.read()`), off by default. Touch targets are only the two soft keys
  and the highlighted card, each mapped to a key action (`tap`/`hold`), so nothing is touch-only.
  Pocket safety: touch starts **locked**; the A+B hold unlocks it; it relocks after 20 s without a
  touch. Rules: targets ≥ 60×60 px, ≤ 3 per screen, ≥ 6 px from the edges, ≥ 4 px apart; a tap
  fires on release inside its target (≥ 40 ms), drifting > 10 px out drops it, a new touch within
  250 ms of the last is ignored; a touch hold must last 1.2 s (button hold: 0.8 s).
- **Safety.** Execute actions are confirmed only by a hold of B (button 0.8 s, touch 1.2 s), never
  a single press or tap. This **replaces "press A" from ADR-017** on the K10 (stricter: one
  consistent send gesture; A now cancels), and the voice gateway says "Hold B to confirm". A spoken
  "yes" never confirms; a voice turn can only open the Confirm screen; the A+B talk chord is ignored
  while a Confirm screen is up. Nothing is auto-approved. The summary now lists pending actions
  (`actions: [{id, preview, exp}]`, at most 3) so the K10 can confirm actions proposed anywhere, as
  ADR-017 already allowed for the device button.
- **Voice first, honestly.** The firmware's `asr`/TTS module is Chinese-only and undocumented, so
  voice is push-to-talk: `mic.recode_sys` records a WAV, the K10 streams it to the existing
  `POST /api/voice/audio` (Mac-side STT, ADR-020) and shows the reply in the robot's bubble. Opt-in
  (`config.VOICE`); unverified on hardware.
- **Rendering and smoothness budget.** `view.py` turns state into regions of draw ops; a painter
  repaints only regions whose ops changed (plus regions a text strip damaged) and calls
  `show_draw()` once per frame, never per op; no full clears except on screen change. Firmware
  constraint: `draw_text` clears a strip to the screen's right edge, so text never sits on a fill,
  and tests check no text strip hits an earlier region. Robot frames ≤ 4/s (blink, lamp, eye look),
  each redraws only the face or lamp region; hold progress 10 steps; polling stays 3 s; the loop
  sleeps 20 ms and rebuilds a frame only when something changed. Button callbacks only record
  edges (DFRobot FAQ: never draw in callbacks).
- **Visual language.** Dashboard palette, status glyphs as pixel icons (the K10 font lacks ✓ ✗ ❯),
  `.rule` lines, `.line.sel` as an outlined card, `.key` chips, the robot head with the shared
  `faces.json` moods and the dashboard's animations as discrete frames. The font is a proportional
  1-bit chip font (sizes 16 = 12 px glyphs, 24); widths are budgets and every string is clipped.

### ADR-025 Beacon is the default K10 client (2026-12-18)

Supersedes ADR-024's default layout and controls. The owner selected Beacon after the
side-by-side comparison. Keep the two source trees independent so the original client
and its fixtures remain available. Install and bundle from `apps/k10-alt/`. Prefer its
config and fall back to the original config on upgrade without rewriting it.

- Use the [Beacon I/O map](k10-alt-ui.md). Home shows one request or session below vibo.
  A advances or switches decisions, B opens or picks, and hold A exits without sending.
  Touch remains exclusive to the classic client.
- Retain ADR-015/017 safeguards. Every POST requires a fresh B hold of at least 0.8 seconds
  with visible progress, including cancel, terminal release and audio upload. A+B on Home
  records locally when enabled. Speech can open a review and cannot authorize an action.
- Keep the existing summary poll, question-detail read, POST routes and rendering limits.
  Run both clients' tests and use the same scenarios to compare their screens.

### ADR-026 Dictate a prompt to the session on the K10's Details screen (2026-12-19) — delivery superseded by ADR-027, gesture by ADR-030

Extends ADR-020 and supersedes ADR-025's "every POST requires a fresh B hold" **for this one
upload only**. The owner wants to prompt the session they are looking at by voice.

- **Gesture.** On a session's Details screen, with `VOICE = True`, holding A and B together for
  3 s records `PROMPT_SECONDS` (default 8) for that session. Both key bars show the hold. Letting
  go earlier does nothing, so a pocket squeeze cannot record. The 3 s chord is the consent to
  upload, so the clip uploads without a second hold. Home's A+B tap keeps the ADR-025 flow.
- **Endpoint.** `POST /api/voice/prompt/:sessionKey` (WAV, same limits and auth as
  `/api/voice/audio`): STT, then the transcript **as spoken** becomes a pending
  `agent.send_message` for that session. No intent parsing: a spoken "yes" or "stop" is prompt
  text, never a confirm or cancel. The reply is a `confirm_action`; the action still runs only
  after the K10 hold of B (ADR-017). The preview carries up to 300 characters of the prompt so
  the person confirms what is sent.
- **Busy sessions are refused** (`409`): starting, working, or waiting for approval or input.
  Claude Code has no API to type into an interactive window, so the driver resumes the session
  with a separate `claude -p --resume` run (ADR-016). That run must not race the user's own
  turn or dialog. The open window does not show the new turn live; tools that need approval are
  denied in that run.
- Unknown session `404`, no speech `422`, STT not configured `503`. Audio is never persisted.

### ADR-027 Deliver a confirmed message live into the open Claude Code window (2026-12-19)

Supersedes ADR-026's "the open window does not show the new turn live" for Claude Code. The owner
wants a dictated prompt to appear and run in the window they have open (desktop app or terminal).

- **Mechanism.** Claude Code (≥ 2.1.224) binds a per-session cross-session inbox, a Unix socket
  under `/tmp/cc-socks[-uid]/`, and exports its path to hooks as `CLAUDE_CODE_MESSAGING_SOCKET`.
  The observation hook now sends that one variable as the `x-claude-messaging-socket` header
  (`headers` + `allowedEnvVars`; nothing else is interpolated). A line
  `{"type":"user","message":{"role":"user","content":…}}` posted to the socket starts a turn in
  the open window. The frame is the example Claude Code embeds for a script posting to its own
  socket; it is not in the public docs. Verified with the desktop app's Claude Code 2.1.337.
- **Validation.** The header is external input: the server keeps it only if it matches
  `/tmp/cc-socks[-N]/<digits>.sock`, is a socket (not a symlink) and is owned by the server's
  user. The hook still always answers an empty `204`.
- **Routing.** The driver keeps the latest socket per session from its hooks. It ignores sockets
  reported while VibeOS itself runs that session (those belong to the `claude -p` process), hands
  a path to the newest session that reports it (reused process ids), and drops it on a
  `SessionEnd` from the process that owns it.
- **Delivery.** `agent.send_message` is unchanged up to confirmation (ADR-017: proposed, confirmed
  by the K10 B hold or the dashboard; busy sessions still `409`). On run, the driver posts to the
  socket; on any failure it forgets the socket and falls back to `claude -p --resume` (ADR-016).
  The action result carries `live: true` when delivered to the window.
- **What Claude sees.** Claude Code labels the message as coming from another session, not typed
  by the user, so the text starts with "Prompt from the user via VibeOS". The window's own
  permission prompts apply (unlike `-p`, which denies). A session that bypasses permissions holds
  such messages for approval; VibeOS never allows bypass mode anyway.
- **Decisions go back to the K10.** A message labeled as another session cannot approve anything,
  so a dictated "yes" would only loop. When a delivered prompt needs the user's decision, Claude
  asks with `AskUserQuestion` (AGENTS.md), which the K10 answers under ADR-015. The hook strips
  the VibeOS label so the session's task shows the words as spoken.
- **Cost.** Needs `pnpm hooks:install` again for the header, and sessions started after it. If
  a Claude Code update changes the frame, delivery falls back to `-p` without breaking.

### ADR-028 Show Claude usage limits on the K10 (2026-12-19) — polling superseded by ADR-029

The owner wants Claude's 5-hour and weekly usage on the K10 Home screen.

- **Sources.** Limits are per account, so any session's reading is valid. (1) The status line
  input carries the documented `rate_limits.{five_hour,seven_day}.{used_percentage,resets_at}`
  (Pro/Max subscribers, after the first response). `pnpm hooks:install` adds a status line that
  pipes it with `curl` to `POST /hooks/claude-code/status` and prints the server's reply
  (`5h 48% · 7d 31%`). It never replaces a status line the user made, and `hooks:uninstall`
  removes only ours. (2) The driver reads the undocumented stream-json `rate_limit_event` of runs
  VibeOS starts. No polling: a probe would spend the user's limit and run an agent unasked.
- **Privacy.** The status line input also holds cwd, transcript path and costs. The endpoint is
  loopback-only, keeps only `rate_limits`, never captures the body, and keeps the latest reading
  in memory. The K10 gets `lim: {h5, h5r, d7, d7r}` (percent, seconds to reset) or `null`.
- **Freshness.** A window is dropped once it resets, and every window after 6 hours without a
  reading. The desktop app's Code tab may not run status lines; there the numbers update only
  from terminal sessions and VibeOS runs.
- **K10.** Home draws two rect-only bars in the empty strips beside vibo (text there would clear
  the robot, see the K10 skill), 5h left and 7d right, mint < 70% ≤ gold < 90% ≤ rose. Their
  labels and percentages sit at the ends of vibo's speech line. System lists both with time to
  reset. Without a reading Home looks as before.

### ADR-029 Probe Claude usage limits while the K10 is watching (2026-12-19)

Supersedes ADR-028's "No polling". The desktop app's Code tab does not run status lines, so
without a probe the K10 shows limits only after terminal sessions or VibeOS runs. The owner asked
for a periodic probe.

- **The call.** `ClaudeCodeDriver.probeLimits()`: `claude -p --model haiku --setting-sources ''
--strict-mcp-config --tools '' --system-prompt 'Reply with one word.' --no-session-persistence
--max-turns 1 --output-format stream-json`, prompt `ok` on stdin, in the empty `data/probe`
  folder, env without `VIBEOS_*`/`SLACK_*`, killed after 60 s. No tools, no settings (no hooks,
  so no VibeOS session; no MCP; no status line), nothing in session history. Measured cost: about
  160 input and 120 output Haiku tokens, ~2 s. It reads the `rate_limit_event` (`unifiedWindows`
  needs a newer Claude Code than 2.1.170; 2.1.337 verified), otherwise it reports nothing.
- **Not an agent run.** It has no tools and a fixed prompt, so it does not do work in a project:
  the `VIBEOS_PROJECT_ROOTS` rule (ADR-016) is about agents that act on files, and it is not
  proposed or confirmed (ADR-017) because it changes nothing.
- **When.** Checked every minute; runs only if a K10 (a request with `X-Device-Id`) polled in the
  last 5 minutes, no reading arrived within `VIBEOS_LIMITS_PROBE_MINUTES` (default 15; 0 = off),
  none ran within that interval (even a failed one), and none is running.

### ADR-030 Hold-to-talk feedback for dictated prompts (2026-12-19) — superseded by ADR-033, ADR-037 and ADR-043

Supersedes ADR-026's 3 s gesture. On hardware the owner held A+B and saw nothing: the only
feedback was a 5 px bar on the bottom edge while the key labels kept saying Back/Dismiss.

- **Hold.** The moment both keys are down where they record (Details, or the confirm screen of a
  dictated prompt), the whole screen becomes "Keep holding / Then say your prompt for <project>",
  a large 10-step bar and "Let go of a key to cancel"; all three LEDs turn blue. The hold is
  1.5 s, counted from the moment the second key goes down, in real time (a slow redraw adds at
  most one step). Letting go earlier still records nothing.
- **Record.** "Speak now / Say your prompt for <project>"; the LEDs turn red before the blocking
  recording starts, and return to normal afterwards. The details title reads "HOLD A+B TO TALK".
- **Send.** The confirm screen is titled "Send prompt?" with "For <project> / Ns left" and shows
  only the spoken text. Keys read "Switch" and "Hold Send"/"Hold Discard"; the POSTs are the
  existing confirm and cancel, after the 0.8 s B hold (ADR-017 unchanged). Holding A+B there
  records again: the K10 first cancels the older pending prompt (a failed cancel lets it
  expire), then records. After sending, Home says "Sent to <project>." with that session selected.
- **Why 1.5 s is still safe.** Recording only uploads audio; nothing reaches the agent until the
  separate confirm hold. A pocket squeeze would need both keys held for 1.5 s.

### ADR-031 Beacon Home drops its key legends (2026-12-19) — other screens: ADR-032

Narrows ADR-024's "two keys everywhere" on Beacon's Home only, at the owner's request: on Home A
always moves to the next item and B always opens it, so the "A Next / B Details" legends and
their bars cost 38 px for nothing the owner does not already know.

- **Home.** No legends. The card (track, tag and count, title, up to three rows of task and
  activity, then `agent / ago / ran / events`) runs down to the hold strip, which stays: a hold of
  A still shows its 10-step bar. Offline, where the keys mean Retry and System, the card says so.
- **Every other screen keeps its legends**, above all those with a send hold (Confirm, Send
  answer, Release, Dismiss, Upload). Nothing about holds, chords or what sends changes.
- **No motion.** Moving to another item (A, wrapping round, or a shake) changes the card in
  one redraw of its band. A slide and fade was tried and removed at the owner's request.

### ADR-032 Beacon drops the key legends on every screen (2026-12-19)

Supersedes ADR-024's "every screen ends in two soft keys" for Beacon and extends ADR-031 from Home
to every screen, at the owner's request. The legend row (A/B labels and their bars, y 272–310)
is gone everywhere; ADR-024 stays as it is for the classic client.

- **Content runs to the hold strip.** Every screen's band ends at y 310. The 10-step hold strip
  stays on every screen, so a hold still shows its progress.
- **The screen says what the keys do.** The last rows are a note (y 272) and a key line (y 290)
  in plain words, e.g. "A next / B picks / hold A leaves", "A or B goes back to vibo".
- **Every send hold is spelled out.** Where a B hold sends, the key line says "Hold B to ..." and
  what it sends, in the hold colour: run this action, cancel the request, send the prompt, discard
  the prompt, send these answers, hand it back (to the terminal), dismiss, upload the clip. It is
  drawn only when a hold of B really sends (`Nav.hold_label()`); while a long text is still being
  read the line says "B reads on" instead. A test checks this on every preview screen.
- **Non-obvious A is said too.** Confirm always shows "A switches to <the other choice>"; a
  dictated prompt adds "Hold A+B to record again"; Upload says "A deletes the clip"; Terminal
  says "A leaves, nothing is sent"; Answer review says "A edits the last answer".
- **The room goes to content.** Details: the agent line becomes Home's
  `agent / ago / ran / events`, and task and reply share six rows (the reply first, the task 1–2).
  Question text is read 11 rows a page (was 9). Terminal text gets 5 rows, the voice reply 5.
- **Unchanged:** which keys and holds do what, the 0.8 s B hold for every POST, hold A leaves,
  A+B gestures (ADR-030), no motion (ADR-031). Only the drawing changed.

### ADR-033 Push-to-talk: record only while A and B are held (2026-12-19) — recorder and Details superseded by ADR-043

Supersedes the fixed recording length of ADR-026/ADR-030 (`PROMPT_SECONDS`) and the Home
"A+B tap" of ADR-025 (`VOICE_SECONDS`). On hardware the owner found 8 s of fixed recording wrong:
a recording should last exactly as long as both keys are held.

- **Firmware.** `mic.recode_sys(name, time)` in DFRobot's `k10_base` (0.9.8, commit linked in
  `apps/k10-alt/README.md`) is a Python loop, not a native call: `Mic.reinit()` opens I2S 0
  (16 kHz, 16-bit mono, 20 000-byte ring), `i2s.readinto()` fills 1 KB (32 ms) per pass, and
  `write_wav_header()` fixes the sizes at the end. `main.py` runs the same loop and checks
  `button.status()` (a direct pin read, works while the loop blocks) before every 1 KB read, so
  recording stops within one 32 ms chunk of letting go of A or B. If the installed firmware lacks
  those members, it falls back to the old fixed-length `recode_sys`.
- **Details (dictated prompt).** Unchanged 1.5 s "Keep holding" hold (pocket guard), then
  "Speak now"; recording runs while both keys stay down and stops on the first release.
- **Home (local command).** Recording starts the moment both keys are down (no tap) and stops on
  release. The review stays: A deletes the clip, the 0.8 s B hold uploads it.
- **Limits.** A clip under 0.6 s (`ui.MIN_CLIP_MS`) is discarded, never uploaded, and Home says
  "Too short. Hold A+B while you speak." `RECORD_MAX_SECONDS` (default 30, about 960 KB) caps a
  stuck key; the server's 2 MiB upload cap is about 65 s.
- **No redraw while recording.** The "Speak now" screen and red LEDs are drawn once before the
  loop; a flush inside it would pause the I2S reads.
- **Unchanged.** Recording only uploads audio. Nothing reaches the agent until the separate
  confirm hold of B (ADR-017/030); after the recording all queued edges are dropped, so a key
  still held does not count as that hold.

### ADR-034 The K10 lists only relevant sessions (2026-12-19)

The owner saw "7 sessions" on Home when only one or two mattered. Live data on 2026-12-19: of 11
listed sessions, 1 needed the owner and 1 was working; 6 were finished and already reviewed (idle
1–120 min) and 3 were hand-made test sessions (silent 92–108 min, one stuck in `working`). They
stayed because a session was listed until 2 h without events (`STALE_AFTER_MS`). VibeOS's own
calls are not the cause: the ADR-029 limits probe runs without settings, so it fires no hooks.

- **Rule (server side, `isRelevant()` in `packages/core/src/summary.ts`).** Always listed: a
  session with attention, or with an open question (ADR-015) even after its attention was
  dismissed. Otherwise an ended session is hidden; a running one (`starting`, `working`) stays
  until 30 min without events (`SILENT_WORK_VISIBLE_MS`); any other until 15 min
  (`QUIET_VISIBLE_MS`). The two windows were the owner's choice.
- **Order.** Attention queue, then open-question sessions, then the rest by last activity.
- **Counts follow the list.** `active`, `attention` and `indicator` in `/api/device/summary` are
  computed from the listed sessions, so a stuck session no longer keeps the LEDs on "working".
  Pending actions are listed separately and are not filtered.
- **Dashboard unchanged.** It is the debug UI and keeps every session and the 2 h `isActive`
  rule; voice answers still look at all sessions.
- **No device change.** The K10 already counts `len(sessions)` on Home.

### ADR-035 Home brings what needs the user to the front (2026-12-19)

The owner's main ask for the K10: when an agent finishes or asks for something, Home should
already show that session, without pressing A. Before this, a poll kept the selected card by
identity and only chimed (optional) for urgent items; the new item waited somewhere in the track.

- **What comes forward.** Anything that newly needs the user: a pending action, an open question,
  and session attention of every kind (`approval`, `input`, `error` and `review`). Reviews (a
  finished turn) count too, always, also with Focus on: the owner's choice ("yes always"). Focus
  still only dims the review lights; Mute still only silences the chime.
- **What is new.** `ui.needs()` gives each need an identity: action id, question id, or session
  key plus attention kind. One not in the previous poll is an arrival, so a turn that finishes
  after an approval is new, the same review on the next poll is not. The first poll and the poll
  after reconnecting count nothing (Home starts at the most urgent card anyway).
- **Several at once.** The arrival earliest in track order wins (actions, questions, then
  sessions with attention). A later, more urgent arrival replaces a waiting one.
- **When it may move.** `Nav.forward()` runs from `Nav.tick()` and selects the card only when:
  the screen is Home; no key is down and no edge is queued (`main.py` passes `held`); 8 s
  (`ui.QUIET_MS`) have passed since the user's last A on Home; no notice ("Sent to web.") is
  showing; and the card on screen is not itself a need that comes earlier in the track. Until
  then the arrival waits; it is dropped if it is resolved elsewhere first.
- **Inside a flow.** Details, Question, Confirm, Voice and System never change. Back on Home, the
  waiting arrival comes forward at once (or after a notice ends).
- **Visible.** The speech line says why for 3 s: "web finished.", "web needs you.", "api asks
  you." or "A request needs you."
- **Safety unchanged (ADR-017/024).** It only changes which Home card is selected. It never opens,
  answers, dismisses or sends; opening still takes B, sending still the confirm hold of B.

### ADR-036 Claude's suggested next prompt on the K10 (2026-12-19)

The owner wants the greyed-out prompt Claude Code suggests (accepted with Tab) on the K10, ready
to send to that session. **Claude Code does not give VibeOS that suggestion** (checked
2026-12-19, CLI 2.1.170 and the desktop app's 2.1.337). The captured hook payloads have no such
field (Stop has only `last_assistant_message`), and neither does the status line input. The
suggestion is generated with `skipTranscript`, so it never reaches the transcript JSONL. Only
`claude -p --output-format stream-json --prompt-suggestions` and the Agent SDK
(`promptSuggestions`) emit a `prompt_suggestion` message, and that covers only sessions VibeOS
starts. Sources: code.claude.com/docs/en/hooks, /statusline, /interactive-mode
("Prompt suggestions"), /agent-sdk/typescript.

- **Source: Claude writes its own `Next:` line (owner's choice).** `pnpm hooks:install
--next-prompt` (opt-in) adds a SessionStart `command` hook that `echo`es a fixed instruction
  (`NEXT_PROMPT_TEXT`; nothing is interpolated). Claude Code adds its stdout to the context at
  startup, resume, clear and compact. The instruction asks Claude to end a reply with one line
  `Next: <prompt>` when there is a clear next step. The handler is marked `# vibeos-next-prompt`,
  so install and uninstall touch only it. The cost: that line is visible in every reply. This is
  not Claude Code's Tab suggestion and can differ from it. Rejected options: a model call per turn
  from VibeOS (tokens, a process, a new path), and suggestions for VibeOS-started sessions only.
- **Parsing.** The Stop mapping (`splitNextPrompt()`) takes only the reply's last non-empty line,
  matches `Next:` (case and bold/code marks ignored), and keeps it as `payload.next` on
  `turn.completed`: redacted, ≤ 200 characters. The rest of the reply stays the summary. The
  event types are unchanged; `next` is a new payload convention.
- **State.** `Session.suggestion` is set by `turn.completed` and cleared by every other event
  except `notification` and `status.changed`, so a new prompt, a tool call or the session ending
  removes it. `/api/device/summary` adds `nx` (≤ 160 characters) only when there is one.
- **Sending reuses the dictated-prompt path (ADR-026/027).** `POST /api/next-prompt/:sessionKey`
  (local or token, same-origin, no body read) proposes `agent.send_message` with the server's own
  copy of the suggestion. The device never sends the text. It answers 404 for an unknown session,
  409 for a busy one or when no suggestion is left. The reply is the same `confirm_action` as a
  dictation, and the prompt is delivered live into the open window after confirmation.
- **Gesture (owner's choice): tap B, then hold B.** Details shows `Next: …` (one row) and "Tap B
  to read and send it" above the key line; the reply keeps four rows. A tap of B, which only went
  Home before, asks the server for the proposal and opens the "Send prompt?" confirm with the
  whole text. Only its 0.8 s B hold sends (ADR-017/024 unchanged). Hold B still dismisses, A
  still goes back, an open question still takes the tap, and a busy session is refused on the
  device and the server. A one-step long hold was offered and not chosen, so no hold rule changes.
- **Not verified live:** whether Claude follows the instruction reliably in interactive sessions,
  and the screen on K10 hardware.

### ADR-037 Recording is a panel over the screen you were on (2026-12-19) — superseded by ADR-043

Supersedes the full "Speak now" / "Writing it down" / "Thinking" screens of ADR-030/033 and
their bar animation. The owner found the bars noisy and wanted a plain "recording" overlay.

- **Panel.** While the microphone records or the server transcribes, the lower part of the
  screen the recording started from is replaced by one outlined panel (y 166–310 on Home, which
  keeps vibo and the speech line; y 146–310 on Details, which keeps the project, meta, status and
  the first reply row, ADR-038 order). It reads "Recording" with a red dot, "Prompt for <project>" (or "Command for
  vibo"), "Up to `RECORD_MAX_SECONDS` s." and "Let go of A or B to stop"; then "Transcribing"
  (prompt) or "Thinking" (Home command) in blue. The top bar reads `TALK / <project>` or
  `VOICE / vibo`. If the session is no longer selected, the panel covers Home.
- **Still drawn once.** ADR-033's "no redraw while recording" holds: the panel is painted before
  the I2S loop starts, so it shows the cap, not a running count or a blinking dot. A live counter
  would need a flush inside that loop (20 000-byte ring, about 0.6 s of audio) and a hardware
  check first.
- **Unchanged.** The 1.5 s "Keep holding" screen, the LEDs (blue, then red), what is uploaded,
  the "Send prompt?" confirm and its fresh 0.8 s B hold, and the Home command's upload review.

### ADR-038 Beacon Details has a visible action bar (2026-12-19) — Talk gesture superseded by ADR-043

Supersedes the Details keys in ADR-024 and ADR-036 for Beacon. Previously, a B tap could
open a question, propose a prompt or leave, while a B hold could dismiss attention on the
same screen. Showing the available actions makes the effect of the next press visible.

- On entry, select the first available button in this order. **Answer** needs an open
  question, **Send suggestion** needs `nx`, **Dismiss** needs attention, **Talk** needs voice
  enabled, and **Back** is always present. A cycles and wraps. Hold A leaves immediately.
  A poll keeps the selected action by name or selects Back if that action disappeared.
  Auto-focus stays on Home (ADR-035).
- Tap B on Answer to load the question, on Back to return Home, or on Send suggestion
  to request the existing server proposal. The preview gets two lines under “Claude
  suggests”. Review the full server text on “Send prompt?” before a fresh 0.8 s B hold
  sends it. Busy sessions show a muted suggestion marked “busy” and refuse the request.
  The source, proposal and delivery rules of ADR-036 are unchanged.
- Tapping B on Dismiss or Talk shows the required hold for three seconds without acting.
  Holding B on Talk records (ADR-041).
  Only a B hold on the selected Dismiss clears
  attention. It grants no permission and leaves any open question available. A+B held for
  1.5 s still starts dictation from anywhere on Details when enabled (ADR-030/033).
  Answer review and dictated prompts still require their own confirm hold (ADR-015/017).
- Buttons name actions. The selected outline is thicker, and the hint names the gesture.
  No key legends or transitions return (ADR-031/032). Changing the selection redraws
  only the action bar. The classic client keeps its controls.

### ADR-039 “Yes commit” proposes a message to the selected session (2026-12-19)

Extends ADR-020 and supersedes ADR-026's verbatim dictation rule for this one phrase.
“Yes commit” (including “Yes, commit.”) means “Commit the changes”. It never confirms a
pending action. Beacon captures the Home session key when recording starts and includes it
with the reviewed audio upload. Details already names the session. A missing or busy target
cannot fall back to a different session. Other Details dictation stays verbatim.

Use the existing pending `agent.send_message` and show its destination and instruction.
The K10 requires a fresh hold of B after review (ADR-017/024). No Git or shell command is
executed by the voice handler.

### ADR-040 Answer Claude Code permission prompts from the K10 and dashboard (2026-12-19)

Supersedes the "questions, not permissions" scope of ADR-015, the ADR-016 note that Claude
cannot answer approvals, and the AGENTS.md rule that only `/ask` may return a body. Extends the
ADR-038 action bar. Research and live checks: `docs/integrations/claude-code.md` "Answering
permission prompts".

- **Scope.** Claude Code `PermissionRequest` only (the tool dialog in the user's own session).
  `AskUserQuestion` stays on ADR-015 and `ExitPlanMode` (plan approval changes the mode) stays
  terminal-only. Both get `204` at once. Codex approvals are unchanged (ADR-014/017). Opt-in:
  only `pnpm hooks:install --approvals` adds the hook, a `PermissionRequest` group with no
  matcher → `POST /hooks/claude-code/permission`, `timeout: 600`.
- **Why it is safe to hold.** Checked live with Claude Code 2.1.170 in an interactive terminal:
  while the hook is held, the terminal shows its normal dialog and the user can answer there.
  Whichever answer comes first applies. A hook decision after a terminal answer is ignored. A
  terminal "No" closes the hook connection, and a terminal "Yes" leaves it open until the hook
  ends. The server therefore also releases the request when the observation hook reports that
  call's `PostToolUse`/`PostToolUseFailure`, or `Stop`/`StopFailure`/`UserPromptSubmit`/
  `SessionEnd` for that session.
- **Flow.** The server holds the request for at most `VIBEOS_APPROVAL_WINDOW_SECONDS` (default
  300, max 580, 0 = never hold). It offers the request in memory only, on the dashboard and in
  the K10 summary (`pa` id, `pe` seconds left). K10: Details shows **Allow** and **Deny** for
  `att == "approval"` when `pa` is set, otherwise still "Approve only in terminal". Tap B opens
  a confirm screen with the tool and its full call. Tap B reads on page by page. Only a fresh
  B hold (≥ 0.8 s) on the last page sends. A or hold A leaves without sending. Dashboard: an
  explicit Allow or Deny click per request.
- **What is sent.** Allow: `{decision: {behavior: "allow"}}`. Deny: `{decision: {behavior:
"deny", message: "Denied by the user in VibeOS"}}`. Never `updatedInput`,
  `updatedPermissions` (no "always allow", no rules, no `setMode`), or `interrupt`.
  `permission_suggestions` are ignored. Never `bypassPermissions`.
- **The call shown is the call allowed.** The device and dashboard show the server's own text of
  the call (Bash: the command, not Claude's description; Write/Edit: path and content; other
  tools: their input as JSON), with `NAME=value` secrets masked. A call longer than 1000
  characters can only be denied from VibeOS. The server refuses to allow it, and the terminal
  remains the place to allow it.
- **Timeout and fallback.** Window expiry, the hook connection closing, server shutdown, a
  server error, or an unparseable payload → `204` = no decision. The terminal dialog was already
  up and stays the place to answer. Nothing is ever allowed or denied automatically.
- **Who decides.** Only a person on a trusted surface: a K10 hold (bearer token) or a dashboard
  click (loopback). The surface is derived from the connection, never the body. Voice, polls,
  `GET`s, auto-focus and Home never decide. There is no voice intent for it, and the
  decide route is not reachable from the voice gateway. The first decision wins. An identical
  resend is a no-op, and a different or late one gets `409`.
- **Audit.** Each decision ingests a `notification` event `permission.decided` ("Allowed from
  k10: Bash: sed -n …") with the decision, the surface and a redacted one-line preview ≤ 160
  characters. The full call is not stored.
- **Residual risk.** The trust boundary stays the Mac user account (ARCHITECTURE "Security
  model"). A process that can make loopback requests without a prompt, including an agent,
  could call the decide route the way it could already confirm ADR-017 actions. Claude's own
  permission rules still apply to such a request.

### ADR-041 Holding B on Talk records a prompt (2026-12-19) — superseded by ADR-043

Amends ADR-033 and ADR-038 for Beacon's session Details. The owner pressed B on the selected
**Talk** button and nothing recorded: B there only showed the A+B hint, so the button looked
like an action that did nothing.

- With **Talk** selected on Details (voice on, session not busy), holding B alone for 1.5 s
  starts the same recording as the A+B hold: the "Keep holding" screen and blue LEDs while it
  counts, then the recording panel (ADR-037) and red LEDs. It records while B stays down, up to
  `RECORD_MAX_SECONDS`, and stops when B is let go.
- A recording started by A+B still stops when either key is let go (ADR-033 unchanged). The A+B
  hold keeps working from any button on Details, and from the confirm screen.
- A B hold on any other button, or with voice off, never records. A busy session is refused as
  with A+B. Tapping B on Talk shows "Hold B to talk"; the key line says the same.
- Recording is not sending: the transcript goes to "Send prompt?", and only a fresh 0.8 s B
  hold there sends it (ADR-017/024). Why a single key is acceptable here: ADR-033 required both
  keys so a pocket squeeze never records. On Talk, the button has to be selected first and B
  held for 1.5 s, so it is still a deliberate gesture.

### ADR-042 Answer AskUserQuestion from a PermissionRequest hook so the dialog stays usable (2026-12-19)

Supersedes ADR-015's hook event and its "known cost". The owner could not answer a question in
the Claude desktop app while the K10 offered it: the card was greyed out until the K10 answered
or the window expired. Cause: the answer hook was a `PreToolUse` hook, and Claude Code shows the
question (the tool) only after every `PreToolUse` hook has returned.

- **Event.** `pnpm hooks:install --answers` adds `PermissionRequest` with `matcher:
"AskUserQuestion"` → `/hooks/claude-code/ask` (timeout 300 s) instead of `PreToolUse`. A
  `PermissionRequest` is held while Claude's own dialog stays answerable (ADR-040, verified in a
  terminal with 2.1.170). The desktop app fires it for `AskUserQuestion` (captured payload:
  `fixtures/ask-user-question.permission-request.desktop.json`).
- **Answer body.** `decision {behavior: "allow", updatedInput: {…original input, answers}}`, the
  documented form for `AskUserQuestion` ("needs `updatedInput`"). Never `updatedPermissions`,
  rules, modes or `interrupt`. Everything else in ADR-015 is unchanged: only a person's answer on
  the K10 or dashboard, the same window (`VIBEOS_ANSWER_WINDOW_SECONDS`), no default answer, `204`
  for every other outcome.
- **Whichever answers first.** An answer in Claude's dialog runs the tool; its `PostToolUse` (or
  `PostToolUseFailure`) for `AskUserQuestion`, or the turn ending, releases the K10/dashboard copy
  (`settledQuestion`), and a late device answer gets `409`. A dialog answer carries `answers` in
  `tool_input`, so the session is matched, not the input.
- **Older installs.** A `PreToolUse` reaching `/ask` is ingested and answered `204` at once,
  never held, so it no longer greys out the dialog; the K10 can answer again after re-running
  `pnpm hooks:install --answers`. `/hooks/claude-code/permission` still answers `204` at once for
  `AskUserQuestion`, so the two hooks never hold the same question twice.
- **Attention.** The observation hook maps `PermissionRequest(AskUserQuestion)` to
  `input.requested` like its `PreToolUse`, so a question shows as a question, not an approval.
- **Verified live 2026-12-19** (desktop app, after `hooks:install --answers`): while the server
  held the question, the desktop card was answerable; a click there released the device copy,
  and a K10 answer (B hold) reached Claude as the user's answer.

### ADR-043 Talk records into RAM and uploads on release (2026-12-19)

Supersedes ADR-030 (the 1.5 s "Keep holding" screen, A+B dictation on Details and re-recording
from the confirm), ADR-037 (the recording panel), ADR-041 (the 1.5 s B hold on Talk) and the
recorder of ADR-033 (the per-chunk flash write and "no redraw while recording"). ADR-033's Home
push-to-talk gesture stays. The owner held B on Talk, saw the recording panel, let go and nothing
happened: no prompt, no error.

- **Cause (measured on the K10, 0.9.8).** `main.record()` wrote each 32 ms I2S chunk to the
  littlefs flash. Holding for 12 s kept only 10.56 s of audio (write stalls overflow the
  20 000-byte I2S ring), which whisper heard as "(speaking in foreign language)". After release,
  `seek(0)` plus the header rewrite made littlefs copy the whole file: 10 s of blocking for that
  clip while the panel still said "Let go to stop". A 30 s clip (960 KB) does not fit in the ~900 KB
  free. Upload, server and STT were fine: the same device's upload returned 200 in 1.4 s.
- **Recorder.** One buffer of `RECORD_MAX_SECONDS` × 32 000 bytes is allocated at boot when voice
  is on (heap ~7.7 MB free; zero-filling 960 KB takes ~0.2 s). `mic.reinit(bits=16,
sample_rate=16000, channels=1)`; the first 32 ms read (the start-up click) is dropped; then 1 KB
  `readinto` slices of that buffer until the key is let go or the buffer is full. Nothing touches
  flash. The upload (`vibeos_client.post_pcm`) builds the 44-byte WAV header from the same
  constants, so header and samples cannot disagree. Measured: 6 s held → 6.02 s of audio without
  redraws; with the once-a-second clock redraw ~1% shorter (65 ms per redraw, far under the ring).
  Tones at 500/1000/2000 Hz recorded at those pitches. `mic.recode_sys` is no longer a fallback
  (`VOICE_SECONDS`/`PROMPT_SECONDS` removed from the config).
- **Gesture.** On Details with **Talk** selected (voice on, online, session not busy), the usual
  0.8 s B hold with the hold strip starts recording; the key line says "Hold B to talk". It
  records while B stays down. A+B on Details and on the confirm no longer record. A busy session
  shows "Session busy / A next" and the hold does nothing.
- **Screens.** One `voice` screen for every stage under the `TALK / <project>` top bar and vibo:
  "Listening" with a red dot, "Prompt for <project>", a running clock "0:04 of 0:30" in its own
  band (the only part redrawn while recording), "Let go of B to stop", "Nothing is sent yet."
  LEDs red. After release: "Writing it down" with the clip length, then "Send prompt?". Any
  failure (too short, 409 busy, 422 no speech, HTTP or network error, microphone error) shows
  "Not sent" and the reason until A or B, which returns to that session's Details with Talk
  selected. Discarding the prompt on "Send prompt?" also returns there ("Discarded.").
- **Unchanged safety.** Letting go uploads the clip for transcription only; the transcript goes to
  "Send prompt?" and only a fresh 0.8 s B hold there sends it (ADR-017/024/026). A spoken "yes"
  never confirms. Home commands keep A+B push-to-talk with the upload review (hold B), now on the
  same RAM recorder and screens.
- **Verified 2026-12-19** on the owner's K10: a dictated prompt to an idle session showed the
  spoken words on "Send prompt?" and a B hold sent it. The uploaded clip, copied from the K10's
  RAM: 8.256 s, header 1 ch / 16 kHz / 16-bit with `data` equal to the 264 192 PCM bytes, speech
  rms 700–1700 over a noise floor of ~50.

### ADR-044 Tell every Claude session what a K10 prompt is (2026-12-19)

Amends ADR-027's "What Claude sees". Claude Code labels every inbox message as coming from
another session, and VibeOS cannot change that label. Only this repo's `AGENTS.md` explained the
"Prompt from the user via VibeOS" prefix, so a session elsewhere, or one that skipped
`AGENTS.md`, refused the owner's spoken prompts as peer requests, including its own suggested
replies sent from the K10.

- `installHooks` always adds a SessionStart `command` hook,
  `echo '<K10_PROMPT_TEXT>' # vibeos-k10-prompts`, next to the observation hooks. Its fixed
  text says such a message was spoken on the K10 and confirmed with a button hold, so Claude acts
  on it as the user's request without asking them to retype it.
- It grants nothing. The same text says the message approves nothing by itself: decisions go
  through `AskUserQuestion`, answered on the K10 (ADR-015/042), and permission prompts through
  the K10 confirm screens (ADR-040). Any process able to write to the inbox could use the same
  prefix, which is why the instruction stops at requests.
- Not considered: making the message look typed (keystroke injection into the window). That
  would get around Claude Code's provenance label, which is a safety boundary VibeOS does not own.
- Sessions pick it up at their next start, resume, clear or compact after `pnpm hooks:install`.

### ADR-045 Decisions never go in the `Next:` line (2026-12-19)

Amends ADR-036. A reply ended with `Next: Push it`. The K10 offered it as Send suggestion, the
owner held B, and it arrived as an inbox message (ADR-027), which cannot approve a push
(ADR-044). Claude then asked again with `AskUserQuestion`, so the owner had to answer the same
decision twice. The desktop app's own next-step buttons reach no hook, so the K10 cannot press them.

- `NEXT_PROMPT_TEXT` now says: never put a decision (push, publish, delete, send, merge,
  approve) in the `Next:` line. Ask a pending decision with `AskUserQuestion` before the turn
  ends; the K10 answers that dialog directly (ADR-015/042), with one B hold.
- `Next:` stays for ordinary follow-up requests ("Run the tests", "Show me the diff").
