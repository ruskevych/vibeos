# Backlog

Status: `todo` · `in-progress` · `done` · `blocked`. Priority: P1 (next) → P3 (later).
Pick the highest-priority `todo` whose dependencies are `done`. Keep entries short.

## Open

### VOS-011 · P1 · in-progress — Capture interactive Claude Code payloads

Install hooks for real (ask the user first: it edits `~/.claude/settings.json`), run an
interactive session that triggers a permission prompt, an idle/elicitation notification, a tool
failure and an interrupt. Also check whether `SessionStart` fires for `http` hooks interactively.

Progress 2026-12-18: hooks installed in `~/.claude/settings.json` (user-approved; backup
`settings.json.vibeos-backup-*`). Raw capture on via `VIBEOS_CAPTURE_DIR=data/captures` in `.env`
→ `data/captures/claude-code.jsonl`. Desktop-app sessions already deliver PreToolUse with
`prompt_id`, `effort`, `scratchpad_dir`. Waiting for permission/notification/failure samples.
Remove `VIBEOS_CAPTURE_DIR` from `.env` when done (payloads are unredacted).
2026-12-19: PermissionRequest captured (desktop app + interactive CLI), fixtures
`permission-request.{desktop,cli}.json` (VOS-091). Notification/failure samples still missing.

- AC: sanitized fixtures for PermissionRequest, Notification, PostToolUseFailure (+ StopFailure if
  reproducible) in `packages/integrations/claude-code/fixtures/`; tests use them; mapping table in
  `docs/integrations/claude-code.md` updated with observed/not observed.
- AC: if `SessionStart` does not fire over http, document it and decide (ADR) whether to add a
  tiny `command` hook fallback.

### VOS-096 · P1 · in-progress — Every Claude session knows what a K10 prompt is · deps: VOS-091

ADR-044. `installHooks` always adds the `# vibeos-k10-prompts` SessionStart echo
(`K10_PROMPT_TEXT`). Test: `claude-code.test.ts` "K10 prompt instruction". Close once a session
started after `pnpm hooks:install` acts on a prompt spoken on the K10 instead of refusing it.
ADR-045 (same task): `NEXT_PROMPT_TEXT` keeps decisions out of `Next:`; they go to
`AskUserQuestion`, which the K10 answers with one hold.

### VOS-093 · P1 · done — Keep Claude's question dialog answerable while the K10 waits · deps: VOS-091

ADR-042. The answer hook moved from `PreToolUse` to `PermissionRequest(AskUserQuestion)`; a
dialog answer or the turn end releases the device copy (`settledQuestion`). Tests:
`apps/server/test/questions.test.ts`, `claude-code.test.ts` (real desktop fixture).

- AC: after `pnpm hooks:install --answers`, the desktop card is answerable while the K10 shows the
  question, and a K10 answer still reaches Claude. Checked live in the desktop app 2026-12-19.

### VOS-034 · P1 · todo — Answer hook in an interactive terminal (needs user)

The user runs `claude --settings <temp file from hooks:install --settings … --answers>`
interactively against the dev server and asks Claude to use AskUserQuestion. Record what the
terminal shows while the hook is held (dialog or spinner?), whether Esc cancels it (server should
log `cancelled`), and how release/expiry behave. Capture the real PreToolUse payload
(`VIBEOS_CAPTURE_DIR`) to replace `fixtures/ask-user-question.from-docs.json`.

- AC: claude-code.md "not documented" items resolved; window default revisited (ADR-015 cost).

### VOS-033 · P2 · todo — Answer Codex `requestUserInput` (VibeOS-run threads) · deps: VOS-014

In the app-server client, open a `QuestionBroker` entry for `item/tool/requestUserInput` and
reply `{answers: {[id]: {answers: [label|text]}}}`. Needs `experimentalApi`. `isSecret` questions
are never shown on the K10 (dashboard only). On `serverRequest/resolved`, release the entry.
Approvals stay unanswered (ADR-014/015).

### VOS-028 · P1 · todo — Codex hooks on the real install (needs user)

User: install Codex, log in, run `pnpm codex-hooks:install`, trust the hooks via `/hooks`, use
Codex with `VIBEOS_CAPTURE_DIR` set. Agent: replace `fixtures/hooks-from-docs.json` with real
PreToolUse/PostToolUse/PermissionRequest/Stop/Interrupt payloads and fix the mapping.

- AC: a normal interactive turn ends `completed`; an approval prompt shows `waiting_for_approval`.

### VOS-048 · P1 · todo — Capture a real Slack MCP tool result · deps: VOS-049

Call `slack_read_channel` / `slack_search_public_and_private` once with a real token, save a
sanitized fixture under `packages/integrations/slack/fixtures/`, and fix `parseMessages` if the
format differs from the assumed JSON `{messages:[…]}` (it currently throws on non-JSON).

- AC: tests run against the captured fixture; doc marks the result format verified.

### VOS-049 · P1 · todo — Slack app setup + live OAuth verification

Create the Slack app with the read-only user scopes in `docs/integrations/slack.md`, connect from
the dashboard, verify token refresh and disconnect. Needs the user (workspace admin approval).

### VOS-050 · P2 · todo — Verify the Codex driver live · deps: Codex installed + logged in

Run `CodexAppServerDriver` against a real `codex app-server`: create/resume thread, turn,
interrupt, one command-execution approval relayed via a confirmed `agent.resolve_approval`.
Supersedes the client half of VOS-014; `thread/list` discovery remains.

### VOS-051 · P2 · todo — Voice intent to interrupt an agent session

"Stop Claude in api" → propose `agent.interrupt` (confirm on device). Capability and route exist;
only the parser rule and gateway branch are missing.

### VOS-014 · P2 · in-progress — Codex app-server client (VibeOS-run threads + discovery)

Driver for start/resume/turn/interrupt/approvals is built (VOS-043, mocked tests only). Remaining:

stdio JSON-RPC client: `thread/list` for discovery, feed
`normalizeCodexMessage` into `store.ingest`, restart with backoff. Never answers approvals.

- AC: e2e test against a real `codex app-server` (skipped with a message when absent), reusing the
  isolated-`CODEX_HOME` technique; fixtures already in `packages/integrations/codex/fixtures/`.

### VOS-020 · P1 · in-progress — K10 hardware bring-up

2026-12-19 · Beacon on DFRobot 0.9.8 boots, shows offline and live Home, polls over Wi-Fi
with token auth, advances with A and opens Details with B. Measured both LVGL fonts over USB.
Uploaded pixel-based clipping and wrapping. All 190 installed advances matched LVGL.
Home and Details photos pending. Claude now strips reminder blocks from incoming prompts.
Details showed raw `<task-notification>` text from tasks stored before that fix, and little
else. The device summary now cleans stored tasks and adds `la` (last action), `run` and `n`;
Details shows Task, Latest (or the reply/alert), and run time. Needs `pnpm k10:install`.
Live test: answering from the K10 works, but took 49 s of the default 60 s window. The summary
now sends `qe` (seconds left); Home shows it on the question card, and Details says "Answer in
terminal" once the window closed. Use `VIBEOS_ANSWER_WINDOW_SECONDS=240` with the K10.

- AC: every Beacon screen (Home, Confirm, Question/Send, Session, System, Voice) works from a
  live server over Wi-Fi with token auth. Check text fit, keys, chords and LEDs against
  [Beacon's verification list](../apps/k10-alt/README.md#firmware-and-verification) (ADR-025).
- Also check the question screen (VOS-032): open, pick, hold-B confirm, release, close on expiry.
- Also time a full screen change and a robot blink (flush cost; ADR-024 budget).
- VOS-065 polish: check that corner pixels look round, `HINT` text is readable off-axis, no
  half-drawn regions show between draws and `show_draw()`, and blink/eye timing looks natural.

### VOS-022 · P1 · todo — Probe K10 firmware for speech APIs · deps: device on hand

Run `apps/k10/tools/probe.py` on the K10 (MicroPython 0.9.8+). Also test whether a file written
by `mic.recode_sys`/`recode_tf` can be read with `open()` and its WAV header (rate/bits/channels).

- AC: probe output summarized in `docs/integrations/voice.md`; capability table updated with
  verified/absent per API. No speculative bindings.
- VOS-055 wired push-to-talk (`config.VOICE`, `mic.recode_sys` → `/api/voice/audio`): check the
  `/vibeos.wav` path and that the server's STT accepts the K10's WAV. 2026-12-19 (VOS-094):
  Beacon's RAM-recorded WAV (16 kHz, 16-bit mono) is accepted and transcribed on the device.

### VOS-056 · P3 · todo — K10 robot head as a BMP · deps: VOS-020

`screen.draw_sys_img` shows a BMP from flash (source-verified, one LVGL image object per
image/position). Try the Blender-rendered `head.webp` as a BMP with the pixel face drawn on top,
if z-order allows; keep the rect head as fallback. AC: same moods, no extra flicker.

### VOS-057 · P3 · todo — K10 pocket detection · deps: VOS-020

Use the light sensor (dark) or accelerometer (face-down / shake) to lock touch and dim the screen
in a pocket; measure thresholds on the device first. Never a confirm gesture (ADR-024).

### VOS-066 · P3 · todo — K10 animation during the poll · deps: VOS-020

`main.py` polls synchronously every 3 s; the robot freezes while a request waits (up to the
socket timeout when the Mac is away). Measure on the device first; if visible, shorten the
timeout or poll less often while offline. No threads unless measured.

### VOS-023 · P1 · blocked — Decide K10 voice platform · deps: VOS-022

If MicroPython has no ASR: choose between an Arduino K10 client (documented offline ASR, no
documented TTS) and MicroPython without on-device recognition. Needs the user's decision; record
as ADR. If ASR exists: bind it to `on_voice_command` in `main.py` with tests for the table.

### VOS-024 · P2 · todo — Mode B audio transport · deps: VOS-022

If WAV files are readable: push-to-talk → record → upload `POST /api/voice/audio` (token auth,
size cap, WAV only) → STT → `parseIntent` → response.

- AC: end-to-end on hardware; server rejects non-WAV/oversized bodies; audio not persisted.

### VOS-025 · P2 · in-progress — Speech-to-text provider (Mac, local first)

Interface + `/api/voice/audio` + `CommandStt` (`VIBEOS_STT_COMMAND`, any local CLI) are built
(ADR-020). Remaining: pick and document a default engine (evaluate whisper.cpp / macOS speech),
test with a real fixture WAV. No cloud default; cloud providers opt-in with keys only in `.env`.

- AC: ADR with the choice; provider swap without touching intent code; test with a fixture WAV.

### VOS-026 · P3 · todo — Spoken responses without on-device TTS

Mac side done: `POST /api/voice/tts` (macOS `say` → 16 kHz stereo WAV, verified). Remaining: K10
fetches and plays it (`speaker.play_tf_music` needs a TF card and stereo WAV). After VOS-022/023.

### VOS-027 · P3 · todo — LLM intent parser (optional)

Parse free text with a configurable LLM into the same `voiceIntentSchema`; the rules parser stays
the default and fallback. Must not add any intent that changes agent state.

### VOS-015 · P2 · todo — Event retention

Prune events older than N days (default 14) and cap rows; never prune the latest event of an
active session. Run on startup and hourly.

- AC: config via env; test proving pruning keeps sessions intact.

### VOS-016 · P2 · todo — Dashboard session detail timeline

Detail panel lists the session's events (`GET /api/sessions/:key`) and filters the timeline.

- AC: click card → per-session events; no new dependencies.

### VOS-017 · P2 · todo — Integration health in `/api/system`

Report per agent: last event time, whether Claude hooks are installed in
`~/.claude/settings.json` (read-only check via `hasHooks`), Codex client state.

- AC: shown on dashboard header and K10 System screen.

### VOS-018 · P2 · todo — Run at login (macOS launchd)

`scripts/install-launchd.ts` writes a user LaunchAgent for `pnpm start`; uninstall flag.

- AC: documented in README; no root required.

### VOS-021 · P2 · todo — K10 attention alerts · deps: VOS-020

Blink LED and optional short sound when a _new_ attention item appears; respects a mute toggle.

- AC: no repeated alerts for the same item; works offline-to-online without alert storms.

### VOS-072 · P3 · todo — K10 haptic alerts (all-in-one case motor) · deps: VOS-020, VOS-071

Pulse the coin motor of the all-in-one case (`hardware/k10-allinone/README.md`: AO3400A low-side
switch, gate on P0/GPIO1 via PH2.0 J4) for a new attention item, with a distinct pattern for a
question/confirm. Off by default behind a config flag; respects the VOS-021 mute toggle.

- First verify on the device: `unihiker_k10` `pin(0).write_digital`/`write_analog` (or
  `machine.PWM` on GPIO1), that P0 is free in both clients, and that a ~100 mA pulse does not
  brown out the 3V3 rail.
- AC: pattern logic pure and CPython-tested; hardware call isolated like the other device I/O;
  Beacon (default, ADR-025) first; flag off = no behaviour change; tested on a K10 with the motor.

### VOS-019 · P3 · todo — Subagent awareness

Use `agent_id`/`agent_type` from Claude payloads to show subagent activity under the parent session.

### VOS-075 · P2 · in-progress — Dictate a prompt to a session from the K10 · deps: VOS-020

2026-12-19 · Hold A+B 3 s on Details records `PROMPT_SECONDS`, uploads to
`/api/voice/prompt/:sessionKey`, and opens a confirm for `agent.send_message` (ADR-026).
Busy sessions get 409. Server and K10 tests pass. Done once tried on hardware, which needs
`VOICE = True` in `apps/k10-alt/config.py` and `VIBEOS_STT_COMMAND` (e.g. whisper.cpp).
2026-12-19 · Tried on hardware: STT and confirm worked; the prompt ran via `claude -p` and was
not visible in the open desktop window → VOS-076.

### VOS-076 · P2 · done — Deliver confirmed messages live into the open Claude window · deps: VOS-075

ADR-027. The observation hook forwards `CLAUDE_CODE_MESSAGING_SOCKET`; `agent.send_message`
posts to that inbox socket so the turn runs in the open window, else falls back to `claude -p`.
Unit/server tests pass; the hook header was probed live with Claude Code 2.1.337. Done once
re-installed hooks (`pnpm hooks:install`) and a dictated prompt shows up live in the desktop app.
2026-12-19 · Live delivery confirmed on hardware. Follow-ups done: the VibeOS label is stripped
from the recorded task; the reply (`why`) is sent up to 240 characters and Details shows 4 lines
(task 1 line); dictated requests that need a decision are asked with `AskUserQuestion`.

### VOS-079 · P2 · in-progress — Hold-to-talk feedback for dictated prompts · deps: VOS-075

ADR-030. A+B on Details shows a full "Keep holding" screen with a large bar and blue LEDs for
1.5 s (was an unlabelled 3 s bar), "Speak now" with red LEDs, a "Send prompt?" confirm that
shows only the spoken text and records again on A+B, and "Sent to <project>." on Home. Tests
and previews `talk-hold`, `talk-speak`, `talk-send`. Done once tried on hardware.

### VOS-077 · P2 · in-progress — Claude usage limits on the K10 Home · deps: VOS-076

ADR-028. Status line + driver feed `lim` in the device summary; Home bars beside vibo, System
lists time to reset. Tests pass; preview `home-limits`, `system-limits`. Done once the status
line is installed and the numbers show on hardware.
2026-12-19 · The desktop app sent no status line reading, so ADR-029 adds a probe (tiny Haiku
call, every 15 min while a K10 polls). Needs Claude Code newer than 2.1.170 (`claude update`).

### VOS-080 · P2 · in-progress — Denser Beacon Home card · deps: VOS-067

ADR-031. Home loses the A/B legends; the card uses the room for the task, the attention reason
or last tool (2 rows) and `agent / ago / ran / events` from existing summary fields (no server
change). A swaps the card at once (a slide/fade was tried and removed at the owner's request).
Tests and previews `home-card`, `home-card-details`. Done once the card is checked on hardware.

### VOS-081 · P2 · in-progress — No key legends on any Beacon screen · deps: VOS-080

ADR-032. The A/B legend row is gone from Details, System, Question, Answer review, Confirm,
Terminal, Voice and Talk too. Each screen runs to the hold strip and ends in a note and a key line
in plain words; every B hold that sends says "Hold B to ..." and what it sends (a test checks all
preview screens). Details gets Home's meta line and six rows for task and reply; question pages
show 11 rows. Done once the screens are checked on hardware.

### VOS-082 · P2 · in-progress — Push-to-talk: record only while A+B are held · deps: VOS-079

ADR-033. `main.record()` runs the firmware's own I2S-to-WAV loop and stops within 32 ms of letting
go of A or B (Details keeps its 1.5 s hold first; Home records as soon as both are down). Clips
under 0.6 s are dropped, `RECORD_MAX_SECONDS` (30) caps a stuck key, other firmware falls back to
fixed `recode_sys`. Tests in `test_ui`/`test_device`. Done once recorded and sent on hardware
(the read-only REPL probe of the mic members failed; facts are from the DFRobot source).

### VOS-083 · P2 · in-progress — K10 lists only relevant sessions · deps: VOS-080

ADR-034. `/api/device/summary` filters on the server with `isRelevant()` (core): attention or an
open question always; else not ended, and running sessions until 30 min silent, others until
15 min. Counts and indicator follow the list; the dashboard still shows everything. Tests in
`core.test.ts` and `questions.test.ts`. Done once Home shows the shorter list on hardware.

### VOS-084 · P1 · in-progress — K10 Home brings what needs you to the front · deps: VOS-083

ADR-035. A new action, question, approval/input/error or finished turn (review) selects its card
on Home by itself, with a speech line ("web finished."). Only on Home, never with a key down,
not within 8 s of the user's last A, after any notice, and never away from a more urgent card;
arrivals during a flow come forward on return. Only changes the selection. Tests in
`test_ui.AutoFocus`. Done once seen on hardware.

### VOS-085 · P2 · in-progress — Claude's suggested next prompt on the K10 · deps: VOS-079

ADR-036. Claude Code's Tab suggestion reaches no hook, status line or transcript, so the opt-in
`pnpm hooks:install --next-prompt` SessionStart instruction asks Claude to end a reply with
`Next: <prompt>`. Stop → `payload.next` → `Session.suggestion` → summary `nx`. On Details, tap B →
`POST /api/next-prompt/:key` → "Send prompt?" confirm → hold B sends. Tests in
`claude-code.test.ts`, `core.test.ts`, `orchestration.test.ts`, `test_ui`/`test_view`/`test_device`;
preview `session-next`, `session-next-send`. Done once a live interactive session shows a `Next:`
line on the K10 and it is sent from the hardware.

### VOS-086 · P2 · in-progress — Beacon Home hierarchy and Details actions · deps: VOS-080/081/085

ADR-038. Home and Details use short waiting labels and show question time as `m:ss`.
Details keeps four reply rows above a one-line suggestion. A cycles outlined actions and
polls preserve selection. B opens review or explains the hold for Dismiss or Talk. Hold B sends.
Check the new layout, Dismiss and suggestion review on a physical K10 before closing.

### VOS-088 · P1 · in-progress — Diagnose K10 voice commands · deps: VOS-087

Show clip duration and distinguish an empty transcript from an unrecognized Home command.
Keep a late B press after holding A to leave Details from recording a Home command.
Verify a spoken status request on the K10 using the local speech recognizer.

### VOS-089 · P1 · in-progress — “Yes commit” for the selected K10 session · deps: VOS-075

Pin the selected session at recording time. Propose “Commit the changes” for review only.

### VOS-090 · P1 · in-progress — Scroll clipped text throughout Beacon · deps: VOS-086

Keep the full project name, scroll clipped lines within their bounds and preserve question timers.

## Done

- VOS-095 Whisper's non-speech labels are not prompts: `cleanTranscript()` drops `(static)`,
  `(indistinct chatter)`, `*music*` and `[BLANK_AUDIO]`, so a clip without words gets 422 "No
  speech heard." and the K10 shows "Not sent". A K10 dictation was delivered as "(static)" on
  2026-12-19.
- VOS-094 Talk rewritten (ADR-043): records into a RAM buffer allocated at boot instead of
  flash (the flash loop dropped ~12% of the audio and blocked ~1 s per second spoken after
  release), uploads header + PCM from RAM (`vibeos_client.post_pcm`), 0.8 s B hold on Talk,
  running clock, failures stay on screen, Discard returns to Talk. A+B on Details no longer
  records. On 2026-12-19 a dictated prompt to an idle session showed the right words on the K10
  and a B hold sent it; the uploaded clip was checked on the Mac (header = data, levels).
- VOS-092 Hold B on Talk records a prompt (ADR-041): superseded by VOS-094 / ADR-043.

- VOS-091 Allow/Deny Claude permission prompts from the K10 (ADR-040): opt-in
  `pnpm hooks:install --approvals` → `POST /hooks/claude-code/permission`, held up to
  `VIBEOS_APPROVAL_WINDOW_SECONDS` (300) by `PermissionBroker`; Allow/Deny on Details → review →
  hold B, or a dashboard click; audit `permission.decided`. On 2026-12-19, a Bash prompt in a
  desktop-app session was allowed from a physical K10 twice. Deny not yet tried on the device.
- VOS-087 Recording panel instead of the voice bars (ADR-037): while recording or transcribing,
  an outlined panel covers the lower part of Home (y 166) or Details (y 146), drawn once before
  the I2S loop. Previews `voice-listening`, `talk-speak`, `talk-transcribing`, `voice-too-short`.
  Seen working on the K10 on 2026-12-19.
- VOS-074 One device everywhere: site and marketing renders redone with the all-in-one case
  (`hardware/k10-allinone/render_hero.py`: hero, stand/clip/carabiner triptych, keys, back, flat
  lay, turntable; Beacon screens). Landing page case section, render notes and `site/media/`
  updated; the old cradle/kickstand/carabiner images removed. `hardware/k10-enclosure/` stays as
  the base design (power, polarity, LiPo safety docs).
- VOS-073 Root README with four Blender renders of the VOS-071 enclosure and Beacon.
  Links to setup, controls, the v0.2.0 ZIP and all four STLs. Hardware verification remains open.
- VOS-064 Landing page in `site/` (plain HTML/CSS + vanilla JS, data in `site/content/*.js`,
  checked by `scripts/site-content.test.ts`), deployed by `.github/workflows/pages.yml` to
  https://ruskevych.github.io/vibeos/.

- VOS-071 All-in-one K10 enclosure, `hardware/k10-allinone/` (hardware only). T-shaped back leaf
  on a 2 mm steel pin: kickstand (55° hard stop, 30° lean), spring-clip tongue a strap slides
  under, 13 MagSafe-pattern 4 × 2 disc pairs; 8 steel washers in the shell lock the leaf against
  the clip. Carabiner tunnel, A/B flexure keys (round dish vs ridged pill, recessed wells), coin
  ERM cradle + MOSFET driver tray + PH2.0 route (firmware: VOS-072). Parametric Blender script with
  self-checks, STLs, renders, README (print, BOM, wiring), RESEARCH. Not printed or fitted.

- VOS-070 VibeOS v0.2.0 pre-release with Beacon as the default in the K10 ZIP.

- VOS-069 Make Beacon the default for K10 installs, ZIPs and previews (ADR-025).
  Keep classic available and run both suites in CI.

- VOS-067 [Beacon](k10-alt-ui.md) in `apps/k10-alt/`, separate K10 client with 15 paired
  preview scenarios and hold-only sends. Device testing remains under VOS-020/022.

- VOS-065 K10 release polish (visual only; no input, safety, API or server change). Research +
  per-screen audit in `docs/k10-ui-research.md`. Layout system in `view.py`: `HINT` text colour
  (≥ 4.5:1; `FAINT` only for lines), `GAP_S` spacing step, `footer_hint()` for how-to/safety
  lines right above the keys, rounded outlines with corner pixels (no notch). Screens: Question
  header on the grid with the option position; Confirm/Session boxes sized to content; System as
  key/value columns with on/off values; Voice shows what you said in the top bar and continues a
  long reply under the bubble; empty/offline Home labels. Robot: blink gaps vary 2.4–6.8 s, eyes
  pass through the middle. Tests for contrast, footer placement, corners, blink/eye timing; three
  new preview scenarios. Not on hardware.
- VOS-063 K10 release + setup guide. `pnpm k10:bundle` → `dist/vibeos-k10-v<version>.zip`
  (device files, `config.example.py`, K10 README, LICENSE, `INSTALL.txt`; own reproducible zip
  writer, no dependency). `pnpm k10:install` asks Wi-Fi (password hidden), takes the token and port
  from `.env`, suggests the LAN IP, writes `apps/k10/config.py` (0600) and uploads with mpremote
  (`uvx mpremote` fallback), then resets. Helpers + tests in `scripts/lib/k10.ts`. New
  `docs/SETUP.md` (server, Claude Code, Codex, K10, troubleshooting). Tested with a fake mpremote
  and `unzip -t`; not run against a real K10.
- VOS-062 Community files: `CONTRIBUTING.md`, `SECURITY.md` (private reporting via GitHub
  advisories, now enabled on the repo; security model in short; out of scope), `CODE_OF_CONDUCT.md`
  (adopts Contributor Covenant 2.1 by link; reports to the maintainer by email), issue forms (bug,
  feature) + `config.yml` security link, PR template; `repository`/`homepage`/`bugs` in
  `package.json`; README links them; internal branch name dropped from the render notes.
- VOS-060 Repository made public (github.com/ruskevych/vibeos). History rewritten first with
  `git filter-repo --strip-blobs-with-ids` to drop the four old `k10_enclosure.blend` blobs that
  embedded a home path (those commits lose that file); `main` force-pushed, old `claude/*` remote
  branches deleted. All commit hashes before this entry changed.
- VOS-061 Open-source sanitize pass: real `tool_use_id` in
  `claude-code/fixtures/headless-session.json` replaced by a fake one; `k10_enclosure.blend`
  re-saved headless (render path `//previews/`, no home folder; same 14 objects / 16120 verts);
  `.gitignore` gains `.claude/worktrees/` (was only in a local exclude) and `*.blend1`.
- VOS-059 Public README + product renders. `README.md` rewritten for outside readers (pitch,
  K10 screen gallery, features, quickstart, architecture, build the device, add your own agent,
  security, contributing). Cycles renders (hero, lineup, kickstand, carabiner, flat lay,
  turntable GIF) in `docs/media/` from `hardware/k10-enclosure/render_hero.py` + `k10_hero.blend`
  (stand-in board, not DFRobot's model); screens rendered off-device from VOS-055's preview.
  Techniques and sources: `docs/design/blender-render-notes.md`. MIT `LICENSE` added.
- VOS-058 K10 alignment pass (visual only; no behaviour, key or safety change): one layout grid
  in `view.py` (`M`, `RIGHT`, `PAD`, `X_ICON`, `X_TEXT`, `X_TITLE`, `ROW_H`, `BOX_TOP/BOT`,
  `RADIUS`) used by all 12 preview screens; `rt()` right-aligns at one edge with a proportional
  width estimate (`est_w`, Arial advances); `on_line()`/`icon_on()` centre icons, chips and the
  mini robot on their text line; robot on the margin, bubble as tall as the head; boxes share
  padding and radius. `AlignmentTest` in `tests/test_view.py`. Not on hardware.
- VOS-055 K10 UI overhaul (ADR-024): the K10 becomes a pocket controller. Hardware checked
  against the DFRobot firmware source (no touch panel; `draw_text` strip clear; proportional chip
  font). New `view.py` (display list + dirty-rect `Painter`), `faces.py`; `ui.py` gains `Keys`
  (hold fires at 0.8 s, A+B chords), `Touch` (flagged, locked until A+B hold), `anim` (dashboard
  animations as ≤4 frames/s). Screens Home/Confirm/Question/Send/Session/System/Voice with two
  soft keys; only hold B sends — the K10 action confirm moved from "press A" to "hold B" (voice
  says "Hold B to confirm"). `/api/device/summary` lists pending `actions`. Push-to-talk upload.
  Off-device preview `apps/k10/tools/preview.py`; skill `.claude/skills/k10-ui`. Not on hardware.
- VOS-054 "open in terminal" (ADR-023): execute capability `agent.open_terminal`, route
  `POST /api/agents/:agent/sessions/:id/terminal`; confirm → `open` of a self-deleting
  `.command` script (`cd` + driver `resumeCommand`) in the default `.command` app (Terminal.app).
  Needs `VIBEOS_PROJECT_ROOTS` and a recorded session folder; macOS only. Verified on a scratch
  server with `VIBEOS_CLAUDE_BIN=echo`; Codex resume not tried (not installed).
- VOS-053 Session detail "resume" row: copyable `cd <folder> && claude --resume <id>` (Codex:
  `codex resume <id>`, syntax from the docs, not tried: Codex not installed). Claude/Codex
  `prompt.submitted` now record `cwd`; sessions seen before that get the bare command plus "run it
  in the <project> folder". VibeOS never runs it. Clipboard falls back to selecting the text.
- VOS-052 Robot mascot (ADR-022). Original robot head modelled and rendered by a Blender script
  (`assets/robot/build_robot.py`), 9 pixel faces in `assets/robot/faces.json`. Dashboard: rendered
  head with a live SVG face in a "buddy" card above "needs you" (speech bubble with mood line or
  the last prompt reply), small vector heads in the header, prompt box and question boxes; moods
  from sessions/questions/actions/WS state, thinking while `/api/voice/converse` is pending, a
  happy/sad reaction after an answer or confirmed action; reduced-motion respected. K10: robot
  band on Home and the offline screen, drawn with `screen.draw_rect`, ASCII fallback, happy/sad
  reaction for 3 s; controls unchanged. Not run on K10 hardware.
- VOS-035 UI rework, terminal style (ADR-021). Dashboard split into ES modules (`app.js`,
  `question.js`, `panels.js`, `dom.js`): "needs you" queue (Claude-style question picker with
  1-9/↑↓/Space/Enter/Esc-Esc + clicks, pending actions, attention, proposed tasks), one-line
  sessions with ended folded, right pane tabs activity/tasks/system (new: `/api/system`) or the
  session detail with its own events, bottom prompt + status line. K10: one home list (questions
  first, then attention, sessions, System); A move, hold A up, B pick, hold B sends/dismisses;
  System screen holds Mute/Focus; hint row. Browser-checked on a scratch server; K10 not run on
  hardware (cursor shown by color; an inverse bar needs a verified rect call, VOS-020).
- VOS-031 Answer Claude `AskUserQuestion` from VibeOS (ADR-015): opt-in `hooks:install --answers`,
  `POST /hooks/claude-code/ask` (held ≤ `VIBEOS_ANSWER_WINDOW_SECONDS`, fail-open 204),
  `QuestionBroker`, `/api/questions*`, core `questions.ts`. Live-verified with `claude -p` 2.1.170.
- VOS-032 K10 question screen (A move, B pick, hold-B confirm, "Answer in terminal") and dashboard
  answer box with free text. K10 logic unit-tested only; not run on hardware.

- VOS-001 Monorepo, TypeScript (type stripping), ESLint/Prettier, CI workflow.
- VOS-002 AI-native docs: AGENTS.md, CLAUDE.md, .codex/config.toml, docs/*.
- VOS-003 Core model, reducer, attention queue, overview, device summary (+ tests).
- VOS-004 Server: Fastify, node:sqlite store, migrations, ingestion + dedup, read APIs, WS, auth.
- VOS-005 Claude Code adapter + non-destructive hook installer; real headless e2e verified.
- VOS-006 Codex mapper (docs-based) + capability doc.
- VOS-007 Dashboard: overview, attention queue, session cards, detail + dismiss, live timeline.
- VOS-008 K10 client draft (pure logic tested under CPython).
- VOS-013 Codex hooks adapter: `normalizeCodexHook`, `POST /hooks/codex`, `pnpm codex-hooks:install`
  (curl forwarder); lifecycle + failure payloads live-captured via `codex exec`.
- VOS-012 Codex verified (0.179.0): generated schema, live app-server capture, mapper fixed
  (new request types, `idle` ignored, `systemError`, `emittedAtMs`, project from `thread.cwd`),
  strategy ADR-014.
- VOS-030 Safe agent control designed: ADR-017 (levels, pending actions, trusted surfaces, audit).
- VOS-040 Core permission levels, pending actions, unified task model + dedup; ADR-016..020.
- VOS-041 `packages/orchestration`: `AgentProvider`, capability registry, project roots, handoff.
- VOS-042 Claude Code driver (`claude -p` stream-json, verified live) + skill discovery.
- VOS-043 Codex app-server driver + JSON-RPC (mocked tests; live check VOS-050).
- VOS-044 Slack MCP client, OAuth PKCE + token file, reader, task extraction, triage (mocked).
- VOS-045 Voice: orchestration intents, conversation context, corrections, STT/TTS interfaces.
- VOS-046 Server: migration 002, orchestrator, confirmed actions, routes, voice gateway, say TTS.
- VOS-047 K10 confirm screen (A/B) and dashboard panels for actions, tasks, Slack, voice.
- VOS-009 Voice foundation: `packages/voice` (intents, rules parser, responses),
  `POST /api/voice/intent`, K10 `voice.py` + focus/mute + button fallback, `tools/probe.py`.
- VOS-068 Diagnosed "no Codex sessions on the dashboard": `~/.codex/hooks.json` was never
  installed (0 `codex` events in the DB). Codex here is the ChatGPT app's bundled CLI
  (0.171.0-alpha.13, `hooks` feature stable); a scratch `codex exec` with that binary reached
  VibeOS and showed a codex session. Fix is environmental: `pnpm codex-hooks:install` + trust.
