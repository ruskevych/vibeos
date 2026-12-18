# K10 client (MicroPython)

Read-only VibeOS display for the UNIHIKER K10. It polls `GET /api/device/summary` on the Mac
every few seconds. **Not yet verified on hardware.** The pure logic (`ui.py`, `vibeos_client.py`)
is unit-tested under CPython (`pnpm test:k10`).

## Files

| File                 | Role                                                       |
| -------------------- | ---------------------------------------------------------- |
| `main.py`            | Hardware entry point: Wi-Fi, buttons, screen, LEDs, poll loop |
| `ui.py`              | Pure navigation/render/LED logic (no hardware imports)     |
| `vibeos_client.py`   | Raw-socket HTTP client (MicroPython + CPython)             |
| `config.example.py`  | Copy to `config.py` (gitignored)                           |
| `voice.py` | Offline voice command table + dispatcher (no recognizer bound yet) |
| `tools/probe.py` | Run once on the device: lists speech/audio APIs the firmware exposes |

## Setup

1. Flash the official K10 MicroPython firmware (docs: unihiker.com/wiki/K10, “MicroPython”;
   on macOS use ESP LaunchPad, flash at `0x00`, hold BOOT while connecting).
2. On the Mac, let the device reach the server: set `VIBEOS_HOST=0.0.0.0` in `.env`
   (the server refuses to start that way without a strong `VIBEOS_DEVICE_TOKEN`), then `pnpm start`.
3. `cp config.example.py config.py` and fill in Wi-Fi, the Mac's LAN IP and the token.
4. In Thonny (interpreter: ESP32), save `ui.py`, `vibeos_client.py`, `voice.py`, `config.py` and `main.py`
   to the device. `main.py` runs on boot.

## Controls

Every screen is a list with a `>` cursor and the key hint on the bottom row. One rule: **A moves,
B picks, and only a hold of B sends something.**

| Input        | Action                                                                      |
| ------------ | --------------------------------------------------------------------------- |
| A            | Move the cursor down (wraps)                                                |
| Hold A ≥0.8s | Move the cursor up                                                          |
| B            | Pick the highlighted row                                                    |
| Hold B ≥0.8s | Question confirm screen: send the answer · Session detail: dismiss attention |

**Screens.**

- **Home**: the robot band (below), a status line (`3 active  2 need you`), then sessions: those with a question first
  (`?`), then attention (`!` approval/input, `x` error, `+` review), then the rest (`*` working,
  `-` idle). The last row is `= System`. B on a session with a question opens the question; B on
  any other session opens its detail. The title shows `[M]`/`[F]` when mute/focus are on.
- **Session detail**: agent, status, task, attention reason, then `Answer question` (if any),
  `Dismiss (hold B)` (if it needs attention) and `Back`.
- **System**: online state, server, device, Wi-Fi, voice status, then `Mute`, `Focus` (B toggles)
  and `Back`.
- **Offline**: shown instead of Home while the server is unreachable (robot shows `[x_x]` eyes);
  B opens System.
- **Pending action** (ADR-017, from a voice request): modal over everything. A confirms, B cancels.

**Answering agent questions (ADR-015).** On the question screen, A moves through the numbered
options, then "Answer in terminal" and "Back". B picks an option, or runs the highlighted entry.
After the last question a SEND ANSWER? screen lists your picks: **hold B** sends them, and B or A
starts over. Multi-select questions take one option here; use the dashboard for several options
or a custom (free-text) answer. If the question expires or is answered elsewhere, the screen
closes with "Question closed.".

**Robot (VOS-052, ADR-022).** Home and the offline screen start with the VibeOS robot's head
(about 96×80 px, drawn from rectangles) and a two-line caption, e.g. `thinking / Agents at work.`.
Its mood follows the summary, most urgent first: offline, alert (approval or a pending action),
asking (a question or input), sad (an error), thinking (agents working), sleepy (no sessions),
happy (review or all done), idle. After you send an answer (or confirm an action) it shows happy
(or sad if it failed) for 3 s. The band takes four rows, so Home lists four rows at a time (the
list still scrolls). Faces are a copy of `assets/robot/faces.json` (a test keeps them equal).
It changes nothing about the buttons. `ROBOT = False` in `config.py` shows an ASCII face instead.

LEDs: red = failed session, yellow = attention needed, blue = agents working,
green = sessions alive and idle, off = nothing active **or server unreachable** (screen shows OFFLINE).

## API assumptions to verify on hardware (see BACKLOG VOS-020)

- `screen.init(dir=2)` orientation and 240×320 layout; `MAX_CHARS`/`BODY_ROWS` in `ui.py` at
  font size 16 (title 20), hint row at y=294.
- ASCII glyphs: whether the firmware font has `❯`/`●` is unknown; the cursor row is shown by
  color, not an inverse bar.
- Robot drawing. Checked against the official docs (2026-12-18): the K10 wiki has no MicroPython
  API reference page; its MicroPython getting-started and examples pages show `screen.draw_point`,
  `draw_line(x0,y0,x1,y1,color)`, `draw_rect(x,y,w,h,bcolor,fcolor)`, `draw_circle(x,y,r,bcolor,
  fcolor)`, `set_width`, `draw_text`, `show_bg`, `show_draw`, `clear`, colors as `0xRRGGBB`. The
  meaning of `bcolor`/`fcolor` (border/fill) is inferred; `main.py` passes the same color to both.
  No MicroPython image/bitmap call is documented (Mind+ has a "show picture" block, but its Python
  name is not shown), so the robot is not a bitmap. If `draw_rect` raises `AttributeError` or
  `TypeError`, `main.py` switches to the ASCII face. To check: `dir(unihiker_k10.screen)` and
  whether ~70 rects per redraw cause visible flicker.
- `button(...).event_pressed/event_released` callbacks firing outside the main loop.
- `rgb.write(color=...)` sets all three LEDs; `rgb.clear()` turns them off.
- `socket` module availability and `settimeout` on the K10 firmware.
