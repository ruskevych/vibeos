# Session handoff — 2026-12-18 (voice & agent orchestration, Claude Code)

Branch `worktree-voice-orchestration` (worktree `.claude/worktrees/voice-orchestration`), based
on 1a94048. Another agent was editing VOS-013 in the main checkout at the same time.

## Implemented (one commit per phase, VOS-040..047)

- Core: permission levels Read/Prepare/Execute, `PendingAction` + `confirmError`, unified `Task`
  with dedup. ADR-015 (orchestration), 016 (confirmed actions, supersedes ADR-013 pt 4),
  017 (tasks), 018 (Slack MCP read-only), 019 (voice gateway).
- `packages/orchestration`: `ProviderDriver`/`AgentProvider`, capability registry with JSON
  schemas, project roots, handoff prompt.
- Drivers: Claude (`claude -p` stream-json), Codex (`app-server` JSON-RPC, approvals relay).
- `packages/integrations/slack`: MCP HTTP client, OAuth PKCE + 0600 token file, reader, extraction,
  triage, capabilities.
- Voice: new intents, conversation context/corrections, WAV helpers; server gateway, `say` TTS,
  command-based STT.
- Server: migration 002, `Orchestrator`, `routes/orchestration.ts`, Origin check on writes.
- K10 confirm screen (A confirm / B cancel); dashboard panels (actions, tasks, Slack, voice box).

## Tested

- `pnpm check` green: typecheck, eslint + prettier, vitest 110/110 (12 files), K10 unittest 13/13.
- Live: provider probe (Claude 2.1.170, 9 skills), voice → pending action → dashboard confirm →
  real `claude -p` run in a scratch project; `say` WAV output; dashboard panels in the browser.
- NOT verified: Slack OAuth/tool results (no Slack app), Codex driver live (not installed), K10
  hardware, any STT engine.

## Outstanding

- Merge with VOS-013 (see STATE.md for expected conflicts). New backlog: VOS-048..051.

## Exact next step

Merge `main` (with VOS-013) into this branch, resolve conflicts, rerun `pnpm check`; then set up
the Slack app (VOS-049) and capture a real tool result (VOS-048).
