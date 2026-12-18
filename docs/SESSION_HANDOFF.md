# Session handoff — 2026-12-18 · VOS-069

Beacon is the standard K10 UI on local branch `codex/vos-067-k10-beacon` (ADR-025).
No merge, push or release. The published v0.1.0 ZIP and enclosure renders still show
the classic UI. The classic source tree, server and device API are unchanged.

## Changes

- `pnpm k10:install` and `pnpm k10:bundle` use `apps/k10-alt/`. The installer can reuse
  the classic config without changing it. See [setup](SETUP.md#4-put-vibeos-on-the-k10).
- `pnpm k10:preview` generates 22 Beacon screens and 15 paired comparisons. README and
  site screenshots now use Beacon. Both test suites run under `pnpm test:k10` and CI.

## Checks and next step

Typecheck, ESLint, Prettier, 163 Vitest tests, 20 Beacon tests and 75 classic tests passed.
Checked uploads with a fake mpremote using both config locations, verified ZIP contents
against Beacon and inspected the refreshed preview images. No K10 hardware was used.

VOS-020/022 on a board is next. Check boot, fonts, redraw speed, button holds and chords,
LED order, optional shake and sound, Wi-Fi, live actions and questions, and WAV upload.
