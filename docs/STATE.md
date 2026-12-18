# State — 2026-12-18

**Status:** MVP vertical slice works: Claude Code hooks → server → SQLite → dashboard (live WS)
and K10 summary API. Verified end to end with a real `claude -p` session.

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress (verified mapper, ADR-014) ·
M4 basic ✅ · M5 drafted, not on hardware · M8 voice started. See `docs/ROADMAP.md`.

**Current milestone:** M3 Codex (VOS-013 hooks adapter); M2 closes with VOS-011. M8 voice foundation done.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
- `pnpm hooks:install` connects Claude Code (all new sessions).
- K10 endpoint `GET /api/device/summary` with bearer token.
- Voice: `POST /api/voice/intent` answers normalized intents or transcripts (read-only).

**Known limitations**

- `SessionStart` did not fire for http hooks in headless mode (Claude Code 2.1.170).
- PermissionRequest/Notification/StopFailure mappings not yet checked against live payloads.
- Codex: mapper verified against Codex 0.179.0 schema + live app-server; no client/hook adapter
  yet; Codex hooks behavior docs-verified only (needs an authenticated session).
- K10 code never run on a device; K10 API details partly inferred from examples.
- Voice: official K10 docs have no MicroPython ASR/TTS API, so on-device voice is not wired
  (VOS-022 probe → VOS-023 platform decision). Responses show on screen; buttons cover all commands.
- No event retention; sessions without SessionEnd go inactive only after 2h.

**Blockers:** VOS-011 in progress — hooks installed, raw capture on, waiting for real permission/notification/failure payloads.
VOS-013 live verification needs Codex installed + logged in on this Mac. VOS-020 needs the physical K10.

**Next recommended task:** VOS-013 — Codex hooks adapter (code + tests now; live capture once
Codex is installed and logged in).
