# Codex integration

Sources (read 2026-12-18): Codex app-server docs (developers.openai.com/codex/app-server, now
served from learn.chatgpt.com/docs/app-server), `openai/codex` → `codex-rs/app-server/README.md`,
Codex config reference. **Codex CLI is not installed on the dev machine; nothing below was run.**

## Mechanism

`codex app-server` speaks JSON-RPC 2.0 (no `jsonrpc` field on the wire) over **stdio JSONL**
(default; WebSocket/unix listeners exist, WebSocket marked experimental). Handshake: `initialize`
(`clientInfo {name,title,version}`, optional `capabilities`) then `initialized` notification.
Exact types for the installed version: `codex app-server generate-ts --out <dir>` — this is the
required source of truth before building the client.

## Capability matrix

| Capability       | API (documented)                                                                                                                                                                                     | VibeOS status                                    |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| Thread discovery | `thread/list` (stored threads, filter by `sourceKinds`, `cwd`), `thread/loaded/list`                                                                                                                 | not built                                        |
| Thread lifecycle | `thread/start`, `thread/resume`, `thread/read`, `thread/fork`, notifications `thread/started`, `thread/closed`, `thread/status/changed` (`idle`, `active`+`activeFlags`, `systemError`, `notLoaded`) | mapped                                           |
| Turn lifecycle   | `turn/start`, `turn/steer`, `turn/interrupt`; `turn/started`, `turn/completed` (`completed`/`interrupted`/`failed`)                                                                                  | mapped                                           |
| Item lifecycle   | `item/started`, `item/completed`; types `commandExecution`, `fileChange`, `mcpToolCall`, `agentMessage`, `reasoning`, … ; deltas `item/*/delta`                                                      | mapped (tool-like items only; deltas ignored)    |
| Approvals        | server requests `item/commandExecution/requestApproval`, `item/fileChange/requestApproval`; `serverRequest/resolved`                                                                                 | mapped read-only; **never answered**             |
| Errors           | `error` notification (`willRetry`, `codexErrorInfo`)                                                                                                                                                 | mapped (`willRetry` → notification)              |
| Token usage      | `thread/tokenUsage/updated` (payload unconfirmed)                                                                                                                                                    | not mapped                                       |
| Resume           | `thread/resume`                                                                                                                                                                                      | not built                                        |
| Interrupt        | `turn/interrupt {threadId, turnId}`                                                                                                                                                                  | not built — control is out of scope until an ADR |

## The open question (blocks the client design)

app-server emits events for threads **it** runs/resumes. The docs do not confirm that a separate
client can subscribe to live events of a thread owned by another process (e.g. the user's
interactive Codex TUI). Options to evaluate in VOS-012:

1. VibeOS-hosted sessions: the user starts Codex work through an app-server VibeOS spawns
   (full live events, approvals visible). Changes the user's workflow.
2. Discovery-only for external sessions: poll `thread/list` / `thread/read` for status
   (coarse, but no workflow change).
3. Codex hooks/`notify` (config docs mention project hooks for trusted projects) as a
   Claude-like push channel — verify against Codex docs.

Do not pick without verifying against an installed Codex. Record the outcome as an ADR.

## Project config

`.codex/config.toml` is honored only for trusted projects; ours sets only `approval_policy` and
`sandbox_mode`. Codex reads `AGENTS.md` as project instructions.

## Mapper

`packages/integrations/codex/src/normalize.ts` — docs-based, tested with hand-written shapes in
`codex.test.ts`. Replace those with fixtures generated/captured from a real app-server.
