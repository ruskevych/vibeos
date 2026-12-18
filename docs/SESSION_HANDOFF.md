# Session handoff — 2026-12-18 (merge: orchestration VOS-040..047 + agent questions VOS-031/032)

## Merge (Claude Code, main session)

- Local `main` (orchestration, VOS-040..047, from the voice-orchestration worktree) merged with
  `origin/main` (PR ruskevych/vibeos#1, VOS-031/032). ADR-015 was already published for agent
  questions, so the orchestration ADRs were renumbered 015–019 → 016–020 (commit afc54f4).
- K10: a pending action (A confirm / B cancel) takes priority over the question screen; holding B
  is ignored while an action is pending. `press_b()` returns ("cancel", id) or a question action.
- Tested after the merge: see the merge commit / final `pnpm check`. Not tested on K10 hardware.

## Orchestration (VOS-040..047)

### Implemented (one commit per phase, VOS-040..047)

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

### Tested

- `pnpm check` after the merge: typecheck, eslint + prettier, vitest 118/118 (13 files), K10 13/13. Live smoke: `/hooks/codex` 204 + session, voice → pending action → cancel.
- Live: provider probe (Claude 2.1.170, 9 skills), voice → pending action → dashboard confirm →
  real `claude -p` run in a scratch project; `say` WAV output; dashboard panels in the browser.
- NOT verified: Slack OAuth/tool results (no Slack app), Codex app-server driver live, Codex
  hook tool/permission payloads (VOS-028), K10 hardware, any STT engine.

### Outstanding

- `main`'s `pnpm check` runs prettier over `.claude/worktrees/*` (other sessions' worktrees) and
  fails on them; consider adding `.claude/worktrees` to `.prettierignore`.
- New backlog: VOS-048..051. Still open from main: VOS-011, VOS-028, VOS-014 (discovery).

## Agent questions (VOS-031/032)

- Research → `docs/integrations/claude-code.md`, `codex.md` ("Answering questions"). Claude: a
  PreToolUse hook answers `AskUserQuestion` with `allow` + `updatedInput {questions, answers}`
  (documented). Codex: no hook can answer anything for questions; app-server
  `item/tool/requestUserInput` can (experimental), only for VibeOS-run threads.
- ADR-015 (supersedes ADR-006's always-204 for `/hooks/claude-code/ask` only). AGENTS.md security
  rule and ARCHITECTURE updated in the same change.
- Core `questions.ts` (question shape, `resolveAnswers`); claude-code `ask.ts`
  (`parseAskUserQuestion`, `askHookAnswer`); PreToolUse(AskUserQuestion) now maps to
  `input.requested`; installer `--answers` adds the matcher hook (timeout 300).
- Server: `QuestionBroker` (`apps/server/src/questions.ts`, in memory), `/hooks/claude-code/ask`
  (held ≤ `VIBEOS_ANSWER_WINDOW_SECONDS`, default 60), `/api/questions`, `/:id`, `/:id/answer`,
  `/:id/release`, WS `{type:'questions'}`, device summary `questions` + per-session `q`.
- K10 `ui.py` question screen + `main.py` network calls; dashboard answer box (radio/checkbox +
  free text, "Answer in terminal").

### Tested

- Per stage: typecheck, eslint + prettier, vitest (incl. new `questions.test.ts` files), K10 unittest — see
  the commit for counts. Dashboard checked in the browser pane against a scratch server (port 7431):
  live WS form, answer sent, hook returned the answer body.
- Live: `claude -p --model haiku --setting-sources local --settings <temp>` (2.1.170) — option
  answer and free-text answer both reached Claude as the tool result. User settings untouched.
- NOT tested: K10 hardware; interactive terminal behavior while the hook is held (VOS-034); Codex.

### Outstanding

- Both live runs ended with a synthetic "Prompt is too long" on the next haiku turn, after the tool
  result was recorded. Not investigated; looks unrelated to hooks.
- The user's real VibeOS server is running on 7420 from the main checkout; it does not have this
  change until merged and restarted. `--answers` is not installed in the user's settings.

## Exact next step

With the user: VOS-034 (interactive answer hook, default window), VOS-049 → VOS-048 (Slack), or
VOS-028 (real Codex install). Without the user: VOS-051.
