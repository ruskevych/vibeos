# Voice interaction

Voice is a first-class VibeOS interface. This doc separates **verified** facts from open
questions. Rule: no code calls a hardware speech API until it has been verified on the device.

## K10 speech capabilities: what is documented (checked 2026-12-18)

Sources: unihiker.com/wiki/K10 (MicroPython getting started + examples, Arduino code reference,
Mind+ blocks reference, Mind+ examples), learn.dfrobot.com lesson 6, wiki.dfrobot.com/dfr0992-en.

| Capability                                             | MicroPython (our firmware)                                | Arduino C++                                                                                                                        | Mind+ blocks                                                                                                 |
| ------------------------------------------------------ | --------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Offline speech recognition (wake word + command words) | **Not documented**                                        | `asrInit(mode, lang, wakeUpTime)`, `addASRCommand(id, cmd)`, `isWakeUp()`, `isDetectCmdID(id)`; modes ONCE/CONTINUOUS, langs EN/CN | Yes: wake word "Hi Telly" (lesson also "Jarvis"), command IDs 0–199, 2–5 syllables, no single-syllable words |
| Speech synthesis (TTS)                                 | **Not documented**                                        | **Not documented**                                                                                                                 | A "speech synthesis" block appears in lesson 6 (image only)                                                  |
| Record audio to WAV                                    | `mic.recode_sys(name, time)`, `mic.recode_tf(name, time)` | `recordSaveToTFCard(path, time)`                                                                                                   | Yes                                                                                                          |
| Play WAV                                               | `speaker.play_sys_music(f)`, `speaker.play_tf_music(f)`   | `playTFCardAudio(path)`, `playTone(freq, beat)`, built-in melodies                                                                 | Yes; TF WAV playback "only supports two-channel stereo"                                                      |
| Raw mic samples / streaming                            | Not documented                                            | `readMICData()` (one sample per call)                                                                                              | —                                                                                                            |

Not documented anywhere for MicroPython: WAV sample rate/bit depth/channels, max recording
length, whether `_sys` files can be opened with `open()`, ASR/TTS vs Wi-Fi conflicts. The docs do
warn that camera AI features and Wi-Fi cannot run together on MicroPython 0.9.8.

**Consequence:** offline commands (Mode A) and on-device TTS are not implementable on our
MicroPython firmware from documented APIs. They may exist undocumented — `apps/k10/tools/probe.py`
lists what the firmware exposes (VOS-022). If they don't, the options are an Arduino-based K10
client (documented ASR, still no documented TTS) or keeping MicroPython without on-device voice
(VOS-023, needs an ADR and the user's call).

## Architecture (implemented, hardware-independent)

```
K10 offline command id ─▶ apps/k10/voice.py handle_command()
                           ├─ local: next/previous session, focus, mute, repeat (no server)
                           └─ intent ─▶ POST /api/voice/intent {intent}
transcript (any STT) ─────────────────▶ POST /api/voice/intent {text} ─▶ parseIntent()
                                                     │
                       @vibeos/voice respond(intent, sessions) ─▶ {speech, deviceAction?, supported, requiresConfirmation}
                                                     │
K10 apply_response(): show/speak `speech`, apply UI-only deviceAction
```

- `packages/voice` — pure: `VOICE_INTENTS`, `voiceIntentSchema`, `parseIntent()` (rules parser),
  `respond()` (short TTS-friendly sentences: "Two agents are working.", "Codex needs your
  attention.", "Nothing needs your attention.", "Codex completed its task.").
- Intent detection is provider-independent: any STT or LLM front end must emit the same
  `{intent, slots}` object; `respond()` never knows how it was produced.
- Responses are composed on the Mac so the firmware stays small and logic is tested once.
- Device actions are UI-only: `switch_session`, `select_session`, `show_attention`, `mute`, `focus`.
  The K10 ignores any other action type.

## Offline command table (`apps/k10/voice.py`)

| ID  | Phrase              | Handling                           | Button equivalent            |
| --- | ------------------- | ---------------------------------- | ---------------------------- |
| 0   | vibe status         | intent GET_AGENT_STATUS            | Home status line             |
| 1   | next session        | local                              | A                            |
| 2   | previous session    | local                              | hold A                       |
| 3   | show attention      | local + intent GET_ATTENTION_QUEUE | Home (needs-you rows first)  |
| 4   | focus mode          | local toggle                       | System → Focus (B)           |
| 5   | mute notifications  | local toggle                       | System → Mute (B)            |
| 6   | repeat last message | local                              | last message stays on screen |

Wake word is not configurable in any documented MicroPython API; Mind+ uses "Hi Telly".

## Intents

| Intent                 | Slots                                      | Behavior                                                                                                                                                                                         |
| ---------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| GET_AGENT_STATUS       | —                                          | working count + attention summary                                                                                                                                                                |
| GET_SESSION_DETAILS    | target?                                    | agent, project, status, task; selects it on the device                                                                                                                                           |
| GET_ATTENTION_QUEUE    | —                                          | count + most urgent item; cursor to first item on Home                                                                                                                                           |
| SWITCH_SESSION         | target: next/previous/name                 | device navigation                                                                                                                                                                                |
| SUMMARIZE_ACTIVITY     | —                                          | last-hour counts from session state                                                                                                                                                              |
| SEND_AGENT_INSTRUCTION | target, instruction, project?, newSession? | via `/api/voice/converse`: proposes `agent.send_message` (existing session) or `agent.create_session` (asks "Which project?" if missing) → `confirm_action`. `/api/voice/intent` stays read-only |
| HANDOFF_SESSION        | target, agent                              | proposes `agent.handoff` → `confirm_action`                                                                                                                                                      |
| CHECK_SLACK            | —                                          | runs Slack triage (read-only) and speaks the count + first proposed task                                                                                                                         |
| CREATE_TASK            | instruction                                | creates a task with `approvalStatus: proposed`, source `voice`                                                                                                                                   |
| LIST_TASKS             | —                                          | counts of proposed/approved tasks                                                                                                                                                                |
| CONFIRM                | —                                          | **never confirms**: answers "Hold B to confirm…"                                                                                                                                                 |
| CANCEL                 | —                                          | cancels this device's pending action, `stop_speech`                                                                                                                                              |
| MUTE_NOTIFICATIONS     | on?                                        | device toggle                                                                                                                                                                                    |
| ENABLE_FOCUS_MODE      | on?                                        | device toggle; LED stays green for review-only attention                                                                                                                                         |

## Voice gateway (ADR-020, `apps/server/src/voice-gateway.ts`)

```
K10 / dashboard text ─▶ POST /api/voice/converse {text | intent | interrupt}
K10 WAV recording   ─▶ POST /api/voice/audio (audio/wav) ─▶ SpeechToText ─▶ converse
K10 Details dictation ─▶ POST /api/voice/prompt/:sessionKey ─▶ SpeechToText ─▶ pending
                         agent.send_message (transcript as spoken, no intents; ADR-026)
                         ─▶ after B hold: live into the open window (ADR-027), else claude -p
                         resolveUtterance(text, context)  — follow-ups ("and web?"),
                         corrections ("no, I meant codex"), answers to "Which project?"
                         ─▶ {kind: command|question|conversation|confirm|correction|interrupt|unknown,
                             speech, deviceAction?, pendingAction?}
POST /api/voice/tts {text} ─▶ TextToSpeech ─▶ WAV (16 kHz, 16-bit, stereo: K10 TF playback is stereo-only)
```

- Context is per device (`X-Device-Id`), last 6 turns, expires after 5 minutes.
- Interruption: `{interrupt: true}` or "stop"/"cancel" returns `stop_speech`; cancel also cancels
  the device's pending action.
- STT: `VIBEOS_STT_COMMAND` (local engine, e.g. whisper.cpp; run without a shell). Not configured
  → `/api/voice/audio` answers 503. TTS: macOS `say` (verified output format) or none.
- Device actions added: `stop_speech`, `confirm_action {actionId, preview}`. The K10 shows a
  CONFIRM screen; holding B confirms (POST `/api/actions/:id/confirm` with the device token), A cancels (ADR-024).

## Safety

Voice never approves operations, runs commands, or bypasses agent permissions. State-changing
intents only create pending actions; a spoken "yes" never confirms — only a B hold on the K10 or the
local dashboard does (ADR-017). Agent approval prompts are not answerable by voice.

## Mode B (natural language) — K10 checks

Built: Mac-side STT hook, TTS, conversation context, `/api/voice/audio` + `/api/voice/tts`.
K10 push-to-talk (VOS-055, `config.VOICE`; Beacon records while A+B are held, ADR-033) → streamed upload →
reply on the device. On 2026-12-19 the K10 reached upload review and received a reply.
A USB probe confirmed 16 kHz, 16-bit mono and the streaming helpers on firmware 0.9.8.
With synthesized audio through the live local Whisper endpoint, “What are my agents doing?”
matched the status command. “Can you hear me?” transcribed correctly but matched no command.
Silence also produced an unmatched transcript. A transcript alone does not establish audio
quality. Beacon shows unmatched text only on the reply screen (VOS-088). To dictate arbitrary
text, record from Details. Playback of downloaded WAVs remains open (VOS-024..026).
