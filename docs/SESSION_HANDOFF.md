# Session handoff — 2026-12-18 (VOS-065 K10 release polish)

On branch `claude/k10-ui-polish-3db4f2` (not pushed). The repository is public; local worktree
branches still hold pre-rewrite history: never push them.

## What changed

- `docs/k10-ui-research.md`: constraints, design rules from pocket devices/pets, per-screen audit,
  sources.
- `apps/k10/view.py`: layout system (`HINT` colour role, `GAP_S`, `footer_hint()`, rounded
  outlines drawn with corner pixels) and every screen moved onto it: Home rows 4 px under the
  card, "sessions 0" when empty, offline hint no longer repeats the keys; Question header on the
  icon/text columns with the option position; Send/Confirm/Session hold hints in the footer, boxes
  sized to content, no repeated labels; System key/value columns with coloured on/off; Voice shows
  the heard text in the top bar and continues long replies right under the bubble.
- `apps/k10/ui.py`: idle blink gaps vary (2.4–6.8 s, still a pure function of t); thinking eyes
  go left, middle, right, middle.
- Tests: contrast (no text in `FAINT`), footer placement, corner pixels, blink/eye timing; the
  system-toggle test checks the new label/value rows. Preview: `session-working`, `home-system`,
  `voice-listening` scenarios (15 screens). README robot timing and the k10-ui skill updated.
- No input, safety, device-API or server change.

## Tested

`pnpm typecheck` ✅ · `pnpm lint` ✅ · `pnpm test` 154 ✅ · `pnpm test:k10` 75 ✅. Every preview
screen re-rendered and checked by eye (before/after PNGs were made in the session scratchpad,
not committed). **Not run on K10 hardware.**

## Issues

- On the device, check: corner pixels and `HINT` text on the real LCD, glyph widths/baseline
  (`CW`, `ADV`, `MID`), whether LVGL shows half-drawn regions before `show_draw()`, full screen
  change and blink timing, and animation stalls during the 3 s blocking poll (VOS-066).
- The landing page in the main checkout (`site/media/screen-*.webp`, `robot-*.webp`, VOS-064)
  shows the old K10 screens; regenerate them from `python3 apps/k10/tools/preview.py` once this
  branch lands.

## Exact next step

Merge this branch, regenerate the site screenshots, then VOS-020 with the device (includes the
VOS-065 checks above).
