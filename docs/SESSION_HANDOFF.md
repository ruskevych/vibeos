# Session handoff — 2026-12-18 (VOS-055 K10 UI overhaul)

Branch `claude/k10-ui-overhaul-524703` (worktree) on top of `main` (VOS-054). Not pushed, not
merged.

## What changed

- **Hardware facts** (`apps/k10/README.md` "API assumptions"), checked against DFRobot's
  `K10_Micropython` source (v0.9.8 vs `main`), wiki and product page: 240×320 ILI9341, **no touch
  panel and no touch API**; `draw_text` clears a strip to the right screen edge; `show_bg` erases
  nothing; fonts 16 (12 px proportional chip glyphs) and 24, no ✓ ✗ ❯; `mic.recode_sys` writes a
  WAV; the `asr` module is Chinese-only and undocumented.
- **ADR-024** (`docs/DECISIONS.md`): the K10 is its own tier, a pocket controller. Two soft keys
  on every screen; only hold B sends; A+B tap = talk, A+B hold = touch lock; touch is a flag and
  starts locked; target rules; rendering/smoothness budget. The K10 action confirm moved from
  "press A" (ADR-017) to "hold B" (stricter), and A now cancels.
- **K10 code** (`apps/k10/`): `ui.py` (state, `Keys` with chords, `Touch`, `anim`, `mood_line`),
  new `view.py` (display list per screen + `Painter`: dirty regions, damage from text strips, one
  `show_draw()` per frame), new `faces.py` (faces copy; ASCII fallback dropped), `main.py`
  (callbacks only record edges; touch via optional `touch_driver.py`; push-to-talk upload),
  `vibeos_client.request_file` (streams a file). `tools/preview.py` renders every screen to SVG.
- **Server**: `/api/device/summary` adds `actions: [{id, preview, exp}]` (pending, ≤3);
  voice replies say "Hold B to confirm". Docs: `docs/integrations/voice.md`, `ARCHITECTURE.md`.
- **Skills**: new `.claude/skills/k10-ui/SKILL.md`; `next-task` and `handoff` point to it;
  `AGENTS.md` K10 lines updated.

## Tested

- `pnpm check`: typecheck ✅, eslint + prettier ✅, vitest 18 files / 144 tests ✅,
  `pnpm test:k10` 63 tests ✅ (nav, keys/chords, touch, lock, robot animation, layout invariants
  for every preview scenario incl. the draw_text strip rule and target sizes, painter with a fake
  screen, HTTP client against a loopback socket).
- Preview: `python3 apps/k10/tools/preview.py` → 12 screens; PNGs were rendered for review
  (`qlmanage` + `sips`, see the skill).
- **Not verified on K10 hardware**: nothing has run on a device. Real font widths, flush time,
  `recode_sys` file path/WAV format, `settimeout`, button callbacks — all VOS-020/022.

## Issues / notes

- Text widths are budgets (`view.CW`: 7 px at 16, 13 px at 24); tune on the device.
- Mid-session, a research subagent wrote a draft ADR-024 and README into the worktree despite a
  read-only brief; both were replaced by the implemented design (nothing of it was committed).
- The user believes the K10 has a touchscreen; primary sources say it does not. Touch support is
  ready behind `config.TOUCH` + `touch_driver.py` if a panel is added.

## Exact next step

VOS-020 with the device: flash 0.9.8, upload the 7 files (README "Setup"), walk every screen,
tune `view.CW`, confirm the strip-clear behaviour and flush cost, then VOS-022 for push-to-talk.
