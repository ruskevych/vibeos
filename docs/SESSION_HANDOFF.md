# Session handoff — 2026-12-18 (initial build, Claude Code)

## Implemented

Repository from scratch: pnpm monorepo, core domain, Fastify/SQLite server with WS, Claude Code
http-hook adapter + installer, Codex mapper (docs-based), static dashboard, K10 MicroPython client
draft, AI-native docs, CI.

## Changed

Everything is new. Key entry points: `apps/server/src/app.ts`, `packages/core/src/reducer.ts`,
`packages/integrations/claude-code/src/normalize.ts`, `apps/k10/main.py`.

## Tested

- `pnpm typecheck`, `pnpm lint`, `pnpm test` (vitest: core, claude-code, codex, server incl. WS),
  `pnpm test:k10` (CPython unittest) — all passing at commit time.
- Real e2e: `claude -p` (Claude Code 2.1.170, haiku) with a temp `--settings` file → live server:
  UserPromptSubmit, PreToolUse, PostToolUse, Stop, SessionEnd ingested; session shown on dashboard.
- Dashboard checked in a browser: live updates, detail panel, dismiss.
- NOT tested: K10 hardware, Codex (not installed), interactive-only Claude hooks.
- `pnpm hooks:install` was only run against temp files, never the user's real settings.

## Outstanding

See `docs/STATE.md` → Known limitations.

## Exact next step

VOS-011: ask the user to run `pnpm hooks:install`, start an interactive Claude session that hits a
permission prompt, capture payloads (temporarily log raw bodies or use a capture server), add
sanitized fixtures, update the mapping doc.
