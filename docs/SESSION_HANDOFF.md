# Session handoff — 2026-12-19 · VOS-086

Beacon work on `codex/vos-020-beacon-text`, based on `363c281`. No server changes, board
installation or push. VOS-086 remains in progress pending hardware checks.

## Changes

- Home keeps the single-card track and shows the project, status marker and reason before
  task context and metadata. The face, usage gauges, speech and auto-focus are unchanged.
- Details puts the reply above the task. A cycles the available buttons and hold A exits.
  A poll preserves the selected action by name or falls back to Back. Only a hold on
  Dismiss clears attention. Talk keeps the A+B gesture. See [ADR-038](DECISIONS.md).
- With Send suggestion highlighted, B requests the server's own proposal. Read the full
  text on “Send prompt?” and hold B for 0.8 s to send. Busy sessions refuse the proposal.

## Checks

- `pnpm test:k10` passed 62 Beacon and 75 classic tests with loopback allowed. The sandbox
  initially blocked two classic socket binds. Device calls and agent delivery were mocked.
- `pnpm k10:preview` generated 48 Beacon screens and 15 comparisons. Inspected the rendered
  Beacon SVGs, including long titles, all five buttons, busy suggestions and voice off.

## Next step

Install on a test K10 for VOS-020/086. Photograph Home and Details for the same long project.
Check status contrast on the bright-blue panel, selection and hold progress. Use a disposable
session with the opt-in next-prompt hook to check review and delivery (VOS-085). The new UI
and live suggestion flow have not been tested on hardware.
