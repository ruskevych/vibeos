# VibeOS

A local-first command center for AI coding agents. VibeOS watches your **Claude Code** and
**Codex** sessions on your Mac, works out which ones need you, and shows it on a web dashboard and
on a **UNIHIKER K10** desk device.

- What are my agents doing? · Who needs my attention? · What should I do next?
- Everything runs locally. No cloud, no accounts. Data stays in `data/vibeos.db`.

## Requirements

Node.js ≥ 24, pnpm 10, macOS (Linux works for the server). Python 3 only for K10 logic tests.

## Quick start

```bash
pnpm install
pnpm bootstrap      # creates .env (random device token) and the SQLite DB
pnpm dev            # http://localhost:7420
```

Try it without agents:

```bash
pnpm demo
```

Connect Claude Code (edits `~/.claude/settings.json` non-destructively, with a backup):

```bash
pnpm hooks:install
```

New Claude Code sessions now appear live. Remove with `pnpm hooks:uninstall`.
Codex support is in progress — see `docs/integrations/codex.md`.
K10 setup: `apps/k10/README.md`.

## Commands

| Command                                                      | What it does                                  |
| ------------------------------------------------------------ | --------------------------------------------- |
| `pnpm dev` / `pnpm start`                                    | Server + dashboard (dev restarts on change)   |
| `pnpm check`                                                 | typecheck + lint + tests (TS and K10 Python)  |
| `pnpm test` · `pnpm typecheck` · `pnpm lint` · `pnpm format` | Individual checks                             |
| `pnpm db:migrate`                                            | Apply SQL migrations                          |
| `pnpm hooks:install [--settings f] [--dry-run]`              | Install Claude Code hooks                     |
| `pnpm codex-hooks:install [--hooks-file f] [--dry-run]`      | Install Codex hooks (then trust via `/hooks`) |
| `pnpm demo`                                                  | Post fake events to a running server          |

## Configuration (`.env`, gitignored)

| Variable              | Default          | Notes                                                     |
| --------------------- | ---------------- | --------------------------------------------------------- |
| `VIBEOS_HOST`         | `127.0.0.1`      | Set `0.0.0.0` only for the K10; then a token is mandatory |
| `VIBEOS_PORT`         | `7420`           | Re-run `pnpm hooks:install` after changing                |
| `VIBEOS_DB_PATH`      | `data/vibeos.db` |                                                           |
| `VIBEOS_DEVICE_TOKEN` | generated        | Bearer token for non-local clients                        |

## Security

Binds to localhost by default; remote clients need the bearer token; the hook endpoint is
loopback-only and can never block or steer Claude Code; no API runs commands or approves agent
actions. Details: `docs/ARCHITECTURE.md#security-model`.

## Developing with AI agents

This repo is built by Claude Code and Codex. Agents start with `AGENTS.md` and `docs/STATE.md`,
take the next task from `docs/BACKLOG.md`, and leave `docs/SESSION_HANDOFF.md` for the next agent.
In Claude Code: `/next-task` and `/handoff`.
