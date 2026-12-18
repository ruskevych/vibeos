# Codex integration

Verified 2026-12-18 with **Codex CLI 0.179.0** (`npm i @openai/codex`, installed in a scratch
dir, not globally): `codex app-server generate-ts` / `generate-json-schema`, plus a live
app-server run in an isolated `CODEX_HOME` **without authentication** (model calls fail with 401,
everything else works). Docs: learn.chatgpt.com/docs/app-server, …/docs/hooks.

## Observation strategy (ADR-014)

| Channel                                                                         | Covers                                                                        | Status                                                                                                           |
| ------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| **Codex hooks** (`~/.codex/hooks.json`, `curl` forwarder → `POST /hooks/codex`) | The user's own interactive Codex sessions (CLI, desktop app)                  | **Built** (VOS-013). Lifecycle + failure payloads live-verified via `codex exec`; tool/permission/Stop docs-only |
| **app-server client** (stdio JSON-RPC)                                          | Threads VibeOS itself runs/resumes; `thread/list` discovery of stored threads | Protocol **verified live**; driver built against the generated schema, **not run live** (VOS-043)                |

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

## Codex hooks adapter (VOS-013)

Install: `pnpm codex-hooks:install [--hooks-file f] [--port n] [--dry-run]` (default
`$CODEX_HOME/hooks.json`, backup first; `pnpm codex-hooks:uninstall` removes only ours). Then
**trust the hooks in Codex** (`/hooks` in the CLI, Settings › Hooks in the app) — Codex skips new
or changed hooks until trusted. Handler per event:
`curl -s -o /dev/null --max-time 2 -X POST -H 'Content-Type: application/json' --data-binary @- 'http://127.0.0.1:7420/hooks/codex' || true`,
`async: true` (except SessionEnd, which Codex always runs synchronously), `timeout: 3`. Output is
discarded because Codex can read hook stdout; `|| true` keeps a stopped server from failing hooks.

Live-verified 2026-12-18 (Codex 0.179.0, `codex exec` in a scratch `CODEX_HOME` with an invalid
placeholder API key, `--dangerously-bypass-hook-trust` for that scratch run only):

- Command hooks run through a shell; the forwarder reaches the server; the session shows `failed`.
- Payload keys (fixture `fixtures/hooks-exec-failed-turn.json`): common `session_id`, `cwd`,
  `hook_event_name`, `transcript_path`, `model` (not on SessionEnd), `permission_mode`;
  SessionStart `source`; UserPromptSubmit `prompt`, `turn_id`; SessionEnd `reason`;
  Pre/PostModelRequest `kind`, `request_id`, `attempt_number`, `thread_id` (= `session_id`),
  `turn_id`; PostModelRequest `status`, `error`.
- **Stop does not fire when a turn fails.** PostModelRequest `status: "failed"` is the only failure
  signal; it fires once per attempt (12 here, retries included), each mapped to `error`.
- No hook fired in app-server threads in the unauthenticated runs (see above); hooks do fire in exec.
- ChatGPT desktop app (26.1117) bundles Codex at
  `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex` (0.171.0-alpha.13, `hooks`
  feature stable). A scratch `codex exec` with that binary fired the same hooks into VibeOS
  (VOS-068). Not yet checked: hooks in threads started from the app UI.

| Hook                      | → eventType                                     | Verified |
| ------------------------- | ----------------------------------------------- | -------- |
| SessionStart              | session.started                                 | live     |
| UserPromptSubmit          | prompt.submitted (redacted, 200 chars, + `cwd`) | live     |
| PreToolUse / PostToolUse  | tool.started / tool.completed                   | docs     |
| PermissionRequest         | approval.requested (never answered)             | docs     |
| Stop                      | turn.completed (+ review attention)             | docs     |
| Interrupt                 | turn.interrupted                                | docs     |
| PostModelRequest `failed` | error                                           | live     |
| SessionEnd                | session.ended                                   | live     |

Docs facts not yet observed: config may also live in `[hooks]` of `config.toml` (both load, with a
warning); other events (PreCompact, SubagentStart/Stop, …) are not installed. The trust prompt
(hash-based) has not been exercised — that needs the user's real Codex (VOS-028).

## Answering questions (ADR-015)

Researched 2026-12-18: learn.chatgpt.com/docs/hooks and /docs/app-server, the app-server README,
and `codex app-server generate-ts` from Codex 0.179.0 (scratch dir, no login, no `~/.codex`).

- **Hooks cannot answer questions.** No hook event fires for `request_user_input`.
  `PermissionRequest` only returns `decision.behavior` allow/deny (+ `message` on deny);
  `updatedInput`/`updatedPermissions`/`interrupt` "fail closed". Our hooks are `async: true`, and
  "background hooks cannot block, approve, or rewrite operations". Default hook timeout 600 s.
  Whether a pending sync hook delays the approval prompt: not documented.
- **app-server can**, but only for threads VibeOS itself runs (ADR-014). Generated types:
  - `item/tool/requestUserInput` (EXPERIMENTAL; needs `initialize.capabilities.experimentalApi`)
    params `{threadId, turnId, itemId, questions[], isBlocking, autoResolutionMs (deprecated)}`;
    question `{id, header, question, isOther, isSecret, options: [{label, description}] | null}`.
    Response `{answers: {[questionId]: {answers: string[]}}}`.
  - Approvals: `CommandExecutionApprovalDecision` = `accept | acceptForSession | decline |
cancel | {acceptWithExecpolicyAmendment} | {applyNetworkPolicyAmendment}`; file changes
    `accept | acceptForSession | decline | cancel`.
  - `mcpServer/elicitation/request` → `{action: accept|decline|cancel, content}`.
  - `serverRequest/resolved {threadId, requestId}` fires when a request is answered or cleared
    (turn start/complete/interrupt). Multi-client semantics: not documented.
  - When Codex chooses to call `request_user_input` (plan/collaboration mode?): not documented.
- **Consequence:** nothing is answerable for the user's own Codex sessions. Answering
  `requestUserInput` for VibeOS-run threads is VOS-033 (after the VOS-014 client). Approval
  decisions stay out of scope (ADR-014, ADR-015).

## Project config

`.codex/config.toml` is honored only for trusted projects; ours sets only `approval_policy` and
`sandbox_mode`. Codex reads `AGENTS.md` as project instructions.

## Driver (`rpc.ts`, `app-server.ts`, ADR-016)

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
