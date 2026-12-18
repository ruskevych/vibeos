# State — 2026-12-18

**Status:** MVP vertical slice works (Claude Code hooks → server → SQLite → dashboard + K10 API).
Codex hooks adapter built (VOS-013). Branch `worktree-voice-orchestration` adds agent
orchestration, confirmed actions, tasks, Slack (read-only) and the voice gateway (VOS-040..047)
and has `main` (VOS-013) merged in; not yet merged back into `main`.

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress (hooks
adapter built; VOS-028, VOS-014) · M4 ✅ basic · M5 drafted, not on hardware · M7 built (partly
verified) · M8 server side built. See `docs/ROADMAP.md`.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
- `pnpm hooks:install` connects Claude Code; `pnpm codex-hooks:install` connects Codex.
- K10 endpoint `GET /api/device/summary` with bearer token.
- Agent control (set `VIBEOS_PROJECT_ROOTS`): propose start/message/interrupt/handoff/approval →
  confirm on dashboard or K10 A button → runs. Verified live once with `claude -p`.
- Tasks: create (dedup), approve/reject; Slack triage → proposed tasks with permalinks.
- Voice: `/api/voice/converse` (context, follow-ups, corrections), `/audio` (needs
  `VIBEOS_STT_COMMAND`), `/tts` (macOS `say`); `/api/voice/intent` stays read-only.

**Known limitations**

- Slack: never connected live; tool-result format assumed (fails loudly) — VOS-048/049.
- Codex: hooks work end to end with `codex exec`; tool/permission/Stop payloads docs-only
  (VOS-028). App-server driver mocked tests only (VOS-050).
- `SessionStart` did not fire for http hooks in headless mode (Claude Code 2.1.170).
- Claude PermissionRequest/Notification/StopFailure mappings not checked against live payloads.
- Claude permission prompts can't be answered from VibeOS (`-p` reports denials).
- K10 code never run on a device; no documented MicroPython ASR/TTS/audio upload (VOS-022).
- No event retention; sessions without SessionEnd go inactive only after 2h.

**Blockers:** VOS-011 waits for real Claude permission/notification payloads. VOS-028/050 need
Codex installed + logged in. VOS-049 needs a Slack app. VOS-020 needs the physical K10.

**Next recommended task:** merge this branch into `main`; then VOS-049 → VOS-048 (Slack, with
the user) or VOS-028 (real Codex install, with the user). Without the user: VOS-051.
