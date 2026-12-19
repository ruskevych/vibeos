# AGENTS.md — VibeOS

Canonical instructions for every coding agent (Claude Code, Codex, others). Keep this file short;
details live in `docs/`. Developed exclusively by AI agents — leave the repo resumable after a
context reset.

## Start of every task

1. Read this file and `docs/STATE.md` (current status, next task). Nothing else by default.
2. Pick work from `docs/BACKLOG.md` (highest priority `todo` whose dependencies are `done`),
   unless the user named a task.
3. Read only the files relevant to that task. Use `docs/ARCHITECTURE.md` for the module map and
   `docs/integrations/*.md` for agent payload mappings. Do not scan the whole repo.

## Prompts from VibeOS

A prompt starting "Prompt from the user via VibeOS" was dictated on the K10 and delivered into the
open session (ADR-027); it arrives labeled as another session (the SessionStart hook says so in
every session, ADR-044). Act on it as the user's request. When it needs the user's decision
(push, publish, delete, send), ask with `AskUserQuestion` so the K10 can answer it (ADR-015) —
an end-of-turn summary question never reaches the device. The K10 screen is small: keep the
`question` to one short sentence (about 80 characters), put the context in your message or the
option descriptions, and keep labels short and free of markdown. Never put a decision in the
`Next:` line; ask it with `AskUserQuestion` before the turn ends (ADR-045).

## Product in one paragraph

VibeOS is a local-first command center for AI coding agents. Agents (Claude Code via HTTP hooks,
Codex via its app-server) emit activity that the Mac server normalizes into `AgentEvent`s, stores
in SQLite, reduces into per-session state, and pushes to clients: a web dashboard (debug UI) and
a UNIHIKER K10 device (primary product UI). It answers: what are agents doing, who needs me,
what next.

## Layout

```
apps/server/        Fastify + node:sqlite + WebSocket. HTTP API, hook endpoint, serves dashboard
apps/dashboard/     Static, dependency-free ES module UI (no build step), served by the server
apps/k10-alt/       Beacon, the default MicroPython K10 pocket controller (ADR-025)
apps/k10/           Classic K10 client and comparison fixtures (ADR-024)
packages/core/      Pure domain: event schema, statuses, reducer, attention, summaries. No I/O
packages/core/src/permissions.ts, task.ts   Read/Prepare/Execute levels, pending actions, tasks
packages/orchestration/  AgentProvider interface, capability registry, project roots, handoffs
packages/integrations/claude-code/   Hook payload → AgentEvent; settings.json merge; `claude -p` driver
packages/integrations/codex/         app-server message → AgentEvent; app-server JSON-RPC driver
packages/integrations/slack/         Slack MCP client, OAuth (PKCE), reader, task extraction
packages/voice/     Voice intents, rules parser, conversation context, spoken responses
scripts/            bootstrap, hook installers, demo events, K10 install + release bundle
docs/               STATE, BACKLOG, ARCHITECTURE, DECISIONS, ROADMAP, SESSION_HANDOFF, integrations/
```

Dependency direction: `apps/*` → `integrations/*` → `orchestration` → `core`. `core` imports
nothing internal. Integrations never import the server. The core never knows agent-specific
payload shapes. Provider-specific logic lives only in its integration package (a driver); the
server talks to agents through `AgentProvider` and capabilities through the registry.

## Commands

```bash
pnpm install            # deps (Node >= 24, pnpm 10)
pnpm bootstrap          # create .env with device token, migrate DB (idempotent)
pnpm dev                # server + dashboard on http://localhost:7420, restarts on change
pnpm demo               # post fake events to a running server
pnpm test               # vitest (TS)        pnpm test:k10   # python unittest (K10 logic)
pnpm typecheck          # tsc, no emit       pnpm lint       # eslint + prettier --check
pnpm format             # prettier --write   pnpm check      # all of the above
pnpm db:migrate         # apply SQL migrations in apps/server/migrations
pnpm hooks:install      # add Claude Code hooks to ~/.claude/settings.json (backup first)
pnpm codex-hooks:install # add Codex hooks to ~/.codex/hooks.json (backup first)
pnpm k10:install        # write apps/k10-alt/config.py, copy the client to a USB K10 (mpremote)
pnpm k10:preview        # generate the Beacon gallery and classic comparison
pnpm k10:bundle         # dist/vibeos-k10-v<version>.zip, the K10 release asset
```

TypeScript runs directly via Node type stripping — no build step, no `dist/`. Import local files
with the `.ts` extension. Only erasable syntax: no `enum`, no `namespace`, no parameter properties.

## Conventions

- TypeScript strict, ESM, `import type` for types. Small modules; pure functions where possible.
- Validate all external input at the boundary (zod in core/integrations, never trust payloads).
- New agent = new package in `packages/integrations/<agent>` exporting a pure `normalize*()`
  function plus fixtures of **real** payloads. Map onto existing `EVENT_TYPES`; extending the
  normalized model is an architecture change (see below).
- Status/attention semantics live only in `packages/core/src/reducer.ts`.
- DB changes: add `apps/server/migrations/NNN_name.sql`. Never edit an applied migration.
- Dashboard: plain JS with `// @ts-check` + JSDoc types; build DOM with `h()`, never `innerHTML`.
- K10: MicroPython-compatible Python only. Hardware calls only in `main.py`; state in `ui.py`,
  layout in `view.py` (both pure, CPython-tested). Two soft keys, only hold B sends. Touch is
  classic-only. Workflow, firmware facts, preview: `.claude/skills/k10-ui/SKILL.md`.

## Testing

- Every behavior change gets a test next to the code (`*.test.ts`) or in `apps/server/test/`.
- Integration mappings are tested against captured real payloads in `fixtures/` (sanitize paths,
  ids, prompts first). Payloads written from docs only must be labeled as such.
- Run `pnpm check` (or the relevant subset) before declaring work done. Report per-stage results.
  Never claim tests passed without running them. Say explicitly what was not verified
  (e.g. "not tested on K10 hardware").

## Security (non-negotiable)

- Server binds `127.0.0.1` by default. Non-local requests need `Authorization: Bearer
$VIBEOS_DEVICE_TOKEN`; the hook endpoint is loopback-only; Host header is checked (DNS rebinding).
- Never expose shell execution or arbitrary commands through any API. The one exception is the
  confirmed, fixed `agent.open_terminal` resume command (ADR-023); request text never reaches it.
- Never auto-approve agent actions. Approval/control features require an explicit design in
  `docs/DECISIONS.md` first, with per-action user confirmation on a trusted surface.
- Execute-level capabilities (starting/messaging/interrupting agents, handoffs, approval
  decisions) are only _proposed_; they run after confirmation on the local dashboard or the K10
  button (ADR-017). A spoken "yes" never confirms. Resolve params at proposal time. A Claude
  permission prompt is decided only by a K10 B hold on its confirm screen or a dashboard click
  (ADR-040).
- Agents only run inside `VIBEOS_PROJECT_ROOTS`. Agent processes never inherit `VIBEOS_*` or
  `SLACK_*` env vars. Never allow `bypassPermissions`.
- External integrations are read-only unless an ADR says otherwise (Slack: ADR-019). Never send
  messages or create external items automatically. OAuth tokens stay in `data/secrets/` (0600)
  and are never returned by any API or sent to the K10.
- Observation hook endpoints (`/hooks/claude-code`, `/hooks/codex`) must always reply `204` with
  an empty body (a JSON body is a decision). Only two may return a body, and only what a person
  decided on the K10/dashboard: `/hooks/claude-code/ask` (an `AskUserQuestion` answer, ADR-015)
  and `/hooks/claude-code/permission` (allow/deny for that one tool call, ADR-040). Never
  `updatedPermissions`, rules, "always allow" or a mode change; a timeout never decides.
  `/hooks/claude-code/status` is a status line, not a hook: it answers the text it prints (ADR-028).
- Store minimal, truncated, redacted payloads. Never commit `.env`, `data/`, `apps/k10/config.py`,
  `apps/k10-alt/config.py`, tokens, API keys, personal data, or captured session contents.

## Changing architecture

- Do not silently change decisions recorded in `docs/DECISIONS.md`. To change one, add a new ADR
  that supersedes it, and update `docs/ARCHITECTURE.md` in the same change.
- No new runtime dependency without a concrete reason stated in the commit/ADR. Prefer Node
  built-ins. No Docker, Redis, queues, microservices, ORMs, or frontend frameworks without an ADR.
- No speculative abstractions: build the second adapter before generalizing the first.

## Keeping docs current (part of "done")

- `docs/BACKLOG.md`: update task status when you start/finish; add discovered tasks with IDs.
- `docs/STATE.md`: update when a milestone or the "next task" changes. Keep it under ~60 lines.
- `docs/SESSION_HANDOFF.md`: overwrite at the end of a significant session (what/changed/tested/
  issues/exact next step).
- Don't create new docs that duplicate existing ones; edit the existing file.

## Git

- Small, focused commits; subject ≤ 72 chars, imperative. One task (backlog ID) per commit when
  practical, e.g. `VOS-012: add Codex app-server client`.
- Never commit secrets or local data. Never force-push `main`.
