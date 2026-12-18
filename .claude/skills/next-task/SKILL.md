---
name: next-task
description: Pick up the next VibeOS task from docs/STATE.md and docs/BACKLOG.md and implement it following AGENTS.md.
---

1. Read `docs/STATE.md`. Read `docs/BACKLOG.md` only down to the first eligible task: highest
   priority `todo` whose dependencies are `done` (or the task the user named).
2. Mark it `in-progress` in `docs/BACKLOG.md`.
3. Read only the files the task touches (module map: `docs/ARCHITECTURE.md`). For anything in
   `apps/k10/` (screens, input, robot, device API) follow `.claude/skills/k10-ui/SKILL.md`.
4. Implement the smallest change that meets the acceptance criteria. Add/adjust tests.
5. Run `pnpm check` (or the relevant subset) and report each stage's real result.
6. Mark the task `done` (or note what is left), update `docs/STATE.md` if the milestone or next
   task changed, and propose a commit message `VOS-NNN: ...`.
