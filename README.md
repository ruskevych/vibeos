# VibeOS

![VibeOS on a UNIHIKER K10 in its printed case: kickstand, desk cradle and carabiner variants](docs/media/k10-hero.jpg)

**A local-first command center for your AI coding agents, with a desk buddy that tells you who
needs you.**

You run three Claude Code sessions and a Codex job, and one of them has been waiting 10 minutes
for an answer you never saw. VibeOS watches every agent session on your Mac and works out which
ones need you: an approval, a question, a failure or finished work to review. It shows them on a
web dashboard and on **vibo**, a small robot face on a UNIHIKER K10 in a 3D-printed case. Answer
an agent's question with two buttons. Confirm a queued action by holding one. Nothing leaves your
machine.

- **What are my agents doing? Who needs me? What should I do next?** One queue, sorted by urgency.
- **Local only.** No cloud, no accounts. Events live in SQLite under `data/`.
- **Never auto-approves.** Anything that acts runs only after you confirm it on a trusted
  surface.
- **Bring your own agent.** Agents emit one small normalized event shape; adding one is a single
  pure function.

## The device

[Beacon](apps/k10-alt/README.md) is the default K10 interface. Vibo shows the overall mood,
and the track below the face shows one request or session at a time.

<table>
  <tr>
    <td><img src="docs/media/k10-screens/home-needs-you.png" width="180" alt="Home: needs you"></td>
    <td><img src="docs/media/k10-screens/question.png" width="180" alt="Agent question"></td>
    <td><img src="docs/media/k10-screens/confirm.png" width="180" alt="Confirm an action"></td>
    <td><img src="docs/media/k10-screens/voice-reply.png" width="180" alt="Voice reply"></td>
  </tr>
  <tr>
    <td align="center"><sub>home: needs you</sub></td>
    <td align="center"><sub>answer a question</sub></td>
    <td align="center"><sub>hold B to confirm</sub></td>
    <td align="center"><sub>voice</sub></td>
  </tr>
  <tr>
    <td><img src="docs/media/k10-screens/home-working.png" width="180" alt="Home: agents working"></td>
    <td><img src="docs/media/k10-screens/session.png" width="180" alt="Session detail"></td>
    <td><img src="docs/media/k10-screens/home-empty.png" width="180" alt="Home: nothing running"></td>
    <td><img src="docs/media/k10-screens/home-offline.png" width="180" alt="Offline"></td>
  </tr>
  <tr>
    <td align="center"><sub>agents at work</sub></td>
    <td align="center"><sub>session detail</sub></td>
    <td align="center"><sub>nothing running</sub></td>
    <td align="center"><sub>server unreachable</sub></td>
  </tr>
</table>

Tap **A** to advance or hold it to go home. **B** opens or picks. Hold **B** for at least
0.8 seconds to send a decision, answer or recording. Three LEDs show work, decisions and
other attention independently.

![Four colourways, four screens](docs/media/k10-screens.jpg)

> The individual screens are Beacon previews. The enclosure renders show an earlier UI.
> The K10 client has not run on real hardware yet.

## Features

- **Live session tracking** for Claude Code (HTTP hooks) and Codex (hooks, plus an app-server
  driver), normalized into one event model and reduced into per-session status.
- **Attention queue:** approvals, questions, errors and finished work, with the reason and how
  long it has been waiting.
- **Answer agent questions** (Claude's `AskUserQuestion`) from the K10 or the dashboard. If
  nobody answers within the window, the question goes back to the terminal.
- **Confirmed actions:** start an agent in a project, message it, interrupt it, hand work off,
  resolve a Codex approval, open a session in a terminal. Each is _proposed_, then runs only
  after a confirmation on the dashboard or a held K10 button.
- **Web dashboard** (no build step, no framework): needs-you queue, sessions, activity, tasks
  and system tabs.
- **Voice** (optional): ask "what needs me?". Speech-to-text runs through a local command you
  choose (e.g. whisper.cpp), and text-to-speech uses macOS `say`. A spoken "yes" never confirms
  anything.
- **Slack triage** (optional, read-only): turn threads into proposed tasks with permalinks.
- **Printable hardware:** a battery-powered K10 case with a desk cradle, a fold-out kickstand or
  a carabiner eye.

## Quick start

Requirements: Node.js ≥ 24, pnpm 10, macOS (the server also runs on Linux). Python 3 is needed
only for the K10 logic tests.
Step-by-step, including the K10: [`docs/SETUP.md`](docs/SETUP.md).

```bash
pnpm install
pnpm bootstrap      # creates .env (random device token) and the SQLite DB
pnpm dev            # dashboard on http://localhost:7420
```

Try it without any agents:

```bash
pnpm demo           # posts fake sessions to the running server
```

Connect Claude Code. This edits `~/.claude/settings.json` non-destructively and makes a backup:

```bash
pnpm hooks:install            # observation hooks
pnpm hooks:install --answers  # also answer AskUserQuestion from the K10/dashboard (opt-in)
```

Connect Codex. This edits `~/.codex/hooks.json` with a backup; then trust the hooks in Codex via
`/hooks`:

```bash
pnpm codex-hooks:install
```

Both installers accept `--dry-run`. Remove them with `pnpm hooks:uninstall` /
`pnpm codex-hooks:uninstall`.

Agent control (start, message, interrupt) stays off until you set `VIBEOS_PROJECT_ROOTS` in
`.env`. Agents only ever run inside those folders. All settings are documented in
[`.env.example`](.env.example).

| Command                                                      | What it does                                             |
| ------------------------------------------------------------ | -------------------------------------------------------- |
| `pnpm dev` / `pnpm start`                                    | Server + dashboard (dev restarts on change)              |
| `pnpm check`                                                 | typecheck + lint + tests (TS and K10 Python)             |
| `pnpm test` · `pnpm typecheck` · `pnpm lint` · `pnpm format` | Individual checks                                        |
| `pnpm test:k10`                                              | Beacon and classic UI tests under CPython                |
| `pnpm db:migrate`                                            | Apply SQL migrations                                     |
| `pnpm demo`                                                  | Post fake events to a running server                     |
| `pnpm k10:preview`                                           | Generate Beacon screens and a side-by-side comparison    |
| `pnpm k10:install` · `pnpm k10:bundle`                       | Put the client on a K10 over USB · build the release zip |

## How it works

```
Claude Code ──HTTP hooks──┐
Codex ──hooks / app-server┤                       ┌─► dashboard (WebSocket)
your agent ──POST /api/events                     │
                          ▼                       │
              normalize*() → AgentEvent → SQLite → reducer → sessions + attention
                                                  │
                                                  └─► K10 (polls /api/device/summary)
```

| Path                            | What lives there                                                                    |
| ------------------------------- | ----------------------------------------------------------------------------------- |
| `apps/server/`                  | Fastify + `node:sqlite` + WebSocket: HTTP API, hook endpoints, serves the dashboard |
| `apps/dashboard/`               | Static, dependency-free ES-module UI                                                |
| `apps/k10-alt/`                 | Beacon, the default MicroPython client for the K10                                  |
| `apps/k10/`                     | Classic client and shared preview fixtures                                          |
| `packages/core/`                | Pure domain: event schema, reducer, attention, summaries, permissions, tasks        |
| `packages/orchestration/`       | `AgentProvider` interface, capability registry, project roots, handoffs             |
| `packages/integrations/<agent>` | One package per agent: payload → `AgentEvent`, plus its driver                      |
| `packages/voice/`               | Intents, rule parser, conversation context, spoken replies                          |
| `hardware/k10-enclosure/`       | Parametric Blender build of the printed case, STLs, previews                        |

Dependencies point one way: `apps → integrations → orchestration → core`. TypeScript runs
directly through Node's type stripping, so there is no build step. More detail is in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and the decision log in
[`docs/DECISIONS.md`](docs/DECISIONS.md).

## Build the device

<p align="center"><img src="docs/media/k10-turntable.gif" width="400" alt="Turntable of the kickstand variant"></p>

![The three back shells: plain with desk cradle, fold-out kickstand, carabiner eye](docs/media/k10-lineup.jpg)

| Fold-out kickstand, 30°                                   | Carabiner eye                                           |
| --------------------------------------------------------- | ------------------------------------------------------- |
| ![Kickstand hinge close-up](docs/media/k10-kickstand.jpg) | ![Carabiner eye close-up](docs/media/k10-carabiner.jpg) |

**You need:**

- a [UNIHIKER K10](https://www.unihiker.com/wiki/K10/get-started/) (DFRobot DFR0992);
- a 103450 LiPo with a protection board;
- a TP4056/DW01A USB-C charge module, a mini slide switch, M2 heat-set inserts and screws;
- a printer that handles PETG.

The full bill of materials, wiring, polarity and LiPo safety notes are in the
[enclosure README](hardware/k10-enclosure/README.md).

**Print** (STLs are in print orientation; no supports):

| Part                   | File                                                                                                                                                                                                                                                                                                                                                                        |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Front shell (bezel)    | [`k10_front_shell.stl`](hardware/k10-enclosure/stl/k10_front_shell.stl)                                                                                                                                                                                                                                                                                                     |
| Back shell, pick one   | plain [`k10_back_shell.stl`](hardware/k10-enclosure/stl/k10_back_shell.stl), or kickstand [`k10_kickstand_back_shell.stl`](hardware/k10-enclosure/stl/k10_kickstand_back_shell.stl) + [`k10_kickstand_leaf.stl`](hardware/k10-enclosure/stl/k10_kickstand_leaf.stl), or carabiner [`k10_carabiner_back_shell.stl`](hardware/k10-enclosure/stl/k10_carabiner_back_shell.stl) |
| Button caps A and B    | [`k10_button_cap_a.stl`](hardware/k10-enclosure/stl/k10_button_cap_a.stl), [`k10_button_cap_b.stl`](hardware/k10-enclosure/stl/k10_button_cap_b.stl)                                                                                                                                                                                                                        |
| Battery retainer       | [`k10_battery_retainer.stl`](hardware/k10-enclosure/stl/k10_battery_retainer.stl)                                                                                                                                                                                                                                                                                           |
| Desk cradle (optional) | [`k10_desk_cradle.stl`](hardware/k10-enclosure/stl/k10_desk_cradle.stl)                                                                                                                                                                                                                                                                                                     |

The case is parametric: `build_enclosure.py` rebuilds every part in Blender, so you can change
the battery bay or the stand angle. **Status:** designed and checked in Blender (manifold,
clearances, overhangs). It has not been printed or fitted on a real board yet. Prints, photos and
fixes are very welcome.

**Flash the client:** follow [`docs/SETUP.md`](docs/SETUP.md#4-put-vibeos-on-the-k10). In short:

1. Flash the K10 MicroPython firmware.
2. Set `VIBEOS_HOST=0.0.0.0` on the Mac. The server then requires a strong device token.
3. With the K10 on USB, run `pnpm k10:install`: it writes the device config (Wi-Fi, the Mac's
   IP, the token) and copies Beacon over. For Thonny, download the
   [Beacon K10 ZIP](https://github.com/ruskevych/vibeos/releases/download/v0.2.0/vibeos-k10-v0.2.0.zip)
   or build it with `pnpm k10:bundle`. The v0.1.0 ZIP contains the classic UI.

The renders on this page are made with `hardware/k10-enclosure/render_hero.py`; see
[`docs/design/blender-render-notes.md`](docs/design/blender-render-notes.md).

## Add your own agent

Any tool that can make an HTTP request can show up in VibeOS. There are two levels.

**1. Post normalized events** (no code in this repo). Send `AgentEvent`s to the server from your
agent, a wrapper script or a hook:

```bash
curl -X POST http://127.0.0.1:7420/api/events -H 'content-type: application/json' -d '{
  "id": "my-agent-42-1", "agent": "my-agent", "sessionId": "42", "project": "billing",
  "eventType": "approval.requested", "timestamp": "2026-12-18T10:00:00Z",
  "payload": { "summary": "Run: pnpm db:migrate" }
}'
```

The event types are fixed (`session.started`, `prompt.submitted`, `tool.started`,
`approval.requested`, `input.requested`, `turn.completed`, `turn.failed`, `error`, …; the full
list is `EVENT_TYPES` in [`packages/core/src/model.ts`](packages/core/src/model.ts)). The reducer
derives status and attention from them, so your agent gets the queue, the dashboard and the K10
for free. Requests from other machines need `Authorization: Bearer $VIBEOS_DEVICE_TOKEN`.

**2. Add an integration package** (for agents with their own hook or protocol format). Create
`packages/integrations/<agent>/` that exports a pure `normalize*()` function from the agent's raw
payload to `AgentEvent | null`. Test it against **real captured payloads** in `fixtures/`
(sanitized). Use the existing ones as templates:

- [`claude-code`](packages/integrations/claude-code/src/normalize.ts): `normalizeHook()`, mapping
  in [`docs/integrations/claude-code.md`](docs/integrations/claude-code.md);
- [`codex`](packages/integrations/codex/src/hook.ts): `normalizeCodexHook()` and
  `normalizeCodexMessage()`, mapping in [`docs/integrations/codex.md`](docs/integrations/codex.md).

To let VibeOS _control_ your agent (start, message, interrupt), implement the `AgentProvider`
interface in `packages/orchestration/` as a driver in your integration package. The rules are in
[`AGENTS.md`](AGENTS.md): map onto the existing event types, validate input at the boundary, and
add no provider-specific logic outside your package.

## Security model

- The server binds `127.0.0.1` by default. Non-local requests need the bearer token; the Host
  header is checked against DNS rebinding, and it refuses to bind to the network without a
  strong token.
- Observation hook endpoints are loopback-only and always reply `204` with an empty body, so
  they can never block or steer an agent. The one opt-in exception returns an
  `AskUserQuestion` answer, and only after a person chose one.
- No endpoint runs arbitrary commands. Actions are proposed, expire after 2 minutes, have their
  parameters fixed at proposal time, and run only after confirmation on the local dashboard or a
  held K10 button. Voice can never confirm.
- Agents run only inside `VIBEOS_PROJECT_ROOTS`, with a scrubbed environment and never with
  `bypassPermissions`.
- Integrations are read-only by default. OAuth tokens stay in `data/secrets/` (mode 0600) and are
  never returned by any API or sent to the K10.
- Payloads are truncated and redacted before storage; tool output is never stored.

Details: [`docs/ARCHITECTURE.md#security-model`](docs/ARCHITECTURE.md#security-model). To report
a vulnerability, see [`SECURITY.md`](SECURITY.md).

## Status

Working: the Claude Code and Codex hook paths, the dashboard, the K10 API, confirmed actions,
answering questions, and the voice and Slack server side. Not yet verified: the K10 client on
real hardware, the printed case, Slack against a live workspace, and some Codex payloads.
[`docs/STATE.md`](docs/STATE.md) has the current picture and [`docs/ROADMAP.md`](docs/ROADMAP.md)
the plan.

## Contributing

Contributions are welcome, especially new agent integrations, real captured hook payloads,
K10 hardware reports, and photos of printed cases. Start with
[`CONTRIBUTING.md`](CONTRIBUTING.md); everyone follows the [code of conduct](CODE_OF_CONDUCT.md).

- Read [`AGENTS.md`](AGENTS.md) first. It holds the conventions and the non-negotiable security
  rules.
- Pick work from [`docs/BACKLOG.md`](docs/BACKLOG.md). Changing a recorded decision needs a new
  ADR in [`docs/DECISIONS.md`](docs/DECISIONS.md).
- Every behaviour change needs a test. Run `pnpm check` before opening a PR.
- Never commit `.env`, `data/`, `apps/k10/config.py`, `apps/k10-alt/config.py`, tokens or captured session content.

This repo is developed mostly by AI coding agents (Claude Code and Codex). Agents start from
`AGENTS.md` and `docs/STATE.md` and leave `docs/SESSION_HANDOFF.md` for the next one. In Claude
Code, `/next-task` and `/handoff` run that loop.

## License

[MIT](LICENSE). This covers the code, the enclosure models and the renders. DFRobot's K10
board model is not included and keeps its own terms.
