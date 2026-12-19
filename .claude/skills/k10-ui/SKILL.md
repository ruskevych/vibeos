---
name: k10-ui
description: How to work on the UNIHIKER K10 client (apps/k10) — hardware facts, the ui/view/main split, two-key + touch + safety rules, the redraw budget, off-device preview and tests. Use for any change to the K10 screens, input, robot or device API.
---

**Default since ADR-025:** use `apps/k10-alt/` (Beacon) for new K10 work. Read its README and
`docs/k10-alt-ui.md`. Run `pnpm k10:preview` for the gallery and comparison there, and
`pnpm test:k10` for both clients. Beacon uses fixed bands and a one-item track. Hold A exits,
and all POSTs including Cancel and WAV upload require hold B. Beacon has no key legends
(ADR-032): bands run to the hold strip, `keyline()` says what the keys do, and a B hold that
sends must read "Hold B to ..." (a test checks every preview screen). Touch, grid helpers and direct
`apps/k10/` paths below describe the classic client. The firmware facts apply to both.

The K10 is VibeOS's pocket controller (ADR-024), not a small dashboard. Read ADR-024 (and
ADR-015/017/022 if you touch questions, actions or the robot) and `apps/k10/README.md` first.

## Hardware facts (verified 2026-12-18; sources in README "API assumptions")

- ESP32-S3, 8 MB PSRAM; MicroPython firmware 0.9.8 (`unihiker_k10`, `k10_base`, LVGL 9 inside).
- 240×320 ILI9341 LCD, portrait `screen.init(dir=2)`. **No touch panel** on the stock board and
  no touch API: touch is a flag (`config.TOUCH` + user `touch_driver.read()`), never required.
- Inputs: buttons A and B (`event_pressed`/`event_released`), accelerometer, light sensor, 2 mics.
- **`draw_text` clears a strip from x to the right screen edge, `font_size+2` tall, then draws;
  long text wraps.** `show_bg` only colours behind the canvas. `show_draw()` is the flush.
- Fonts: 16 (12 px proportional chip glyphs, line 18) and 24. No ✓ ✗ ❯ glyphs → pixel icons.
- No English on-device speech: voice = record PCM → WAV upload → server STT. Beacon records
  with `mic.reinit()` + `mic.i2s.readinto()` into a RAM buffer while the key is held and never
  writes the clip to flash: littlefs writes drop audio and a header rewrite copies the file
  (ADR-043, measured).
- Never draw from button callbacks (DFRobot FAQ): callbacks only append edges to a list.
- Do not guess firmware APIs. Check the DFRobot `K10_Micropython` source; record new facts and
  their source in the README; anything unchecked goes under "Still to confirm on a device".

## Where code goes

| File       | Holds                                                                   | Rules                                     |
| ---------- | ----------------------------------------------------------------------- | ----------------------------------------- |
| `ui.py`    | `Nav` state, `mood_of`/`mood_line`, `anim`, `Keys`, `Touch`, LED colour | pure, no hardware imports                 |
| `view.py`  | `frame(nav, ctx)` → `(screen_id, regions, targets)`, `Painter`          | pure; the only place with pixels          |
| `faces.py` | copy of `assets/robot/faces.json`                                       | edit the JSON, then copy; a test compares |
| `main.py`  | Wi-Fi, buttons, touch/voice hooks, network calls, loop                  | hardware only, no layout or state rules   |

MicroPython only in device files: no f-strings needed, no dataclasses/typing/enum, no `re`
features beyond basics, keep allocation out of the loop. The server is the source of data; add a
field to `/api/device/summary` (with a server test) rather than computing it on the device.

## Interaction and safety rules (ADR-024, ADR-015, ADR-017)

- Every screen ends in **two soft keys** = the buttons. `Nav.keys()` returns their labels; A must
  always offer a way out. Only **hold B** sends (confirm an action, send an answer, dismiss).
  Short B on a hold screen only explains. Confirm screens never take a single press or tap.
- Chords: A+B tap = push-to-talk; A+B hold 1 s = touch lock toggle. Talk is ignored on Confirm.
- Voice never confirms; it may only open the Confirm screen (`deviceAction: confirm_action`).
- Touch targets: ≥ 60×60, ≤ 3 per screen, ≥ 6 px from edges, ≥ 4 px apart, each mapped to a key
  action (`tap`, `hold`), so touch adds nothing the buttons cannot do. Touch starts locked,
  relocks after 20 s idle; touch hold = 1.2 s. Pressed state + hold progress are drawn.
- Changing any of this changes ADR-017/024 semantics: write a superseding ADR and ask the user.

## Rendering and the smoothness budget

- Build screens from `t()`/`rt()`/`r()`/`box()`/`icon_on()`/`card()`/`compact()`/`notes()`/
  `footer_hint()` in `view.py`; never put a fill under text (the strip clear punches a hole); keep texts on a strip
  left to right; draw borders as rect ops (the painter draws a region's texts first, then its rects).
- **Grid (VOS-058).** Place everything on the constants at the top of `view.py`, never on bare
  numbers: `M` 8 (screen margin: boxes, rules, keys, robot), `RIGHT` 232 (the one right edge),
  `PAD` 8 (box padding; chip and key labels at box x + PAD), `X_ICON` 16 (cursors, status icons,
  mini robot), `X_TEXT` 30 (every content line, in a box or not), `X_TITLE` 50 (big title after a
  big icon; top-bar title). Rows are `ROW_H` 20 apart, wrapped lines `LH` 18; boxes use
  `BOX_TOP`/`BOX_BOT` and `box_h()`, radius `RADIUS` 3 (chips `CHIP_R` 2). Spacing and roles (VOS-065, `docs/k10-ui-research.md`): `GAP_S` 4
  between stacked blocks, `PAD` 8 between sections; text colours `TEXT`/`DIM`/`HINT`, never `FAINT`
  (lines only); how-to and safety lines go in `footer_hint()` above the keys. Right-align only with
  `rt()`; centre icons/chips on a text line with `on_line()`/`icon_on()` (`MID`: the line's middle
  is y+6 at size 16, y+9 at 24, measured on the preview font). `AlignmentTest` checks all of it.
- Regions are the dirty-rect unit. Give animated parts their own small region (`face`, `lamp`)
  and order regions so no later text strip hits an earlier region (a test checks it).
- One `show_draw()` per frame; no full clears except on screen change; frames only when state,
  animation frame (`ui.anim`, ≤ 4/s) or hold progress (10 steps) changed; poll stays 3 s.
- Palette and glyph meaning come from the dashboard (`styles.css`, `dom.js` STATUS/ATTENTION,
  `robot.js` moods and animations). Clip every string with `fit()`; widths are budgets (`CW`).
  `est_w()` estimates drawn width from Arial advances (the preview's font) for placement only;
  the chip font's widths are unpublished, so right edges may be a few px off on the device.

## Preview off-device

```bash
python3 apps/k10/tools/preview.py      # → apps/k10/preview/*.svg + index.html (gitignored)
```

Open `apps/k10/preview/index.html` in the browser pane (dashed magenta = touch targets). Add a
scenario to `preview.scenarios()` for every new screen or state; the layout tests iterate them.
PNG for sharing: pad the SVG to a square, `qlmanage -t -s 640`, then `sips -c 640 480`.

## Test

```bash
pnpm test:k10        # CPython unittest: nav, gestures, robot, layout invariants, painter, client
```

`tests/test_view.py` enforces the firmware/touch rules on every preview scenario (inside the
screen, strip safety, target sizes, ops budget) and checks the painter with a fake screen. Run
`pnpm check` for server changes. Always say plainly that nothing was verified on K10 hardware
unless it was.
