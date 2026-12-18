# CLAUDE.md

@AGENTS.md

Everything general is in `AGENTS.md` (imported above). Claude Code–specific notes only:

- Start by reading `docs/STATE.md`. The `/next-task` skill runs the standard pick-up workflow;
  `/handoff` runs the end-of-session documentation update.
- Do not run `pnpm hooks:install` against the user's real `~/.claude/settings.json` without asking —
  it changes global config. For tests, use `--settings <temp file>` with `claude -p --settings`.
- Preview: `.claude/launch.json` defines the `vibeos` server (port 7420) for the browser pane.
- Prefer targeted reads over Explore/Agent sweeps; the module map is in `docs/ARCHITECTURE.md`.
- VibeOS can itself spawn `claude -p` (orchestration driver). When testing that locally, point
  `VIBEOS_PROJECT_ROOTS` at a scratch folder and use a separate `VIBEOS_DB_PATH`/port so a
  running dev server and its data are not touched.
