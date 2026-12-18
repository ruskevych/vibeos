# Contributing to VibeOS

Thanks for helping. Contributions that help most:

- **New agent integrations** (a `normalize*()` function plus real, sanitized payload fixtures);
- **Captured hook payloads** for events we only know from docs (see `docs/STATE.md`, "Known
  limitations");
- **K10 hardware reports**: what works on a real device, font widths, timings;
- **Printed case reports and photos** for `hardware/k10-enclosure/`.

## Before you start

- Read [`AGENTS.md`](AGENTS.md). It is short and holds the conventions, the module layout and the
  security rules that every change must keep. It applies to people and coding agents alike.
- Check [`docs/BACKLOG.md`](docs/BACKLOG.md) for an existing task, and
  [`docs/DECISIONS.md`](docs/DECISIONS.md) before changing behaviour a decision covers. Changing a
  recorded decision needs a new ADR that supersedes it.
- For anything bigger than a small fix, open an issue first so we can agree on the approach.

## Setup

```bash
pnpm install     # Node >= 24, pnpm 10
pnpm bootstrap   # creates .env and the SQLite DB
pnpm dev         # http://localhost:7420
pnpm demo        # fake events for the dashboard
```

TypeScript runs directly through Node's type stripping: no build step. K10 code is
MicroPython-compatible Python, tested under CPython; `.claude/skills/k10-ui/SKILL.md` explains the
off-device preview.

To try the hook installers without touching your real agent config, use `--dry-run`.

## Making a change

- Every behaviour change gets a test, next to the code (`*.test.ts`), in `apps/server/test/`, or in
  `apps/k10/tests/`.
- Integration mappings are tested against **real** captured payloads in `fixtures/`. Sanitize them
  first: replace paths, ids, prompts, tool output and anything personal. Payloads written from docs
  must say so in the file name (e.g. `*.from-docs.json`).
- No new runtime dependency without a stated reason. Prefer Node built-ins.
- Run everything before opening a PR:

  ```bash
  pnpm check       # typecheck, eslint + prettier, vitest, K10 tests
  ```

  `pnpm format` fixes formatting.

- Never commit `.env`, `data/`, `apps/k10/config.py`, tokens, or captured session contents.

## Commits and pull requests

- Small, focused commits; imperative subject of at most 72 characters. If the work has a backlog
  ID, prefix it: `VOS-012: add Codex app-server client`.
- In the PR, say what you tested and what you could not (for example "not tested on K10
  hardware").
- Update `docs/BACKLOG.md` when you finish a task; update `docs/ARCHITECTURE.md` when you change
  module boundaries.

## Working with coding agents

This repository is developed mostly by AI coding agents, and agent-written PRs are welcome. The
agent starts from `AGENTS.md` and `docs/STATE.md`; in Claude Code, `/next-task` and `/handoff` run
that loop. You are responsible for what you submit: review the diff and make sure the tests ran.

## Security issues

Do not open a public issue for a vulnerability. See [`SECURITY.md`](SECURITY.md).

## Code of conduct

Taking part in this project means following the [Code of Conduct](CODE_OF_CONDUCT.md).
