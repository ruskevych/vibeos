# State — 2026-12-18

**Status:** MVP vertical slice works: Claude Code hooks → server → SQLite → dashboard (live WS)
and K10 summary API. Verified end to end with a real `claude -p` session.

**Milestones:** M0 ✅ · M1 ✅ · M2 ≈ (interactive payloads pending) · M3 in progress (verified mapper, ADR-014) ·
M4 basic ✅ · M5 drafted, not on hardware · M8 voice started. See `docs/ROADMAP.md`.

**Current milestone:** M3 Codex (hooks adapter built; VOS-028 real-install check, VOS-014 client); M2 closes with VOS-011. M8 voice foundation done.

**Works today**

- `pnpm dev` → http://localhost:7420 dashboard; `pnpm demo` fills it with fake sessions.
- `pnpm hooks:install` connects Claude Code (all new sessions).
- K10 endpoint `GET /api/device/summary` with bearer token.
- Voice: `POST /api/voice/intent` answers normalized intents or transcripts (read-only).
- Agent questions (ADR-015, opt-in `pnpm hooks:install --answers`): Claude `AskUserQuestion` can be
  answered from the K10 (options, hold-B confirm) or the dashboard (options + free text); no
  answer within `VIBEOS_ANSWER_WINDOW_SECONDS` → Claude asks in the terminal. Live-verified via
  `claude -p`. Codex questions are not answerable (no hook can; app-server path is VOS-033).

**Known limitations**

- `SessionStart` did not fire for http hooks in headless mode (Claude Code 2.1.170).
- PermissionRequest/Notification/StopFailure mappings not yet checked against live payloads.
- Codex: hooks adapter (`/hooks/codex`, `pnpm codex-hooks:install`) works end to end with
  `codex exec`; tool/permission/Stop payloads docs-only. App-server mapper verified; no client.
- K10 code never run on a device; K10 API details partly inferred from examples.
- Answer hook not yet tried in an interactive terminal: the terminal likely waits while the hook
  is held (VOS-034). Tool permissions are never answered from VibeOS (VOS-030).
- Voice: official K10 docs have no MicroPython ASR/TTS API, so on-device voice is not wired
  (VOS-022 probe → VOS-023 platform decision). Responses show on screen; buttons cover all commands.
- No event retention; sessions without SessionEnd go inactive only after 2h.

**Blockers:** VOS-011 in progress — hooks installed, raw capture on, waiting for real permission/notification/failure payloads.
VOS-028 needs Codex installed, logged in and the hooks trusted on this Mac. VOS-020 needs the physical K10.

**Next recommended task:** VOS-034 or VOS-028 with the user (interactive Claude answer hook; real
Codex install), else VOS-014 (app-server client, then VOS-033).
