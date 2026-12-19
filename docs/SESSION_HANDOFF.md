# Session handoff — 2026-12-19 · VOS-091

Claude Code permission prompts answered from the K10 and dashboard, on branch
`claude/k10-approve-permissions-42859f` (based on `c99ede3`). Nothing pushed, merged,
installed on the K10 or written to the real `~/.claude/settings.json`.

## Changes

- [ADR-040](DECISIONS.md) supersedes the "questions, not permissions" scope of ADR-015.
  AGENTS.md security rules and ARCHITECTURE.md were updated in the same change.
- Research, live-checked with Claude Code 2.1.170 in an interactive terminal: while a
  `PermissionRequest` hook is held, the terminal dialog still works, and the first answer
  wins. Terminal "No" closes the hook connection. Terminal "Yes" leaves it open, followed by
  `PostToolUse`. Late hook answers are ignored. Details are in
  `docs/integrations/claude-code.md`.
- Server: `/hooks/claude-code/permission` with `PermissionBroker` (`apps/server/src/permissions.ts`),
  `GET /api/permissions[/:id]`, `POST /api/permissions/:id/decide`, summary `pa`/`pe`, and an
  audit event `permission.decided`. Settled calls and turn ends release held prompts.
- `packages/integrations/claude-code/src/permission.ts`: parse, call text (Bash: the command
  itself), and the allow/deny body. `AskUserQuestion` and `ExitPlanMode` are never decided.
- Installer `--approvals`; `VIBEOS_APPROVAL_WINDOW_SECONDS` (default 300, max 580).
- Beacon: Allow/Deny row on Details → `permit` review screen (pages of 7 rows) → hold B.
  Dashboard: "approve" lines with the full call and allow/deny buttons.
- Fixtures: `permission-request.cli.json`, `permission-request.desktop.json` (real, sanitized).

## Checks

- `pnpm check`: typecheck, lint and prettier passed; vitest ran 221 tests and all passed.
  That includes `permissions.test.ts` and the new `claude-code.test.ts` cases.
- `pnpm test:k10`: 83 Beacon and 75 classic tests passed, including `PermissionSafety`.
- Live, on a scratch server (port 7541, scratch DB): real interactive `claude` with installer
  output in a temp settings file. Allowing via the API ran the tool. Terminal Yes/No released
  the held prompt. The dashboard's allow and deny clicks returned the documented bodies.
- Previews `session-approval*` and `permit-*` were checked in the browser.

## Not verified

- K10 hardware: no install, no physical B hold.
- Claude desktop app: whether its dialog stays usable while the hook is held.

## Next step

With the user's OK: `pnpm hooks:install --approvals` (edits `~/.claude/settings.json`), restart
the server, `pnpm k10:install`. Then allow and deny one prompt each from the K10, and check
whether the desktop app also shows its dialog while the hook is held. If the desktop app
blocks, lower the window or document it in ADR-040.
