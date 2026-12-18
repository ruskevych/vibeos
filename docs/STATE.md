# State — 2026-12-18

**Status:** MVP vertical slice works (Claude Code hooks → server → SQLite → dashboard + K10 API).
Branch `worktree-voice-orchestration` adds agent orchestration, confirmed actions, tasks, Slack
(read-only) and the voice gateway (VOS-040..047). Not yet merged with VOS-013 work on `main`.

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress ·
M4 ✅ basic · M5 drafted, not on hardware · M7 built (partly verified) · M8 server side built.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
- `pnpm hooks:install` connects Claude Code (all new sessions).
- K10 endpoint `GET /api/device/summary` with bearer token.
- Agent control (set `VIBEOS_PROJECT_ROOTS`): propose start/message/interrupt/handoff/approval →
  confirm on dashboard or K10 A button → runs. Verified live once with `claude -p`.
- Tasks: create (dedup), approve/reject; Slack triage → proposed tasks with permalinks.
- Voice: `/api/voice/converse` (context, follow-ups, corrections), `/audio` (needs
  `VIBEOS_STT_COMMAND`), `/tts` (macOS `say`). Dashboard has a text box for it.

**Known limitations**

- Slack: never connected live; tool-result format assumed (fails loudly) — VOS-048/049.
- Codex driver: mocked tests only; Codex not installed here — VOS-050.
- `SessionStart` did not fire for http hooks in headless mode (Claude Code 2.1.170).
- PermissionRequest/Notification/StopFailure mappings not yet checked against live payloads.
- K10 code never run on a device; no documented MicroPython ASR/TTS/audio upload (VOS-022).
- Claude permission prompts can't be answered from VibeOS (`-p` reports denials).
- No event retention; sessions without SessionEnd go inactive only after 2h.

**Blockers:** VOS-011 waits for real permission/notification payloads. VOS-013/050 need Codex
installed + logged in. VOS-049 needs a Slack app. VOS-020 needs the physical K10.

**Next recommended task:** merge this branch with the VOS-013 work (expect conflicts in
`apps/server/src/app.ts`, `packages/integrations/codex/*`, `pnpm-lock.yaml`,
`apps/server/test/server.test.ts`; swap Slack's local `redact` for core's), then VOS-049 → VOS-048.
