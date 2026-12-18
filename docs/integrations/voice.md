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
| 0   | vibe status         | intent GET_AGENT_STATUS            | Overview screen              |
| 1   | next session        | local                              | A                            |
| 2   | previous session    | local                              | hold A                       |
| 3   | show attention      | local + intent GET_ATTENTION_QUEUE | B on Overview                |
| 4   | focus mode          | local toggle                       | hold B on System             |
| 5   | mute notifications  | local toggle                       | hold B on Overview           |
| 6   | repeat last message | local                              | last message stays on screen |

Wake word is not configurable in any documented MicroPython API; Mind+ uses "Hi Telly".

## Intents

| Intent                 | Slots                      | Behavior                                                                                                     |
| ---------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------ |
| GET_AGENT_STATUS       | —                          | working count + attention summary                                                                            |
| GET_SESSION_DETAILS    | target?                    | agent, project, status, task; selects it on the device                                                       |
| GET_ATTENTION_QUEUE    | —                          | count + most urgent item; shows Attention screen                                                             |
| SWITCH_SESSION         | target: next/previous/name | device navigation                                                                                            |
| SUMMARIZE_ACTIVITY     | —                          | last-hour counts from session state                                                                          |
| SEND_AGENT_INSTRUCTION | target, instruction        | **recognized, never executed**: `supported:false, requiresConfirmation:true` until the control ADR (VOS-030) |
| MUTE_NOTIFICATIONS     | on?                        | device toggle                                                                                                |
| ENABLE_FOCUS_MODE      | on?                        | device toggle; LED stays green for review-only attention                                                     |

## Safety

Voice never approves operations, runs commands, or bypasses agent permissions. No intent changes
agent state today. Any future state-changing intent must require explicit confirmation on the
device and go through the control ADR.

## Mode B (natural language) — not built

Needs: (1) a verified way to get audio off the K10 (record WAV then read and upload it — read
access unverified), (2) a Mac-side speech-to-text provider (local first, e.g. whisper.cpp or
macOS speech; configurable), (3) optionally an LLM intent parser behind the same schema.
Responses without device TTS are shown on screen. See VOS-024..026.
