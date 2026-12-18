# Session handoff — 2026-12-18 (voice & agent orchestration + merge of VOS-013, Claude Code)

Branch `worktree-voice-orchestration` (worktree `.claude/worktrees/voice-orchestration`), based
on 1a94048, with `main` at 9388005 (VOS-013 Codex hooks) merged in.

## Implemented (one commit per phase, VOS-040..047)

- Core: permission levels Read/Prepare/Execute, `PendingAction` + `confirmError`, unified `Task`
  with dedup. ADR-016 (orchestration), 017 (confirmed actions, supersedes ADR-013 pt 4),
  018 (tasks), 019 (Slack MCP read-only), 020 (voice gateway).
- `packages/orchestration`: `ProviderDriver`/`AgentProvider`, capability registry with JSON
  schemas, project roots, handoff prompt.
- Drivers: Claude (`claude -p` stream-json), Codex (`app-server` JSON-RPC, approvals relay).
- `packages/integrations/slack`: MCP HTTP client, OAuth PKCE + 0600 token file, reader, extraction,
  triage, capabilities.
- Voice: new intents, conversation context/corrections, WAV helpers; server gateway, `say` TTS,
  command-based STT.
- Server: migration 002, `Orchestrator`, `routes/orchestration.ts`, Origin check on writes.
- K10 confirm screen (A confirm / B cancel); dashboard panels (actions, tasks, Slack, voice box).
- Merge: codex package exports both hook and app-server modules; Slack now uses core `redact`.

## Tested

- `pnpm check` after the merge: typecheck, eslint + prettier, vitest 118/118 (13 files), K10 13/13. Live smoke: `/hooks/codex` 204 + session, voice → pending action → cancel.
- Live: provider probe (Claude 2.1.170, 9 skills), voice → pending action → dashboard confirm →
  real `claude -p` run in a scratch project; `say` WAV output; dashboard panels in the browser.
- NOT verified: Slack OAuth/tool results (no Slack app), Codex app-server driver live, Codex
  hook tool/permission payloads (VOS-028), K10 hardware, any STT engine.

## Outstanding

- `main`'s `pnpm check` runs prettier over `.claude/worktrees/*` (other sessions' worktrees) and
  fails on them; consider adding `.claude/worktrees` to `.prettierignore`.
- New backlog: VOS-048..051. Still open from main: VOS-011, VOS-028, VOS-014 (discovery).

## Exact next step

Merge this branch into `main` (fast-forward is not possible; it is a normal merge, already
conflict-free against 9388005). Then VOS-049 → VOS-048 with the user.
