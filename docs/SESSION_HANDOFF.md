# Session handoff — 2026-12-18 (VOS-012 Codex verification, Claude Code)

## Implemented

- Installed Codex CLI 0.179.0 in the scratchpad only (not global, no login). Generated the
  app-server TS/JSON schema; ran a live app-server in an isolated `CODEX_HOME`.
- Mapper (`packages/integrations/codex/src/normalize.ts`) fixed against the real protocol: added
  `item/permissions/requestApproval`, `item/tool/requestUserInput`, `mcpServer/elicitation/request`;
  `waitingOnUserInput`; ignore `idle`/`notLoaded`; `emittedAtMs` timestamps; project from `thread.cwd`.
- Real sanitized fixture: `packages/integrations/codex/fixtures/app-server-failed-turn.json`.
- ADR-014: Codex hooks = primary channel for the user's sessions; app-server = VibeOS-run threads.

## Tested

- `pnpm check` passing at commit time (incl. replay of the live fixture).
- NOT verified: Codex hooks firing (none fired in unauthenticated app-server runs); approval and
  user-input requests (schema only); anything needing a logged-in Codex.

## Outstanding

- VOS-011 still needs interactive Claude permission/notification/failure payloads.
- The schema dump lives only in the scratchpad (regenerate with `codex app-server generate-ts`).

## Exact next step

VOS-013: implement `normalizeCodexHook` + `POST /hooks/codex` + installer for `~/.codex/hooks.json`
(dry-run by default). Live capture requires the user to install and log in to Codex and trust the
hook via `/hooks`.
