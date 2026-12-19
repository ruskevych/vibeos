# Session handoff — 2026-12-19 · VOS-088

Beacon voice feedback on `codex/vos-020-beacon-text`, based on `42f0892`. No server changes.
The owner also reported the generic command fallback after recording on Details.

## Changes and checks

- Home upload review shows the clip duration. For an unmatched command, Beacon shows the
  transcript or “No words”, an example status query and a pointer to Details for dictation.
  Leaving the screen clears the transcript.
- Reproduced a mode switch on the K10. Holding A for 800 ms left Details, then pressing B
  without releasing A started a Home recording. `Keys.edge` now ignores consumed holds.
  The new regression checks B at 799 and 800 ms with both Dismiss and Talk selected.
- The installed firmware reports 16 kHz, 16-bit mono, `mic.reinit` and `mic.write_wav_header`.
  Free storage at probe time was 946,176 bytes, less than a full 30 s at 32,000 bytes/s.
- The live local English Whisper endpoint correctly transcribed two synthesized phrases.
  The status query matched. “Can you hear me?” and a silent sample both returned the same
  generic fallback. The original voice clip was not retained.
- `pnpm test:k10` passed 70 Beacon and 75 classic tests with loopback access. `pnpm k10:preview` generated 58
  screens and 15 comparisons. Inspected upload, unknown, empty and normal reply renders.
  ESLint and Prettier passed.
- A firmware timer interrupted the normal installer and USB raw paste lost sync. Used
  mpremote's standard serial mode without soft reset, staged and verified both files,
  replaced only `ui.py` and `view.py`, verified their digests, then restarted the board.
  The follow-up gesture fix replaced only `ui.py`, verified by SHA-256.
- On the updated board, replayed simulated key presses and responses from an isolated
  server using local Whisper and synthesized “Can you hear me?”. Both Details variants
  requested the session prompt route and opened review. The late B was ignored. A fresh
  Home recording opened upload review and then “I heard”. No live mic or agent send.

## Next step

On Details hold A+B together, wait for “Recording” and “Prompt for <project>”, then say
“Can you hear me?” and release. Expect “Transcribing” and “Send prompt?”. Leave it unconfirmed.
The late B explains a Home upload review but cannot explain a direct fallback after
“Transcribing”. That sequence has not been reproduced. Home status still needs a live mic check.
