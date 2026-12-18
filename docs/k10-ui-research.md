# K10 UI research and audit (VOS-065)

Research and screen audit behind the K10 release polish. Constraints first, then the rules
`apps/k10/view.py` applies, then what the audit found per screen. Hardware facts and their
sources are in `apps/k10/README.md` ("API assumptions"); this file does not repeat them.

## Constraints (what the hardware and firmware allow)

- **Screen.** 240×320 portrait, ILI9341 over SPI, RGB565, LVGL 9 underneath. Colours are 16-bit:
  close greys collapse, so palette steps must be far enough apart to survive RGB565.
- **Drawing model.** `draw_*` paint into a canvas layer; `show_draw()` flushes. Nothing shows
  between flushes, so a frame is atomic if we flush once. Flicker can only come from flushing
  twice per change or from LVGL refreshing the canvas on its own timer (unverified, see below).
- **`draw_text` clears a strip** from x to the right edge, `font_size + 2` tall. No fills under
  text; texts on a strip go left to right; a region repaint can damage regions to its right.
- **Two usable sizes.** 16 (12 px chip glyphs, line 18) and 24 (24 px, line 26). 12/14 are a
  different face (Montserrat) and anything else falls back to 16, so the type scale has exactly
  two steps. Widths are unpublished: clip to budgets, place with estimates.
- **No ✓ ✗ ❯ glyphs** in the chip font: status marks stay pixel icons.
- **Cost model.** Every op is an LVGL draw call into the canvas, then SPI time to push the
  invalidated area (240×320×2 bytes ≈ 150 KB ≈ 30 ms at 40 MHz for a full screen). Less area and
  fewer ops per frame are the only smoothness levers we control from Python.
- **Main loop is single-threaded.** A blocking HTTP poll (every 3 s) or a mic recording stalls
  animation; nothing in the UI may rely on sub-poll timing to make sense.

## What good tiny-screen devices do

- **Legibility floor.** Playdate asks for dialog text ≥ 12 px (14 preferred) and strokes ≥ 2 px;
  Pebble uses large type for the key value and keeps the rest small. Our size 16 (12 px glyphs)
  is the floor for body text; size 24 is for the one thing per screen you read first.
- **One primary thing per screen.** Pebble: show only what is immediately needed, give the main
  function priority. Small-screen layout guides: one large primary value, small labels, status as
  icons; move secondary info off the screen rather than shrinking it.
- **Fixed chrome.** Status bar on top with a 1 px separator, content in the middle, button hints
  on the bottom (Pebble's ActionBar, Playdate's button glyphs). The hints sit where the buttons
  are and never move.
- **Colour means something.** Pebble: use a colour only where it already has that meaning (green
  done, red failure), never red text when nothing is wrong. Ours follow the dashboard's tables.
- **Contrast.** ≥ 4.5:1 for small text (Xbox accessibility guideline 102, WCAG AA). A TFT seen
  off-axis loses contrast, so the budget matters more on the device than in the preview.
- **Selection.** An arrow/cursor or inverted row marks the selected item; the list window moves
  with the selection; the selected item's position does not jump while you scroll.
- **Redraw less, not faster.** Playdate: a still sprite is not repainted. TFT/LVGL guides: partial
  refresh (sending less) is the biggest win, before DMA or double buffering; chunked partial
  flushes are where tearing comes from.
- **Pets feel alive through timing, not frames.** Idle animation exists so a character looks alive
  while nothing happens; blinks on a fixed metronome read as mechanical, so pets vary the
  interval (random within a range) and keep blinks a separate small layer. A few well-timed
  frames beat many frames.

## Rules applied in `view.py`

1. **Grid.** Keep VOS-058's columns (`M`, `X_ICON`, `X_TEXT`, `X_TITLE`, `RIGHT`). Vertical gaps
   come from a small spacing scale: `GAP_S` 4 between stacked blocks (card → rows, text → box),
   `PAD` 8 inside boxes and between sections. No 1–3 px "leftover" gaps.
2. **Type scale.** Two steps: `BIG` (24) for the one title of a screen or card and the key
   labels; `SMALL` (16) for everything else. Hierarchy within `SMALL` comes from colour.
3. **Palette roles.** `TEXT` primary, `DIM` secondary, `HINT` for small explanatory text
   (≥ 4.5:1 on `BG`), `FAINT` only for lines and inactive marks, never text. Accent colours only
   where the dashboard gives them a meaning.
4. **Shared chrome.** Header (`top_region`), footer (`keys_regions`) and one **footer hint**
   (`hint_region`): safety and how-to lines always sit in the same place, right above the keys,
   bottom-aligned. Body content never floats notes at varying heights.
5. **Crisp outlines.** 1 px boxes get real corner pixels (a diagonal step) instead of a cut-out
   gap, so rounded corners read as round at 1×.
6. **Stable positions.** The highlighted card keeps one height on Home and Question, so moving the
   cursor never makes the rows below jump; the robot sits in the same place on every screen it
   appears on.
7. **Motion budget.** ≤ 4 robot frames/s, face or lamp region only. Idle blinks at varied
   intervals (2.4–6.8 s, a pure function of time); thinking eyes ease through the middle instead
   of jumping two cells.
8. **Contrast test.** A test fails if small text uses `FAINT`.

## Audit (before VOS-065, preview renders)

All screens: box corners drew as a notch (corner pixels cut, none drawn); `FAINT` (≈2.9:1) used
for readable text (key hints "hold: prev", safety notes, offline hint); gaps of 1–3 px between
blocks beside 6–8 px elsewhere; notes floated at content-dependent heights.

- **Home (needs you / action / working).** Rows start 2 px under the card; card and bubble edges
  crowd the rule. Action card hides the expiry when the preview wraps (kept: the Confirm screen
  shows it).
- **Home (empty).** Rule read "system 1/1" above "no active sessions": wrong label for the state.
- **Home (offline).** Card's last line "A retry B system" repeats the soft keys.
- **Question.** Header chip text at x 16, question text at x 30: two left edges. No position of
  the highlighted option ("2." but out of how many). Rows start 2 px under the card.
- **Send answer.** Box border in the accent colour (no other box uses it); "A starts over."
  repeats the A key; notes float under the box with a large empty area below.
- **Confirm.** Box fixed at 8 lines: a short preview leaves a tall empty box and the expiry far
  from the text. Notes float; "Voice never confirms." in `FAINT`.
- **Session.** Attention box pinned 4 lines below the task text (large gap for short tasks); its
  first line repeats the status title ("approval" twice); no hint for the hold-B dismiss.
- **System.** Info lines are one undifferentiated grey list; settings use "Mute: off" capitals
  while every other label is lower case; on/off values have no colour.
- **Voice.** State shown twice (top bar and bubble header). A long reply is split: lines 1–3 in the
  bubble, the rest *under* the prompt box, so it reads bubble → your words → rest of the reply.
- **Robot.** Blink every 4.2 s exactly (mechanical); thinking eyes jump −1 → +1 (8 px) with no
  middle frame.
- **Not visible in the preview (device only).** Whether LVGL refreshes the canvas between our
  draws and `show_draw()` (would show half-drawn regions); real glyph widths and baseline (`MID`);
  flush time of a full screen change; animation stalls during the 3 s blocking poll.

## Sources

- DFRobot `K10_Micropython` firmware source and UNIHIKER K10 wiki (via `apps/k10/README.md`).
- Designing for Playdate: https://help.play.date/developer/designing-for-playdate
- Pebble design recommendations: https://developer.repebble.com/guides/design-and-interaction/recommended
- Small-screen layout patterns: https://applied-ee.github.io/embedded/docs/screens-displays/ui-layout-patterns/small-screen-layout/
- TFT DMA and performance: https://applied-ee.github.io/embedded/docs/screens-displays/tft-color-displays/dma-and-performance/
- LVGL partial refresh and tearing: https://forum.lvgl.io/t/how-to-improve-ui-speed-to-remove-flickering-tearing-on-my-display-dma-and-two-buffers/17439
- Xbox accessibility guideline 102 (contrast): https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/102
- Natural idle animations (random intervals): https://dev.to/arkfuldodger/programming-natural-idle-character-animations-4l0g
