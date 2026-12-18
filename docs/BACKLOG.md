# Backlog

Status: `todo` · `in-progress` · `done` · `blocked`. Priority: P1 (next) → P3 (later).
Pick the highest-priority `todo` whose dependencies are `done`. Keep entries short.

## Open

### VOS-011 · P1 · in-progress — Capture interactive Claude Code payloads

Install hooks for real (ask the user first: it edits `~/.claude/settings.json`), run an
interactive session that triggers a permission prompt, an idle/elicitation notification, a tool
failure and an interrupt. Also check whether `SessionStart` fires for `http` hooks interactively.

Progress 2026-12-18: hooks installed in `~/.claude/settings.json` (user-approved; backup
`settings.json.vibeos-backup-*`). Raw capture on via `VIBEOS_CAPTURE_DIR=data/captures` in `.env`
→ `data/captures/claude-code.jsonl`. Desktop-app sessions already deliver PreToolUse with
`prompt_id`, `effort`, `scratchpad_dir`. Waiting for permission/notification/failure samples.
Remove `VIBEOS_CAPTURE_DIR` from `.env` when done (payloads are unredacted).

- AC: sanitized fixtures for PermissionRequest, Notification, PostToolUseFailure (+ StopFailure if
  reproducible) in `packages/integrations/claude-code/fixtures/`; tests use them; mapping table in
  `docs/integrations/claude-code.md` updated with observed/not observed.
- AC: if `SessionStart` does not fire over http, document it and decide (ADR) whether to add a
  tiny `command` hook fallback.

### VOS-012 · P1 · todo — Codex: verify app-server and choose the observation strategy

Install Codex CLI; run `codex app-server generate-ts --out <tmp>`; check against
`packages/integrations/codex/src/normalize.ts`. Answer: can a client observe threads owned by the
interactive TUI? Evaluate options in `docs/integrations/codex.md`.

- AC: ADR recording the chosen strategy; mapper fixed against generated types; capability matrix
  updated with verified/unverified marks. Do not commit generated schema dumps larger than needed.

### VOS-013 · P1 · todo — Codex app-server client (read-only) · deps: VOS-012

Spawn/attach per ADR, `initialize`/`initialized`, track thread→cwd, feed `normalizeCodexMessage`
into `store.ingest`. Never answer approval requests (leave them to the user's Codex UI).

- AC: e2e test against a real app-server (skipped with a clear message when `codex` is absent);
  sessions appear on the dashboard; reconnect on process exit with backoff.

### VOS-020 · P1 · todo — K10 hardware bring-up

Flash firmware, upload `apps/k10`, verify against `apps/k10/README.md` "API assumptions".

- AC: device shows Overview/Sessions/Detail/Attention/System from a live server over Wi-Fi with
  token auth; buttons and LEDs behave as documented; README corrected with verified facts.

### VOS-015 · P2 · todo — Event retention

Prune events older than N days (default 14) and cap rows; never prune the latest event of an
active session. Run on startup and hourly.

- AC: config via env; test proving pruning keeps sessions intact.

### VOS-016 · P2 · todo — Dashboard session detail timeline

Detail panel lists the session's events (`GET /api/sessions/:key`) and filters the timeline.

- AC: click card → per-session events; no new dependencies.

### VOS-017 · P2 · todo — Integration health in `/api/system`

Report per agent: last event time, whether Claude hooks are installed in
`~/.claude/settings.json` (read-only check via `hasHooks`), Codex client state.

- AC: shown on dashboard header and K10 System screen.

### VOS-018 · P2 · todo — Run at login (macOS launchd)

`scripts/install-launchd.ts` writes a user LaunchAgent for `pnpm start`; uninstall flag.

- AC: documented in README; no root required.

### VOS-021 · P2 · todo — K10 attention alerts · deps: VOS-020

Blink LED and optional short sound when a _new_ attention item appears; respects a mute toggle.

- AC: no repeated alerts for the same item; works offline-to-online without alert storms.

### VOS-019 · P3 · todo — Subagent awareness

Use `agent_id`/`agent_type` from Claude payloads to show subagent activity under the parent session.

### VOS-030 · P3 · todo — ADR: safe agent control

Design approve/deny/interrupt: trusted surfaces, per-action confirmation, never auto-approve
destructive ops, audit log. Design only; implementation is separate tasks.

## Done

- VOS-001 Monorepo, TypeScript (type stripping), ESLint/Prettier, CI workflow.
- VOS-002 AI-native docs: AGENTS.md, CLAUDE.md, .codex/config.toml, docs/*.
- VOS-003 Core model, reducer, attention queue, overview, device summary (+ tests).
- VOS-004 Server: Fastify, node:sqlite store, migrations, ingestion + dedup, read APIs, WS, auth.
- VOS-005 Claude Code adapter + non-destructive hook installer; real headless e2e verified.
- VOS-006 Codex mapper (docs-based) + capability doc.
- VOS-007 Dashboard: overview, attention queue, session cards, detail + dismiss, live timeline.
- VOS-008 K10 client draft (pure logic tested under CPython).
