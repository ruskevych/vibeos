# Session handoff — 2026-12-18 (VOS-035 terminal-style UI rework)

Branch `claude/ui-rework-7f5d32` (worktree), based on `main` at da26113. Not pushed, not merged.

## What changed

- **Dashboard** (`apps/dashboard/public/`), ADR-021 supersedes ADR-008's "3 files":
  - `app.js`: state, WS, layout. Left: "needs you" (question boxes, pending actions with
    confirm/cancel, attention lines with answer/dismiss, proposed tasks with approve/reject), then
    sessions (one line each, ended folded). Right: tabs `activity · tasks · system` (system is new
    and uses `/api/system`), replaced by the session detail (fetches `/api/sessions/:key` for its
    events) while a session is selected. Bottom: `❯` prompt (`/api/voice/converse`) and a status
    line. Keys: `j/k` sessions, `esc` close, `a/t/s` tabs, `/` prompt, `?` help.
  - `question.js`: AskUserQuestion picker (tabs per question + Submit step, `❯` cursor, numbered
    options, free-text row). Keys 1-9, ↑↓, ←→/Tab, Space, Enter, Esc twice = answer in terminal.
    Progress survives live updates (per-id state).
  - `panels.js` (activity/tasks/system/detail), `dom.js` (`h()`, `fill()`, `post/get`, buttons).
  - `apps/server/src/dashboard.ts`: allowlist adds `/dom.js`, `/panels.js`, `/question.js`.
- **K10** (`apps/k10/ui.py`, `main.py` drawing only): home list (status line, sessions with a
  question first, then server order, then `= System`); detail/question/system are lists too.
  A down, hold A up, B pick, hold B = send answer (confirm screen) or dismiss (detail). Pending
  action stays modal (A confirm, B cancel). Cursor follows the session key across polls. `render()`
  now returns `(title, lines, (hint, color))`; `main.py` draws the hint at y=294. Palette matches
  the dashboard. README controls rewritten; `docs/integrations/voice.md` button column updated.
- No server API changes. New server test: dashboard allowlist serves every imported module.

## Tested

- `pnpm check`: typecheck ok · eslint + prettier ok · vitest 133/133 (15 files) · K10 unittest
  30/30 (navigation, scrolling, fit-to-screen, questions, voice, pending action).
- Browser pane against a scratch server (port 7431, scratch DB, `VIBEOS_ANSWER_WINDOW_SECONDS=240`,
  temporary launch.json entry, reverted): empty state, `pnpm demo --port 7431` busy state, held
  question from the docs fixture answered by keyboard (option, free text, multi-select) → hook got
  `answers` (200 body); Esc Esc release → hook got 204; pending action (POST
  `/api/agents/claude-code/sessions`) shown and cancelled; session detail + dismiss; system tab;
  prompt reply; narrow width (420 px). Screenshots in the side-session notes folder
  (`ui-rework-screens/`). The live 7420 server and its DB were not touched.
- K10 screens rendered as text from the scratch server's real `/api/device/summary`.
- NOT tested: K10 hardware (fonts, row heights, the hint row position, button timing); Slack
  connected state in the tasks tab (no Slack app); dashboard in browsers other than the pane's.

## Issues / notes

- After a dashboard answer the session keeps `input` attention until the agent's next event
  (reducer behavior, unchanged); in a real run PostToolUse follows immediately.
- K10 cursor is color-only; an inverse highlight bar needs a verified `screen` rect call (VOS-020).
- Earlier outstanding items still apply: "Prompt is too long" after live `claude -p` answer runs
  (not investigated); `--answers` not installed in the user's settings.

## Exact next step

Review the UI with the user (merge `claude/ui-rework-7f5d32` into `main`, restart the 7420
server). Then, with the user: VOS-034, VOS-049 → VOS-048, or VOS-028. Without the user: VOS-051.
