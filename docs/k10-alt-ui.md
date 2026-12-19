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

| Input          | Meaning and reason                                                                                                                                                                                                                                   |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A              | Advance the track, choice or setting. On an action, switch between confirm and cancel. Hold A to leave any flow without sending.                                                                                                                     |
| B              | Open or pick locally. Only a fresh 0.8 s B hold sends, on a screen whose key line says "Hold B to ...". Ten segments show progress. Release early to stop.                                                                                           |
| A+B on Home    | With voice enabled, record while both keys are held; letting go of either stops it (ADR-033). Review before upload so a pocket chord cannot send audio. Ignore chords during decisions.                                                              |
| A+B hold 1.5 s | On Details, with voice enabled: a full "Keep holding" screen and blue LEDs, then dictate a prompt for that session while both stay held (red LEDs). On its confirm screen the same hold records again. Sending needs the confirm hold (ADR-030/033). |
| Shake          | Optional shortcut to the first Home item when deep in the track. Ignored during holds and inside other screens.                                                                                                                                      |
| Tilt, light    | Unused. Carrying the board or shading it should leave the selection and display stable.                                                                                                                                                              |
| Microphones    | Active only for a requested recording. A voice proposal opens review and cannot approve anything. No touch required.                                                                                                                                 |

| Output        | Meaning and reason                                                                                                                                                                                        |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| LCD           | Live link, mood, speech and one item. No key legends on any screen (ADR-031/032): each ends in a key line in plain words, and every B hold that sends reads "Hold B to ...".                              |
| RGB 0 / 1 / 2 | Blue for working, gold for action or question, red for error or amber for other attention. Independent lights preserve simultaneous signals. All violet means offline. Focus hides routine review alerts. |
| Speaker       | Optional short chirp when an urgent request arrives, so you can look away. Mute silences it. No speech or repeating alarm.                                                                                |

## Screens

**Home** keeps the single-card track. A swaps the card at once (ADR-031). The large project
name comes first, then a pixel marker and status word beside the count. Gold flags attention,
rose flags errors, sky marks work and mint marks quiet or completed sessions. Question cards
show time left as `m:ss`, as does the Details hint. Home and Details shorten waiting statuses
to “NEEDS APPROVAL” and “NEEDS INPUT”. The reason or last tool comes before the task.
The footer drops fields from the right of `agent / ago / ran / events` to fit. Empty Home
shows “No sessions”. Offline, A retries and B opens System.

When something newly needs you (an action, a question, approval, input, error or a finished
turn), Home selects its card by itself and the speech line says why ("web finished."). It waits
while you are in a flow, hold a key, pressed A in the last 8 s, or look at a more urgent card,
and it never opens or sends anything (ADR-035).

**Session Details** (ADR-038) shows project, timing, agent and status above the question,
attention reason, reply or last tool. This gets first use of six rows shared with the task.
With a suggestion, four rows show the reply and the task is hidden. A mint rail marks
“CLAUDE SUGGESTS” and one clipped `Next:` line. With `hooks:install --approvals`, a held
permission prompt shows its time left and adds **Allow** and **Deny** on their own row
(ADR-040). Without it, approval stays in the terminal, as does input after a question closes.

A cycles the outlined buttons. Hold A to leave. The first available button starts selected.
Polls keep the selection or fall back to Back if it disappears. Tapping B on Dismiss or Talk
highlights the required gesture for three seconds without dismissing or recording.

- **Answer** opens the question with B. Review the picks before holding B to send.
- **Allow** / **Deny** fetch the server's full text of the call (Bash: the command itself).
  B reads it page by page. After the last page, hold B to send that decision. A goes back to
  Details without sending. A call over 1000 characters can only be denied here.
- **Send suggestion** shows Claude's opt-in `Next:` line (ADR-036). Tap B to review the full
  prompt on “Send prompt?”, then hold B to send. A busy session refuses the proposal.
- **Dismiss** takes a B hold and clears attention only.
- **Talk** appears with voice enabled. Hold B on Talk, or A+B from any button, for 1.5 s to
  dictate; it records while you keep holding (ADR-041).
- **Back** returns Home with B.

**Question** fetches options on open, then Review shows the picks before sending.
**Confirm** shows the proposed action and remaining time.

When the server knows Claude's usage limits, Home shows two bars beside vibo
(5-hour left, weekly right; mint, gold from 70%, rose from 90%) and their percentages on the
speech line, and System lists both with time to reset (ADR-028).
System shows connectivity, device, mute and focus. While recording and transcribing, a panel
covers the lower part of Home or Details and the rest stays in place ("Recording", who it is
for, the length cap, "Let go of A or B to stop"; then "Transcribing" or "Thinking"; ADR-037).
A Home command then goes through upload review to the reply; a dictated prompt to its confirm.
Blocking firmware calls finish before navigation resumes.
No screen has key legends (ADR-032). Content runs to the hold strip. A B hold that sends
is always written out with what it sends.
ADR-025 makes Beacon the install and bundle default. The classic client remains available for comparison.
