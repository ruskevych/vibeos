# Beacon · Default K10 interface (VOS-067, VOS-069)

At desk distance, three lights answer “can I keep working?” Up close, vibo takes the
top half of the portrait display. The orange shell, dark glass and antenna frame the
shared 16×10 expressions (ADR-022). The eyes scan while working, blink at rest and
close for sleep. A line in vibo's voice explains the mood. The lamp calls for a look.

The classic Home stacks a speech bubble, a selected card and more rows. Beacon shows
one item at a time. A segmented track marks its position among actions, questions,
other attention, remaining sessions and System. Large type names the project or
decision. Opening it gives the whole screen to the details. This trades an overview
for a larger face, less reading and a fixed place to look for the next step.

| Input          | Meaning and reason                                                                                                                                                                                                                          |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A              | Advance the track, choice or setting. On an action, switch between confirm and cancel. Hold A to leave any flow without sending.                                                                                                            |
| B              | Open or pick locally. Only a fresh 0.8 s B hold on a labelled review sends. Ten segments show progress. Release early to stop.                                                                                                              |
| A+B tap        | With voice enabled, record a short WAV. Review before upload so a pocket chord cannot send audio. Ignore chords during decisions.                                                                                                           |
| A+B hold 1.5 s | On Details, with voice enabled: a full "Keep holding" screen and blue LEDs, then dictate a prompt for that session (red LEDs while recording). On its confirm screen the same hold records again. Sending needs the confirm hold (ADR-030). |
| Shake          | Optional shortcut to the first Home item when deep in the track. Ignored during holds and inside other screens.                                                                                                                             |
| Tilt, light    | Unused. Carrying the board or shading it should leave the selection and display stable.                                                                                                                                                     |
| Microphones    | Active only for a requested recording. A voice proposal opens review and cannot approve anything. No touch required.                                                                                                                        |

| Output        | Meaning and reason                                                                                                                                                                                        |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| LCD           | Live link, mood, speech and one item. Other screens end in two key legends; Home has none and gives the room to the item (ADR-031).                                                                       |
| RGB 0 / 1 / 2 | Blue for working, gold for action or question, red for error or amber for other attention. Independent lights preserve simultaneous signals. All violet means offline. Focus hides routine review alerts. |
| Speaker       | Optional short chirp when an urgent request arrives, so you can look away. Mute silences it. No speech or repeating alarm.                                                                                |

**Screens.** Home includes empty and offline (retry or System). Its card shows the task, the
reason or last tool, and `agent / ago / ran / events`; A swaps it at once (ADR-031).
Session shows task,
status and reason with hold to dismiss. Question fetches options on open, then Review
shows the picks before sending. Confirm shows the proposed action and remaining time.
When the server knows Claude's usage limits, Home shows two bars beside vibo
(5-hour left, weekly right; mint, gold from 70%, rose from 90%) and their percentages on the
speech line, and System lists both with time to reset (ADR-028).
System shows connectivity, device, mute and focus. Voice moves from recording through
upload review to waiting and reply. Blocking firmware calls finish before navigation resumes.
ADR-025 makes Beacon the install and bundle default. The classic client remains available for comparison.
