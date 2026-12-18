# K10 client (MicroPython)

The VibeOS pocket controller for the UNIHIKER K10 (ADR-024, VOS-055). It polls
`GET /api/device/summary` on the Mac every few seconds, shows the robot "vibo" and who needs you,
and lets you act on it with two buttons, push-to-talk voice and (only if a panel is fitted) touch.
**Not yet run on hardware.** The pure logic (`ui.py`, `view.py`, `faces.py`, `voice.py`,
`vibeos_client.py`) is unit-tested under CPython (`pnpm test:k10`). How to work on it:
`.claude/skills/k10-ui/SKILL.md`.

## Files

| File                | Role                                                                       |
| ------------------- | -------------------------------------------------------------------------- |
| `main.py`           | Hardware only: Wi-Fi, buttons, touch/voice hooks, painting, LEDs, the loop |
| `ui.py`             | State: navigation, robot mood + animation timing, key/touch gestures, LED  |
| `view.py`           | Layout: state → display list (regions of draw ops) + the dirty-rect painter |
| `faces.py`          | The robot's pixel faces, a copy of `assets/robot/faces.json` (test-checked) |
| `voice.py`          | Voice command table + applying `/api/voice/*` responses                     |
| `vibeos_client.py`  | Raw-socket HTTP/1.0 client: JSON requests and streamed file upload          |
| `config.example.py` | Copy to `config.py` (gitignored)                                            |
| `tools/preview.py`  | Off-device preview: every screen as SVG + `index.html` (CPython)            |
| `tools/probe.py`    | Run once on the device: lists speech/audio APIs the firmware exposes        |

## Setup

Full walkthrough: [`docs/SETUP.md`](../../docs/SETUP.md). In short:

1. Flash the official K10 MicroPython firmware 0.9.8 (unihiker.com/wiki/K10, “MicroPython”;
   on macOS use ESP LaunchPad, flash at `0x00`, hold BOOT while connecting).
2. On the Mac, let the device reach the server: set `VIBEOS_HOST=0.0.0.0` in `.env`
   (the server refuses to start that way without a strong `VIBEOS_DEVICE_TOKEN`), then `pnpm start`.
3. With the K10 on USB: `pnpm k10:install`. It asks for Wi-Fi, writes `config.py` (token from
   `.env`, the Mac's LAN IP suggested) and copies `faces.py`, `ui.py`, `view.py`, `voice.py`,
   `vibeos_client.py`, `config.py` and `main.py` to the device with mpremote. `main.py` runs on
   boot.

By hand instead: `cp config.example.py config.py`, fill in Wi-Fi, the Mac's LAN IP and the token,
and save the same files to the device with Thonny (interpreter: ESP32). Release builds ship these
files as `vibeos-k10-v<version>.zip` (`pnpm k10:bundle` makes it in `dist/`).

## Controls (ADR-024)

Every screen ends in two soft keys that mirror the buttons: **A** (left) moves or leaves, **B**
(right) picks, and **only a hold of B sends** something. Each key shows its label; a hold key has
a progress bar that fills while you hold.

| Input            | Action                                                                     |
| ---------------- | -------------------------------------------------------------------------- |
| A                | Next row / option · on Session: back · on Confirm: cancel · offline: retry |
| Hold A (0.8 s)   | Previous row / option                                                       |
| B                | Open / pick / toggle                                                        |
| Hold B (0.8 s)   | **Send**: confirm an action, send an answer, dismiss attention              |
| A+B tap          | Push-to-talk (if `VOICE = True`)                                            |
| A+B hold (1 s)   | Touch lock on/off (if a touch panel is configured)                          |

**Screens.**

- **Home**: top bar (mini robot, `VibeOS`, `live`/flags), the robot and its speech bubble
  (`vibo · thinking` / "2 agents at work. I'm watching."), a `── needs you 3 ── 1/5` rule, the
  highlighted item as a big card, the next rows below. Order: pending actions, questions,
  attention, other sessions, then System. B on an action opens Confirm; on a question, the
  question; on a session, Session; on System, System. Offline: the robot looks offline, A retries,
  B opens System.
- **Confirm** (ADR-017): the action's preview, time left. **Hold B confirms, A cancels**, a short
  B only says "Hold B to confirm.". Shown for actions from the summary and for voice proposals.
- **Question / Send answer** (ADR-015): A moves through the options, "Answer in terminal" and
  "Back"; B picks. After the last question, Send answer lists your picks: hold B sends, A or B
  starts over. Multi-select questions take one option here; use the dashboard for more or for text.
- **Session**: status, task, attention reason. B answers its question, or (no attention) shows the
  next session; hold B dismisses attention; A goes back.
- **Voice**: robot + bubble with listening / thinking / the reply; A stops.
- **System**: online state, server, device, Wi-Fi, voice, touch; Mute / Focus / Back.

**Robot.** Mood follows the dashboard's order (`ui.mood_of`, ADR-022) and is drawn with
rectangles: the head, a 16×10 pixel face, the antenna lamp. Idle blinks about every 4.2 s (the gap
varies, 2.4–6.8 s), thinking looks left, middle, right, middle, the lamp blinks when thinking/asking/alert, sleepy's "zzz" blinks. After an answer or
a confirm it shows happy (or sad) for 3 s.

**LEDs.** Red = failed session, yellow = attention or a pending action, blue = agents working,
green = sessions alive and idle, off = nothing active **or server unreachable**.

**Pocket use.** Hold actions are the only sends, so a stray press in a pocket at worst moves the
cursor. Touch (if fitted) starts locked, unlocks with the A+B hold and relocks after 20 s idle.

## API assumptions

Checked 2026-12-18 against DFRobot's primary sources: the firmware source
github.com/DFRobot/K10_Micropython (`ports/esp32/modules/k10_base/_k10_base.py`,
`unihiker_k10/_unihiker_k10.py`, `docs/k10_api_interfaces.md`, font driver `lv_font_k10_16.c`;
v0.9.8 tag compared with `main`), the wiki (unihiker.com/wiki/K10: GettingStarted/gettingstarted_mpy,
Examples/examples_mpy, HardwareReference/hardwarereference_specs, faq) and the product page
(dfrobot.com/product-2904, wiki.dfrobot.com/dfr0992-en).

**Verified in docs/source.**

- **Board.** ESP32-S3 N16R8: 16 MB flash, 8 MB PSRAM, 512 KB SRAM. Firmware 0.9.8 is current.
- **Display.** 2.8", 240×320, ILI9341 over SPI (40 MHz), RGB565. LVGL 9 underneath.
- **No touch panel.** The spec tables list a plain LCD; the MicroPython library has no touch code.
  (One DFRobot page's image alt text says "touchscreen"; the specs do not.) So touch is a
  capability flag: `config.TOUCH = True` plus your own `touch_driver.py` with
  `read() -> (x, y) | None` in portrait screen pixels. Nothing is touch-only.
- **Screen API.** `init(dir=2)`, `show_bg(color)`, `draw_text(text, line=None, x, y,
  font_size=16, color)`, `draw_rect(x, y, w, h, bcolor, fcolor=None)` (border/fill), `draw_line`,
  `draw_circle`, `draw_point`, `set_width`, `clear`, `show_draw()`, and `draw_sys_img(image, x, y)`
  (a BMP file, one `lv.image` object per image/position; unused).
- **Drawing model.** `draw_*` render into an LVGL layer on a full-screen canvas; `show_draw()`
  finishes the layer and invalidates (the flush). `show_bg` only colours the screen behind the
  canvas and erases nothing. **`draw_text` first clears a strip from x to the right screen edge,
  `font_size + 2` px tall** (0.9.8), and wraps text that passes the screen edge. `view.py` is
  built around this (see ADR-024); `main.py` sets `show_bg(BG)` so cleared strips show the
  background colour.
- **Fonts.** Size 16 = 12 px chip glyphs, size 24 = 24 px; ASCII advance is per character
  (proportional, widths not published); non-ASCII goes through GBK (Chinese works, ✓ ✗ ❯ do not).
  Sizes 12/14 are LVGL Montserrat; anything else falls back to 16. So: status marks are pixel
  icons, widths in `view.CW` are budgets for clipping, and `view.est_w()` (Arial advances, the
  preview's font) estimates widths for right-aligning; neither is measured on the chip font.
- **Buttons.** `button(button.a|b)`, `event_pressed` / `event_released` callbacks, `status()`.
  DFRobot FAQ: do not draw from callbacks; `main.py` only records edges there.
- **LEDs.** 3 × WS2812: `rgb.write(num=-1, R, G, B, color=None)`, `rgb.brightness(0-9)`, `rgb.clear()`.
- **Audio.** 2 mics (ES7243E), 2 W speaker. `mic.recode_sys(name, time)` writes a WAV to flash
  (blocking, whole seconds); `speaker.play_sys_music(path)`. A C `asr` module (offline commands +
  TTS) exists in the source, **Chinese only** and not on the wiki, so it is not used (VOS-022).
- **Other inputs.** Accelerometer `acce` (`shake()`, `gesture()`), light sensor `light.read()`
  (unused; ideas for pocket detection, see BACKLOG).
- **Networking.** `k10_base.WiFi` (`connect`, `status`); MQTT but no HTTP/WebSocket client, hence
  the raw-socket client (ADR-009).

**Still to confirm on a device (VOS-020).** Real ASCII widths at 16/24 (tune `view.CW` and `view.ADV`/`EM`)
and where glyphs sit in the line (tune `view.MID`, which centres icons on text), that the
text strip clear behaves as read in the source, flush time per frame and whether ~250 rect ops
per screen change feel instant, the `recode_sys` file path (`main.py` reads `/vibeos.wav`) and the
WAV format the server's STT accepts, `socket.settimeout`, and button callbacks off the main loop.
