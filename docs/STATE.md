# State — 2026-12-19

**Status:** MVP vertical slice works (Claude Code hooks → server → SQLite → dashboard + K10 API).
Codex hooks adapter built (VOS-013). Agent orchestration, confirmed actions, tasks, Slack
(read-only) and the voice gateway (VOS-040..047) are on `main`. Open-source prep: public README +
renders (VOS-059/073/074), MIT `LICENSE` (VOS-060), sanitize pass (VOS-061); public on GitHub since
VOS-060. One device design: the [all-in-one case](../hardware/k10-allinone/README.md) (VOS-071),
shown in every render; Blender checks only, not printed. The v0.2.0 pre-release ships Beacon in
the K10 ZIP. Landing page in `site/` (VOS-064) is live at https://ruskevych.github.io/vibeos/.

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress (hooks
adapter built; VOS-028, VOS-014) · M4 ✅ basic · M5 on hardware, partly verified · M7 built (partly
verified) · M8 server side built. See `docs/ROADMAP.md`.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
  Terminal-style UI since VOS-035 (ADR-021): "needs you" queue with a keyboard question picker,
  sessions, tabs activity/tasks/system, prompt + status line.
- [Beacon](k10-alt-ui.md) (VOS-067/069, ADR-025) is the default for `pnpm k10:install` and
  `pnpm k10:bundle`. Hold A to leave, hold B to send. Voice, shake and chirp are opt-in.
  `pnpm k10:preview` renders Beacon and compares it with the classic client in `apps/k10/`.
  K10 0.9.8 boot, offline/live Home, token auth and A/B navigation to Details work (VOS-020).
- Robot mascot "vibo" (VOS-052, ADR-022):
  Blender-built head in `assets/robot/`, mood-driven pixel face on the dashboard (buddy card,
  header, prompt, question boxes) and on K10 Home (pixel rectangles).
- Landing page: `python3 -m http.server -d site`; data in `site/content/*.js`, how-to in
  `site/README.md`; keep its feature statuses in step with this file.
- `pnpm hooks:install` connects Claude Code; `pnpm codex-hooks:install` connects Codex.
- K10 endpoint `GET /api/device/summary` with bearer token; lists only relevant sessions
  (VOS-083, ADR-034): needs-you always, otherwise 30 min (working) / 15 min (other) after activity.
- Agent control (set `VIBEOS_PROJECT_ROOTS`): propose start/message/interrupt/handoff/approval →
  confirm on dashboard or K10 hold B → runs. Verified live once with `claude -p`.
- Session detail: copyable resume command (VOS-053) and "open in terminal" (VOS-054, ADR-023,
  confirmed action; needs `VIBEOS_PROJECT_ROOTS`, macOS).
- Tasks: create (dedup), approve/reject; Slack triage → proposed tasks with permalinks.
- Talk (ADR-043, VOS-094): on Details select Talk, hold B, speak, let go → "Send prompt?" →
  hold B sends. Records into RAM; seen working on the K10 2026-12-19.
- Voice: `/api/voice/converse` (context, follow-ups, corrections), `/audio` (needs
  `VIBEOS_STT_COMMAND`), `/tts` (macOS `say`); `/api/voice/intent` stays read-only.
- `hooks:install --next-prompt` (ADR-036): Claude's `Next:` on K10 Details.
  A cycles actions (ADR-038). On Send suggestion, tap B to review, then hold B to send.
- Agent questions (ADR-015, opt-in `pnpm hooks:install --answers`): Claude `AskUserQuestion` can be
  answered from the K10 (options, hold-B confirm) or the dashboard (options + free text); no
  answer within `VIBEOS_ANSWER_WINDOW_SECONDS` → Claude asks in the terminal. Live-verified via
  `claude -p`. Codex questions are not answerable (no hook can; app-server path is VOS-033).

**Known limitations**

- Slack: never connected live; tool-result format assumed (fails loudly) — VOS-048/049.
- Codex: hooks work end to end with `codex exec`; tool/permission/Stop payloads docs-only
  (VOS-028). App-server driver mocked tests only (VOS-050).
- `SessionStart` did not fire for http hooks in headless mode (Claude Code 2.1.170).
- Claude PermissionRequest/Notification/StopFailure mappings not checked against live payloads.
- Claude permission prompts: opt-in `hooks:install --approvals` (ADR-040, VOS-091) allows/denies
  from the K10 (review + hold B) or dashboard; Allow seen working from the K10 in a desktop-app
  session, Deny not yet tried there. Without it they stay terminal-only (`-p` reports denials).
- K10 panel shows bright blue for navy. [Hardware checks](../apps/k10-alt/README.md#firmware-and-verification) remain (VOS-020/022).
- Answer hook not yet tried in an interactive terminal: the terminal likely waits while the hook
  is held (VOS-034). Codex questions are not answerable via hooks (app-server path: VOS-033).
- No event retention; sessions without SessionEnd go inactive only after 2h (the K10 hides them sooner).

**Blockers:** VOS-011 waits for real Claude notification/failure payloads. VOS-028/050: Codex
is in use (ChatGPT app) but VibeOS hooks are not installed yet (`pnpm codex-hooks:install`, then
trust them). VOS-049 needs a Slack app.

**Next recommended task:** VOS-020 long-title photos, then VOS-034 (interactive answer hook), VOS-049 → VOS-048
(Slack) or VOS-028 (real Codex install). Without the user: VOS-051.
