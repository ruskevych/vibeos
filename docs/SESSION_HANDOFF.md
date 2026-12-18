# Session handoff — 2026-12-18 (VOS-012 + VOS-013 Codex, Claude Code)

## Implemented

- VOS-012: Codex app-server mapper verified against Codex 0.179.0 (generated schema + live
  capture); ADR-014 (hooks for the user's sessions, app-server for VibeOS-run threads).
- VOS-013: `normalizeCodexHook` (`packages/integrations/codex/src/hook.ts`), `hooks.json` merge
  (`hooks-config.ts`), `POST /hooks/codex` (shares the Claude hook route helper in `app.ts`),
  `pnpm codex-hooks:install|uninstall`. `redact()` moved to core (still re-exported by claude-code).

## Tested

- `pnpm check` stages pass on repo files (eslint, prettier, typecheck, 55 vitest, K10 unittest).
  `pnpm check` itself fails only on prettier warnings in `.claude/worktrees/voice-orchestration/`,
  another session's untracked worktree — not part of this change.
- Live end to end: installer → scratch `CODEX_HOME` → `codex exec` (invalid placeholder key) →
  curl forwarder → scratch VibeOS server → session `failed`. Fixture captured and sanitized.
- NOT verified: tool/permission/Stop/Interrupt payloads, the hook trust prompt, hooks in the
  desktop app or TUI — all need the user's logged-in Codex (VOS-028).

## Outstanding

- VOS-011 (interactive Claude payloads) still open.
- Port 7499 is held by an unknown `node server.mjs out` process (not started by this session).

## Exact next step

VOS-028 with the user: install + log in to Codex, `pnpm codex-hooks:install`, trust via `/hooks`,
capture with `VIBEOS_CAPTURE_DIR`. Without the user: VOS-014 (app-server client).
