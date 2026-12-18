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

| Input        | Action                                                                 |
| ------------ | ---------------------------------------------------------------------- |
| A            | Next screen (Overview → Sessions → Attention → System); next item in lists |
| B            | Open (Overview → Attention/Sessions, list → Detail); back from Detail  |
| Hold B ≥0.8s | Overview: mute · System: focus mode · Attention/Detail: dismiss attention |
| Hold A ≥0.8s | Previous session |

**Answering agent questions (ADR-015).** A session marked `ask` in Attention/Sessions has a
question you can answer. B on it opens the question. On the question screen, A moves through the
options, then "Answer in terminal" and "Back". B picks an option, or runs the highlighted entry.
After the last question a CONFIRM screen lists your picks: **hold B** sends them, and B or A
starts over. Multi-select questions take one option here; use the dashboard for several options
or a custom (free-text) answer. If the question expires or is answered elsewhere, the screen
closes with "Question closed.".

LEDs: red = failed session, yellow = attention needed, blue = agents working,
green = sessions alive and idle, off = nothing active **or server unreachable** (screen shows OFFLINE).

## API assumptions to verify on hardware (see BACKLOG VOS-020)

- `screen.init(dir=2)` orientation and 240×320 layout; `MAX_CHARS` in `ui.py` at font size 16.
- `button(...).event_pressed/event_released` callbacks firing outside the main loop.
- `rgb.write(color=...)` sets all three LEDs; `rgb.clear()` turns them off.
- `socket` module availability and `settimeout` on the K10 firmware.
