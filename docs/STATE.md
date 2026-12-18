# State — 2026-12-18

**Status:** MVP vertical slice works (Claude Code hooks → server → SQLite → dashboard + K10 API).
Codex hooks adapter built (VOS-013). Agent orchestration, confirmed actions, tasks, Slack
(read-only) and the voice gateway (VOS-040..047) are on `main`. Open-source prep: public README +
renders (VOS-059), MIT `LICENSE` (VOS-060), sanitize pass (VOS-061); public on GitHub since VOS-060.
Release v0.1.0 (pre-release, K10 zip) is out. Landing page in `site/` (VOS-064), deployed by
`.github/workflows/pages.yml` once merged and Pages is enabled (not yet).

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress (hooks
adapter built; VOS-028, VOS-014) · M4 ✅ basic · M5 drafted, not on hardware · M7 built (partly
verified) · M8 server side built. See `docs/ROADMAP.md`.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
  Terminal-style UI since VOS-035 (ADR-021): "needs you" queue with a keyboard question picker,
  sessions, tabs activity/tasks/system, prompt + status line.
- K10 pocket controller (VOS-055, ADR-024; grid VOS-058; release polish VOS-065): robot + "needs
  you" card, two soft keys (A move/leave, B pick, only hold B sends), Confirm/Question/Session/
  System/Voice screens, dirty-rect painter, opt-in push-to-talk and touch (stock K10 has no touch
  panel). Preview: `python3 apps/k10/tools/preview.py`. Skill: `.claude/skills/k10-ui`.
- [Beacon](k10-alt-ui.md) (VOS-067) is a separate K10 alternative. Generate the side-by-side
  comparison with `python3 apps/k10-alt/tools/preview.py`. Stock install unchanged.
- Robot mascot "vibo" (VOS-052, ADR-022):
  Blender-built head in `assets/robot/`, mood-driven pixel face on the dashboard (buddy card,
  header, prompt, question boxes) and on K10 Home (rects, ASCII fallback). Not run on hardware.
- Landing page: `python3 -m http.server -d site`; data in `site/content/*.js`, how-to in
  `site/README.md`; keep its feature statuses in step with this file.
- `pnpm hooks:install` connects Claude Code; `pnpm codex-hooks:install` connects Codex.
- K10 endpoint `GET /api/device/summary` with bearer token.
- Agent control (set `VIBEOS_PROJECT_ROOTS`): propose start/message/interrupt/handoff/approval →
  confirm on dashboard or K10 hold B → runs. Verified live once with `claude -p`.
- Session detail: copyable resume command (VOS-053) and "open in terminal" (VOS-054, ADR-023,
  confirmed action; needs `VIBEOS_PROJECT_ROOTS`, macOS).
- Tasks: create (dedup), approve/reject; Slack triage → proposed tasks with permalinks.
- Voice: `/api/voice/converse` (context, follow-ups, corrections), `/audio` (needs
  `VIBEOS_STT_COMMAND`), `/tts` (macOS `say`); `/api/voice/intent` stays read-only.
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
- Claude permission prompts can't be answered from VibeOS (`-p` reports denials).
- K10 code never run on a device; text widths are budgets, push-to-talk unverified (VOS-020/022).
- Answer hook not yet tried in an interactive terminal: the terminal likely waits while the hook
  is held (VOS-034). Codex questions are not answerable via hooks (app-server path: VOS-033).
- No event retention; sessions without SessionEnd go inactive only after 2h.

**Blockers:** VOS-011 waits for real Claude permission/notification payloads. VOS-028/050 need
Codex installed + logged in. VOS-049 needs a Slack app. VOS-020 needs the physical K10.

**Next recommended task:** with the user: VOS-034 (interactive answer hook), VOS-049 → VOS-048
(Slack) or VOS-028 (real Codex install). Without the user: VOS-051.
