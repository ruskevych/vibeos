# Session handoff — 2026-12-18 · VOS-070

Beacon is on `main` (ADR-025) and ships in the [v0.2.0 pre-release](https://github.com/ruskevych/vibeos/releases/tag/v0.2.0).
The release asset is `vibeos-k10-v0.2.0.zip`. The v0.1.0 release retains the classic client.

## Checks and next step

Typecheck, ESLint, Prettier, 163 Vitest tests, 20 Beacon tests and 75 classic tests passed.
Two `pnpm k10:bundle` builds matched byte for byte. The ZIP contains the five Beacon device
modules, example config, README, install instructions and license. No K10 hardware was used.

VOS-020/022 on a board is next. Follow [setup](SETUP.md#4-put-vibeos-on-the-k10) and check
boot, fonts, redraw speed, button holds and chords, LEDs, sound, shake, Wi-Fi, live actions
and questions, and WAV upload. The enclosure renders still show an earlier UI.
