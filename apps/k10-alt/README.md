# Beacon for UNIHIKER K10

The default VibeOS two-button client for stock MicroPython 0.9.8. See the
[design and I/O map](../../docs/k10-alt-ui.md) and [hardware checks](#firmware-and-verification).

## Compare on a Mac

From the repository root, run these commands with CPython 3 and pnpm.

```sh
pnpm k10:preview
open apps/k10-alt/preview/compare.html
pnpm test:k10-alt
```

The generated [comparison](preview/compare.html) pairs all 15 stock scenarios. The
[gallery](preview/index.html) adds the cancellation, terminal, upload and extra mood screens.
The preview imports the stock fixtures and renders both display lists locally. Generated files
stay under this client's ignored preview directory. The SVGs use Arial glyphs scaled to
the measured K10 line widths.

## Install on a board

Run `pnpm k10:install` from the repository root with a USB-connected K10 after following
[setup](../../docs/SETUP.md). The installer prefers this directory's ignored `config.py`
and can reuse an existing `apps/k10/config.py`. Use `--reconfigure` to write fresh settings here.

### Manual installation

1. Follow [setup](../../docs/SETUP.md) for firmware, mpremote and the Mac server. Use a
   trusted LAN, a strong `VIBEOS_DEVICE_TOKEN` and `VIBEOS_HOST=0.0.0.0`. Run `pnpm start`.
2. Connect one K10 over USB. Back up files you want to keep. This replaces the same-named
   files on the **board**.
3. From the repository root, run `cd apps/k10-alt` and `cp config.example.py config.py`.
   Edit the ignored copy for Wi-Fi, Mac LAN address, port, device ID and matching token.
4. From that directory, copy the files and reset. The final colon is the device root.

```sh
mpremote cp faces.py ui.py view.py vibeos_client.py config.py main.py : + reset
```

To enable the optional chirp, generate the preview first, then run
`mpremote cp preview/beacon.wav :` from this directory and set `CHIME = True` before step 4.
Set `SHAKE = True` for the Home shortcut. Voice needs `VOICE = True` and a configured
`VIBEOS_STT_COMMAND` on the Mac. All three are off initially.

### Restore the classic UI

Use the original `apps/k10/config.py`. If needed, create it from
`apps/k10/config.example.py` and fill in the connection settings. The classic client also
requires `POLL_SECONDS`. From the repository root, run the following commands.

```sh
cd apps/k10
mpremote cp faces.py ui.py view.py voice.py vibeos_client.py config.py main.py : + reset
```

## Use

- **A** advances, **B** opens or picks. **Hold A** to leave any flow. The Home track starts
  with requests, then sessions, then System. A shake returns to the first item on Home.
  Offline, A retries and B opens System. Mute silences the cue and Focus hides review-only
  LED alerts. The M and F indicators last until toggled or rebooted.
- **Details** opens with the first available action selected. A cycles through Allow, Deny,
  Answer, Send suggestion, Dismiss, Talk and Back. B opens a question or returns Home on Back.
  Allow and Deny (a Claude permission prompt held by `hooks:install --approvals`, ADR-040)
  open the full call. Read every page with B, then hold B to send. The terminal keeps working.
  On Send suggestion, tap B to review Claude's full prompt, then hold B to send it.
  Dismiss needs a B hold. Hold B on Talk to dictate a prompt (ADR-043).
- There are no key legends (ADR-032): the Details hint follows the selected button.
  A screen where a B hold sends says "Hold B to ..." and what it sends.
- **Hold B for at least 0.8 seconds** on such a screen to send. Release early to stop.
  The bar must fill. A on the action screen switches between Confirm and Cancel. Both need
  a hold. Dismiss clears attention and never grants a permission.
- Questions load on demand and look like Claude Code's question dialog: a tab per question plus
  Submit, the question text, then every option as a numbered list with a cursor. A long question
  is read in pages with B first. A moves the cursor, B picks, and "Answer in terminal" is the last
  entry (it also needs a hold to release). Review your answers, then hold B to send; A edits.
  For free text or multiple selections use the dashboard.
- **Hold A+B on Home and speak** for a local recording. It records while both keys are down
  and stops when you let go of either (ADR-033). A discards it or hold B to upload it. An action
  proposed by voice needs a fresh review and hold. Recording and network operations block
  the firmware loop. Button edges during them are discarded. The clip lives only in RAM
  (ADR-043) and is overwritten by the next one. Network failures never retry a POST.
  To test Home, wait for the red LEDs and say “What are my agents doing?” Check the
  duration on “Send audio?” before uploading. “I heard” shows the transcript of a phrase
  that did not match a command. “No words” means the recognizer returned empty text.
  For free-form prompts, start from the session's Details screen.
- **Talk on a session's Details**: select Talk with A, then hold B. After the usual 0.8 s hold
  "Listening" shows a running clock and red LEDs; speak while B stays down and let go. It
  uploads, shows "Writing it down", then `Send to Claude (<project>): "<your words>"` on
  "Send prompt?". Hold B sends it; A switches to Discard, which returns to Talk. Busy sessions
  are refused. A failure (too short, no speech, server error) stays as "Not sent" with the
  reason until A or B. Needs `VOICE = True` and speech-to-text on the server (ADR-026/043).
  Clips under 0.6 s are dropped; `RECORD_MAX_SECONDS` (30) caps a stuck key.

## Firmware and verification

On a physical K10 with DFRobot MicroPython 0.9.8 (2026-12-19), Beacon booted, showed
offline and live Home, and polled over 2.4 GHz Wi-Fi with bearer-token authentication.
A advanced the track and B opened Details. The panel showed a bright blue background
for `BG = 0x101524`, which looks dark navy in the gallery. The cause is unknown.

The firmware exposes font metrics through LVGL. Over USB, for each printable ASCII
character `c`, we measured `lv.text_get_width(c, 1, font, 0)` with `lv.font_k10_16` and
`lv.font_k10_24`. The advances in `ui.py` sum to the measured string widths. For example,
`landing-page-c94987` at 24 px measured 237 px. Its clipped form `landing-page-c9...`
measured 206 px in a 212 px slot. Other characters get a conservative full-size cell.

The [stock API notes](../k10/README.md#api-assumptions) cover the display and HTTP client.
DFRobot's [board module](https://github.com/DFRobot/K10_Micropython/blob/72d10ce3f9464a72ef4f5fc2d7f5cfe31cb55ce3/ports/esp32/modules/unihiker_k10/_unihiker_k10.py)
uses zero-based RGB indices and exposes `acce.shake()`. Its
[base module](https://github.com/DFRobot/K10_Micropython/blob/72d10ce3f9464a72ef4f5fc2d7f5cfe31cb55ce3/ports/esp32/modules/k10_base/_k10_base.py)
documents the pressed state in code and handles absolute paths for recording and playback.
Confirm those details on the installed firmware.

Talk and push-to-talk (ADR-043) rely on the same base module. `Mic.reinit()` opens
`machine.I2S` 0 as RX (16 kHz, 16-bit, mono, `ibuf=20000`, about 0.6 s). `main.record()` reads
1 KB slices of a RAM buffer with `i2s.readinto()` while the key is down and never writes to
flash. DFRobot's own `recode_to_wav` writes every chunk to a file and rewrites the header at
the end. On littlefs that dropped ~12% of the audio and took about as long as the clip after
release (measured 2026-12-19). A and B sit on the I2C expander: `button.status()` reads a cache
that a 50 ms firmware timer refreshes, so it changes while the loop runs. Measured on 0.9.8:
heap ~7.7 MB free, RAM capture 32 000 B/s, tones recorded at their pitch, ~65 ms per clock
redraw, flash write ~45 KB/s, ~900 KB of the 1 MB filesystem free.

`ui.py` owns gestures and navigation. `view.py` builds fixed display bands and compares them
with the prior frame. `main.py` owns hardware, polling every three seconds, the existing
question-detail GET on open and hold-gated POSTs. `faces.py` is a copy; `vibeos_client.py` is the classic one plus `post_pcm` (WAV upload from RAM).

Still to check on a board: long titles on Home and Details, RAM, strip clearing, flush speed and
animation, edge ordering and hold progress, LED order and brightness, shake sensitivity,
speaker playback and mute, Wi-Fi recovery, System, question expiry and action results,
push-to-talk stop latency. Use disposable requests for the live checks.
