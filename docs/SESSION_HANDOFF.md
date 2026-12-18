# Session handoff — 2026-12-19 · VOS-020

Branch `codex/vos-020-beacon-text` started at `4378f99`. Beacon is installed on the USB K10
with its saved configuration. The running Mac server was left alone.

## Changes and evidence

- The owner verified boot, offline/live Home, authenticated Wi-Fi polling, A to advance and
  B to open Details. The panel renders the navy background bright blue. Colour settings
  are unchanged. See [Beacon hardware checks](../apps/k10-alt/README.md#firmware-and-verification).
- Measured printable ASCII with LVGL on DFRobot 0.9.8. The initial USB probe triggered a
  firmware panic and reboot. Subsequent probes used `uvx mpremote connect PORT resume exec`
  to avoid a soft reset. Closing the port restarts Beacon.
- Beacon uses the same pixel advances for clipping, placement and paginated review text.
  The last answer page reserves space for the hint. The gallery includes long-title examples.
- Claude prompt normalization strips reminder blocks before redaction and truncation.
  A reminder-only event keeps the prior task. No stored sessions were rewritten. A running
  server must load the new code before new prompts benefit.
- [Setup](SETUP.md#troubleshooting) records 0.9.8 VFS recovery and the 2.4 GHz requirement.
  No flash erase or firmware installation was performed.

## Checks

- `pnpm test:k10` passed 22 Beacon and 75 classic tests with loopback allowed. The sandbox
  initially denied two classic test socket binds.
- `pnpm check` passed typecheck, ESLint, Prettier, 164 Vitest tests and both K10 suites.
  The reminder test uses a sanitized prompt written from observation. No live hook was sent.
- `pnpm k10:preview` generated 24 screens and 15 comparisons. Inspected all 24 Beacon screens.
- `pnpm k10:install --device /dev/cu.usbmodem101` succeeded. After upload, all 190 installed
  advances matched the device fonts. The three clipped titles measured 206, 207 and 209 px
  within 212 px. This checks the display list and font metrics, not the physical pixels.

## Next step

Inspect the requested post-upload Home and Details photos of the same long session. Check
that the summary and age stay clear. Then continue VOS-020 with disposable questions and
actions, holds, LEDs, Wi-Fi recovery and redraw timing. Voice remains unverified (VOS-022).
