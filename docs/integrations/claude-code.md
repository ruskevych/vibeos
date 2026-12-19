# Claude Code integration

Source of truth: https://code.claude.com/docs/en/hooks (read 2026-12-18). Real payloads captured
from Claude Code **2.1.170** (`claude -p`) are in `packages/integrations/claude-code/fixtures/`.

## Transport

`pnpm hooks:install` adds, for each event below, a matcher-less group with
`{ "type": "http", "url": "http://127.0.0.1:7420/hooks/claude-code", "timeout": 2 }` to
`~/.claude/settings.json` (or `--settings <file>`). Existing hooks are preserved; our handlers are
identified by the `/hooks/claude-code` URL; a backup is written first. `pnpm hooks:uninstall`
removes only ours. Claude Code POSTs the same JSON a command hook gets on stdin.

Behavioral guarantees from the docs: non-2xx, connection refused, and non-JSON bodies are
**non-blocking errors**; only `onFailure: "block"` or a 2xx JSON decision body can block. We set
neither. HTTP hooks are synchronous, so the server must answer fast (it does: in-process SQLite).
Settings `allowedHttpHookUrls` (if the user has it) must include the URL.

## Mapping (`normalize.ts`)

| Hook               | Key fields used                                 | → eventType                                                                                                | Notes                                                                                         |
| ------------------ | ----------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| SessionStart       | source, model, cwd                              | session.started                                                                                            | **Not observed** in `claude -p` on 2.1.170 — reducer tolerates sessions that start mid-stream |
| SessionEnd         | reason                                          | session.ended                                                                                              | observed (`reason: "other"` in -p)                                                            |
| UserPromptSubmit   | prompt                                          | prompt.submitted                                                                                           | `text` = truncated, redacted prompt → `currentTask`; `cwd` (for the resume command)           |
| PreToolUse         | tool_name, tool_input, tool_use_id              | tool.started                                                                                               | summary e.g. `Bash: pnpm test`                                                                |
| PostToolUse        | tool_name, tool_input, tool_use_id, duration_ms | tool.completed                                                                                             | `tool_response` is never stored                                                               |
| PostToolUseFailure | tool_name, error, is_interrupt                  | tool.failed / turn.interrupted                                                                             | not yet observed live                                                                         |
| PermissionRequest  | tool_name, tool_input (no tool_use_id)          | approval.requested                                                                                         | observed live 2026-12-19 (CLI + desktop app); fixtures `permission-request.*.json`            |
| Notification       | notification_type, message                      | input.requested for `elicitation_dialog`, `elicitation_url_dialog`, `agent_needs_input`; else notification | `permission_prompt` stays a notification (PermissionRequest covers it)                        |
| Stop               | last_assistant_message                          | turn.completed (attention: review); a last `Next:` line → `payload.next` (ADR-036)                         | observed                                                                                      |
| StopFailure        | error (rate_limit, server_error, …)             | turn.failed (attention: error)                                                                             | not yet observed live                                                                         |
| other              | —                                               | notification                                                                                               | defensive; not installed                                                                      |

Common fields observed on every captured payload: `session_id`, `transcript_path`, `cwd`,
`hook_event_name`; `permission_mode` on most. `prompt_id` (documented) was **absent** on CLI
2.1.170 but **present** (with `effort`, `scratchpad_dir`) in Claude desktop-app sessions.
Project = `basename(cwd)`. Subagent tool calls share the parent `session_id` (docs; `agent_id` set).

Ids: tool events `claude-code:<session>:<hook>:<tool_use_id>`; others hash the payload.

## Answering questions (ADR-015, VOS-031)

Researched 2026-12-18 from https://code.claude.com/docs/en/hooks and
https://code.claude.com/docs/en/agent-sdk/user-input (no version stamp on the pages).

**Documented (verified in docs):**

- `AskUserQuestion` input: `questions[]` of `{question, header (≤12 chars), options[{label,
description}], multiSelect?}`; 1–4 questions, 2–4 options each (SDK page). Optional `answers`
  object, which "Claude doesn't set".
- A **PreToolUse** hook can answer it: `hookSpecificOutput {hookEventName: "PreToolUse",
permissionDecision: "allow", updatedInput: {questions, answers}}`. The docs say
  `AskUserQuestion` needs `updatedInput` paired with `"allow"`; `allow` alone is not enough.
  `updatedInput` replaces the whole input, so the original `questions` must be echoed.
- `answers` maps question text → option label. Multi-select: labels joined with commas (hooks
  page) or `", "` / an array (SDK page). Free text ("Other"): use the user's text as the value
  (SDK page). Whether the hook path validates values against labels: **not documented**.
- HTTP hooks: body = same JSON as command-hook output; 2xx + empty body = no decision; non-2xx,
  connection failure, or a non-JSON body = non-blocking error. Default timeout **600 s**; on
  timeout Claude cancels the hook and discards its output, and for PreToolUse "a timed-out …
  hook doesn't block the tool call" — the call continues through the normal permission flow.
- Matching hooks for one event run in parallel.
- `PermissionRequest` returns `decision {behavior: allow|deny, updatedInput?, updatedPermissions?,
message?, interrupt?}`. Whether `AskUserQuestion` fires it: **not documented**.
- `Elicitation` / `ElicitationResult` hooks exist (MCP elicitation): `action` accept (+`content`)
  / decline / cancel. Out of scope here (MCP forms, not agent questions).
- `-p` mode: AskUserQuestion is offered only when the run has a permission host; a PreToolUse
  hook that returns `allow` + answers satisfies that.
- `AskUserQuestion` is not available in subagents (SDK page).

**Live-verified 2026-12-18** (Claude Code 2.1.170, `claude -p --model haiku --setting-sources
local --settings <temp>` against a scratch server; no user settings touched): the matcher hook
fires, the held request is answered, Claude accepts the body, and the tool result reads
`"Which color do you prefer?"="Blue"`. A free-text answer (`Forest green`) is accepted the same
way. The live `tool_input` shape matches the docs fixture. (Both runs then ended with a synthetic
"Prompt is too long" on the next model turn. That is unrelated to the hook: the tool result was
already recorded.)

**Not documented (unverified):** whether the terminal shows the question dialog while a PreToolUse
hook is still pending (assumed: no, hooks run "before processing the tool call", so the terminal
waits); what happens to a late hook answer if the user already answered (assumed impossible for
the same reason); the SDK-only `response` field via hooks.

**What VibeOS does (ADR-042):** `pnpm hooks:install --answers` adds one extra group,
`PermissionRequest` with `matcher: "AskUserQuestion"` → `http://127.0.0.1:7420/hooks/claude-code/ask`,
`timeout: 300` (until ADR-042 it was `PreToolUse`, which greyed out the dialog while held). The
server holds that request for at most `VIBEOS_ANSWER_WINDOW_SECONDS` (default 60, max 280) while
the question is shown on the K10 and dashboard; Claude's own dialog stays answerable. An answer →
`200` with `decision {behavior: "allow", updatedInput: {questions, answers}}`. No answer, "answer in
terminal", an answer in Claude's dialog first (its `PostToolUse`, or the turn ending), the hook
connection closing, or server shutdown → `204` (no decision). A `PreToolUse` from an older install
is answered `204` at once. The observation hook maps `PreToolUse(AskUserQuestion)` and
`PermissionRequest(AskUserQuestion)` to `input.requested`, so the question shows as attention.

## Answering permission prompts (ADR-040, VOS-091)

Researched 2026-12-19 from https://code.claude.com/docs/en/hooks (no version stamp; mentions
features up to 2.1.345).

**Documented:** `PermissionRequest` runs "when Claude Code is about to ask you for permission, or
when it would otherwise auto-deny a call that can't prompt". Input: `tool_name`, `tool_input`, no
`tool_use_id`, optional `permission_suggestions`, `mcp_server` for MCP tools. Output:
`hookSpecificOutput {hookEventName: "PermissionRequest", decision {behavior: allow|deny,
updatedInput? (allow), updatedPermissions? (allow), message? (deny), interrupt? (deny)}}`. Exit
code 2 is not a decision here. No output = "no decision", the call continues through the normal
permission flow. `AskUserQuestion` and `ExitPlanMode` need `updatedInput`. HTTP: default timeout
600 s, no maximum stated; a timeout renders no decision. `onFailure: "block"` (2.1.295+) would
deny on failure; VibeOS never sets it. **Not documented:** what the terminal does while the hook
is held.

**Live-verified 2026-12-19** (Claude Code 2.1.170, interactive `claude --setting-sources local
--settings <temp>` in tmux, scratch server on another port, scratch folder; no user settings
touched):

- While the hook is held, the terminal shows its normal "Do you want to proceed?" dialog and
  accepts an answer. The first answer applies.
- Terminal "Yes" first: the tool runs, `PostToolUse` arrives with the same `tool_input`, and the
  hook connection **stays open**. A later hook `deny` is ignored.
- Terminal "No" first: Claude **closes** the hook connection ("Interrupted · What should Claude
  do instead?"). A later `allow` is ignored, and the tool did not run.
- Hook `allow` first: the dialog closes, the tool runs ("Allowed by PermissionRequest hook").
- Hook `deny` first: the tool fails with the `message` ("Denied by PermissionRequest hook"). No
  `PostToolUseFailure` follows, only `Stop`.
- `204`: the dialog simply stays up.
- Order of events: `PreToolUse` → `PermissionRequest` (both hooks) → `Notification`
  (`permission_prompt`, ~6 s later) → `PostToolUse` or `Stop`.
- Payloads: the CLI sends `permission_suggestions` (`addDirectories`, `setMode acceptEdits`); a
  desktop-app session (captured 2026-12-18) sends none but adds `prompt_id`, `scratchpad_dir`,
  `effort`. The desktop app also fires `PermissionRequest` for `AskUserQuestion`. Whether the
  desktop app shows its dialog while a hook is held: **not checked**.

**What VibeOS does:** `pnpm hooks:install --approvals` adds a `PermissionRequest` group with no
matcher → `http://127.0.0.1:7420/hooks/claude-code/permission`, `timeout: 600`. The server holds
it up to `VIBEOS_APPROVAL_WINDOW_SECONDS` (default 300, max 580) and replies `200` with `allow` or
`deny` (+ message) only after a person decided. Otherwise it replies `204`. It never sends
`updatedInput`, `updatedPermissions` or `interrupt`. `AskUserQuestion` and `ExitPlanMode` get
`204` at once. The request is released when the observation hook reports that call's
`PostToolUse`/`PostToolUseFailure`, or `Stop`/`StopFailure`/`UserPromptSubmit`/`SessionEnd`.

## Suggested next prompt (ADR-036)

Claude Code's own Tab suggestion is not in any hook payload, the status line input or the
transcript (only `claude -p --prompt-suggestions` / the SDK emit it). `pnpm hooks:install
--next-prompt` instead adds a SessionStart `command` hook (`echo '<NEXT_PROMPT_TEXT>' #
vibeos-next-prompt`) whose stdout Claude Code adds as context. Claude then ends a reply with
`Next: <prompt>`; the Stop mapping moves that last line from the summary to `payload.next`.
Decisions (push, delete, …) never go in it; Claude asks them with `AskUserQuestion` (ADR-045).
Not yet observed in a live interactive session.

## K10 prompt instruction (ADR-044)

Every install also adds a SessionStart `command` hook (`echo '<K10_PROMPT_TEXT>' #
vibeos-k10-prompts`). It tells Claude that a message starting "Prompt from the user via VibeOS"
(inbox delivery, ADR-027) is the user speaking on the K10, to act on it as a request, and to ask
decisions with `AskUserQuestion`. `hooks:uninstall` removes it with the other VibeOS handlers.

## Debug capture

Set `VIBEOS_CAPTURE_DIR=data/captures` in `.env` and restart: raw hook bodies are appended to
`claude-code.jsonl` there. Unredacted — sanitize before turning them into fixtures.

## Known gaps

- Answer hook in an **interactive** terminal session: does the dialog wait for the held hook, and
  what does the user see meanwhile (VOS-034)?
- Notification / StopFailure / PostToolUseFailure mappings are tested against documented
  shapes, not captured payloads — capture them from an interactive session (VOS-011).
- After `Stop`, `SessionEnd` clears the review attention (user exited). In interactive use the
  session stays open, so review attention persists until the next prompt or a dismissal.
- Hooks fire only for sessions started after installation.

## Programmatic control (`driver.ts`, ADR-016)

Verified live with Claude Code 2.1.170: `claude -p --output-format stream-json --verbose
--permission-mode <mode> (--session-id <uuid> | --resume <id>)`, prompt on stdin. The first line
is `system/init` (`cwd`, `session_id`, `permissionMode`, `skills`); the last is `result`
(`subtype`, `is_error`, `permission_denials`). Fixture: `fixtures/stream-json-run.jsonl` (real
shape, sanitized values).

- Spawned without a shell, `cwd` inside `VIBEOS_PROJECT_ROOTS`, env without `VIBEOS_*`/`SLACK_*`.
- Emits `session.started` (from init), `turn.failed`, a `notification` for permission denials,
  `turn.interrupted` (SIGINT). Hooks still report the rest of the run if installed.
- Permission modes: `default` | `acceptEdits` | `plan`; `bypassPermissions` is refused. In `-p`
  mode Claude cannot ask for approval, so denied tools are reported, not prompted.
- Skills: `skills.ts` reads `SKILL.md` frontmatter from `~/.claude/skills` and the project's
  `.claude/skills` for the capability registry (not the same system as Codex skills).
- Live delivery (ADR-027): if the session's hook sent `x-claude-messaging-socket` (Claude Code
  ≥ 2.1.224), `sendMessage` posts the prompt to that inbox socket so it runs in the open window;
  any failure falls back to `-p`. Probe: a `claude -p --settings` run with the header hook sent
  `/tmp/cc-socks/<pid>.sock` on UserPromptSubmit (desktop app's Claude Code 2.1.337).
- Usage limits (ADR-028): `rate_limit_event` lines (`rate_limit_info.unifiedWindows.five_hour|
seven_day.{utilization 0–1, resetsAt}`, observed on 2.1.337, undocumented) feed the K10 gauges.
  The status line installed by `hooks:install` sends the documented `rate_limits` from interactive
  sessions to `/hooks/claude-code/status`.
- Limits probe (ADR-029): `probeLimits()` runs a tool-less, settings-less Haiku call every
  `VIBEOS_LIMITS_PROBE_MINUTES` while a K10 polls. Verified 2026-12-19 with 2.1.337: `5h 50%,
7d 32%` in ~2 s, no VibeOS session created. Claude Code 2.1.170 reports no percentages.
- Verified end to end once (2026-12-18): voice → pending action → dashboard confirm → real
  `claude -p` run in a scratch project; session appeared via the driver's events.
