# Session handoff — 2026-12-18 · VOS-067

Beacon is on local branch `codex/vos-067-k10-beacon`, based on local `main` at
`6bfb60f`. No push or merge. The existing K10 client, installer, server and API are unchanged.

## What changed

- [Design and I/O](k10-alt-ui.md) and [board setup](../apps/k10-alt/README.md).
  The large vibo portrait and single-item track are independent of the stock UI.
- The alternative polls the summary and reads the existing question detail on open.
  Every POST requires a fresh B hold, including cancel, terminal release and WAV upload.
  Voice, shake and the optional chirp are off by default.
- `pnpm check` now includes `pnpm test:k10-alt`. Regenerate the ignored preview on each checkout.

## Checks and limitations

- Standalone alternative suite passed 20 tests. Full check passed typecheck, ESLint, Prettier,
  162 Vitest tests, 75 stock K10 tests and 20 alternative tests. The initial sandbox run
  blocked loopback listeners. The successful run allowed localhost.
- Inspected all 22 Beacon SVGs and the comparison page in headless Chrome. All 15 shared
  scenarios have paired SVGs. Device requests and firmware modules were mocked.
- Nothing ran on K10 hardware. Check real text widths, strip clears, memory, animation and
  poll latency, button holds and chords, LEDs, shake, sound, Wi-Fi recovery, live question and
  action expiry, WAV paths and transcription (VOS-020/022).

## Next step

Run `python3 apps/k10-alt/tools/preview.py` and open `apps/k10-alt/preview/compare.html`
to compare the two designs before trying Beacon on a board. Leave the stock installer alone.
