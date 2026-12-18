# Session handoff — 2026-12-18 (voice foundation, Claude Code)

## Implemented

- Claude Code hooks installed globally (user-approved), raw capture on (`VIBEOS_CAPTURE_DIR`).
- Voice (M8) foundation per user request: `packages/voice` (8 normalized intents, rules parser,
  TTS-friendly responses), `POST /api/voice/intent`, K10 `voice.py` (offline command table +
  dispatcher), focus/mute state, hold-A = previous session, hold-B mute/focus, on-screen
  response line, focus-aware LEDs, `apps/k10/tools/probe.py`. CI actions bumped to Node 24 majors.

## Key finding

Official K10 docs document **no MicroPython speech recognition or TTS**. ASR is documented for
Arduino and Mind+ only; TTS only as a Mind+ block. Nothing calls a speech API yet (ADR-013).

## Tested

- `pnpm check`: typecheck, lint, vitest (voice parser/responses, voice endpoint incl. auth and
  "never executes instructions"), K10 unittest (voice table, local commands, button fallback,
  focus LEDs) — passing at commit time.
- Live: K10 Python client (CPython) → running server: summary GET, voice intents, empty-body dismiss.
- NOT tested: anything on K10 hardware; speech recognition/TTS (no API); Mode B audio.

## Outstanding

- VOS-011 still waiting for interactive permission/notification/failure payloads (captures so far:
  PreToolUse, PostToolUse, Stop, UserPromptSubmit only).
- VOS-023 needs a user decision once the probe has run (Arduino vs MicroPython for voice).

## Exact next step

With the K10 on hand: VOS-020 bring-up and VOS-022 probe (same session). Without it: VOS-012
(install Codex, generate app-server types).
