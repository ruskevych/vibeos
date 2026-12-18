# Codex integration

Verified 2026-12-18 with **Codex CLI 0.179.0** (`npm i @openai/codex`, installed in a scratch
dir, not globally): `codex app-server generate-ts` / `generate-json-schema`, plus a live
app-server run in an isolated `CODEX_HOME` **without authentication** (model calls fail with 401,
everything else works). Docs: learn.chatgpt.com/docs/app-server, …/docs/hooks.

## Observation strategy (ADR-014)

| Channel                                                                    | Covers                                                                        | Status                                                                                            |
| -------------------------------------------------------------------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| **Codex hooks** (`~/.codex/hooks.json`, `command` handlers, `async: true`) | The user's own interactive Codex sessions (CLI, desktop app)                  | Chosen as primary. Config + payload **docs-verified only** (VOS-013)                              |
| **app-server client** (stdio JSON-RPC)                                     | Threads VibeOS itself runs/resumes; `thread/list` discovery of stored threads | Protocol **verified live**; driver built against the generated schema, **not run live** (VOS-043) |

Why: app-server streams events only for threads loaded in _that_ process (`thread/loaded/list`
is per-process; no subscribe-to-foreign-thread method exists in the generated `ClientRequest`
list). Hooks fire inside whatever Codex process the user runs, like Claude Code hooks.

## app-server: verified facts

- Transport: `codex app-server` = stdio JSONL (`--listen ws://|unix://` also exist). Handshake
  `initialize {clientInfo:{name,title,version}, capabilities?}` → result `{userAgent, codexHome,
platformFamily, platformOs}`; then `initialized` notification. Notifications carry `emittedAtMs`.
- Live sequence for one turn (fixture `packages/integrations/codex/fixtures/app-server-failed-turn.json`):
  `thread/started` → `thread/status/changed {active, activeFlags: []}` → `turn/started` →
  `item/started|completed (userMessage)` → `error {willRetry: true}` ×N →
  `thread/status/changed {systemError}` → `turn/completed {status: "failed", error}`.
- `Thread` has `id`, `sessionId`, `cwd`, `preview`, `source` (e.g. `"vscode"` for app-server
  threads), `status`, `parentThreadId` (subagents), `path` (rollout file).
- `ThreadStatus`: `notLoaded | idle | systemError | active{activeFlags: waitingOnApproval|waitingOnUserInput}`.
- `TurnStatus`: `completed | interrupted | failed | inProgress`. Item notifications carry
  `threadId` and `turnId`.
- Server requests (from generated types; not seen live): `item/commandExecution/requestApproval`,
  `item/fileChange/requestApproval`, `item/permissions/requestApproval`,
  `item/tool/requestUserInput` (experimental), `mcpServer/elicitation/request`, `item/tool/call`,
  plus legacy `applyPatchApproval` / `execCommandApproval`. `serverRequest/resolved` notification.
- Hooks configured in `CODEX_HOME/hooks.json` are **loaded** by app-server (it warns about timeout
  clamping), but in our unauthenticated runs **no hook fired** (not even UserPromptSubmit), sync or
  async, with `--dangerously-bypass-hook-trust` (scratch home only). Unknown whether hooks run in
  app-server threads at all or only after a model call — verify in VOS-013 with an authenticated
  interactive session.

## Mapping (`normalize.ts`)

| Message                                                                                                  | → eventType                                     | Notes                                                                                             |
| -------------------------------------------------------------------------------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| thread/started                                                                                           | session.started                                 | project = basename(`thread.cwd`) — live-verified                                                  |
| thread/closed                                                                                            | session.ended                                   |                                                                                                   |
| turn/started                                                                                             | turn.started                                    | live                                                                                              |
| turn/completed                                                                                           | turn.completed / turn.interrupted / turn.failed | `failed` live-verified                                                                            |
| item/started, item/completed                                                                             | tool.started / tool.completed / tool.failed     | commandExecution, fileChange, mcpToolCall, webSearch only                                         |
| item/commandExecution/requestApproval, item/fileChange/requestApproval, item/permissions/requestApproval | approval.requested                              | schema only; **never answered** by VibeOS                                                         |
| item/tool/requestUserInput, mcpServer/elicitation/request                                                | input.requested                                 | schema only                                                                                       |
| serverRequest/resolved                                                                                   | approval.resolved                               |                                                                                                   |
| thread/status/changed                                                                                    | status.changed                                  | `active` flags + `systemError` only; `idle`/`notLoaded` ignored (turn result carries the outcome) |
| error                                                                                                    | notification if `willRetry`, else error         | live                                                                                              |

## Codex hooks: docs-verified facts (for VOS-013)

- Files: `~/.codex/hooks.json` (user), `.codex/hooks.json` (trusted projects), or `[hooks]` in
  `config.toml`. Shape mirrors Claude: `{"hooks": {"PostToolUse": [{"matcher": "...", "hooks":
[{"type": "command", "command": "...", "async": true, "timeout": 5}]}]}}`.
- Events (PascalCase): SessionStart, SessionEnd, UserPromptSubmit, PreToolUse, PermissionRequest,
  PostToolUse, Stop, Interrupt, PreCompact, PostCompact, SubagentStart, SubagentStop,
  PreModelRequest, PostModelRequest. Handler types: `command`, `mcpTool`, `prompt`, `agent` —
  **no `http` type**, so a forwarder command (e.g. `curl --data-binary @-`) is needed.
- stdin: `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `model`, `turn_id`,
  `permission_mode`, plus per-event `tool_name`/`tool_input`/`tool_use_id`/`tool_response`,
  `prompt`, `last_assistant_message`, `source`, `reason`.
- `async: true` hooks cannot block or control anything. SessionEnd always runs synchronously
  (timeout clamped to ≤ 3 s; confirmed by app-server warnings).
- **Trust:** non-managed hooks are skipped until the user reviews and trusts them (`/hooks` in the
  CLI, Settings › Hooks in the app); trust is tied to the hook's hash.

## Project config

`.codex/config.toml` is honored only for trusted projects; ours sets only `approval_policy` and
`sandbox_mode`. Codex reads `AGENTS.md` as project instructions.

## Driver (`rpc.ts`, `app-server.ts`, ADR-015)

`CodexAppServerDriver` spawns `codex app-server` (only with `VIBEOS_CODEX_APP_SERVER=1`), runs
`initialize`/`initialized`, then `thread/start {cwd}` or `thread/resume {threadId, cwd}`,
`turn/start {threadId, input:[{type:'text', text, text_elements:[]}]}`, `turn/interrupt`, and
`skills/list {cwds}`. Messages carry no `jsonrpc` field (matches 0.179.0).

- Server-initiated approval requests (command execution, file change) are held and surfaced as
  `approval.requested` events with `requestId`/`decidable`; they are answered only through a
  confirmed `agent.resolve_approval` action (`accept` | `acceptForSession` | `decline` |
  `cancel`). Other requests (e.g. `item/tool/call`) are refused.
- Tested with a mocked app-server process only (`app-server.test.ts`). Codex is not installed on
  the dev Mac; live verification is VOS-050.
