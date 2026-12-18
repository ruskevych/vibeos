---
name: handoff
description: End-of-session update of docs/SESSION_HANDOFF.md, docs/STATE.md and docs/BACKLOG.md so another agent can resume.
---

1. Overwrite `docs/SESSION_HANDOFF.md` using its existing headings: what was implemented, what
   changed (files/areas), what was tested (commands + real results; what was NOT verified),
   outstanding issues, the exact next step. K10 work: say what was not verified on hardware and
   keep `apps/k10/README.md` "API assumptions" current (see `.claude/skills/k10-ui/SKILL.md`).
2. Sync task statuses in `docs/BACKLOG.md`; add any discovered tasks with new IDs.
3. Update `docs/STATE.md` if status, milestone, blockers or the next task changed. Keep it short.
4. Do not duplicate content between these files; link instead.
