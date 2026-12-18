# VibeOS

**See which Claude Code and Codex sessions need you.** VibeOS puts questions, failures,
permission prompts and finished work in one queue on your Mac. Open the dashboard in a browser
or follow one request at a time on a UNIHIKER K10 running Beacon.

[Quick start](#quick-start) · [Download Beacon v0.2.0 (ZIP)](https://github.com/ruskevych/vibeos/releases/download/v0.2.0/vibeos-k10-v0.2.0.zip) · [K10 setup](#install-beacon) · [Controls](#beacon-controls) · [Print files](#print-files)

![Blender render of Beacon showing a waiting question on a UNIHIKER K10 with its orange kickstand open](docs/media/k10-aio-hero.jpg)

_All four images are Blender renders of the [all-in-one enclosure](hardware/k10-allinone/README.md).
The board is simplified. Beacon previews use sample sessions and an approximation of the K10 font._

**What works today** — The local server, dashboard and agent hooks work without a K10.
Beacon has software tests and a preview gallery, but has yet to run on a physical board.
The case has been checked in Blender and still needs a first print and test fit.

## Quick start

On macOS or Linux, install **Node.js 24 or newer** and **pnpm 10**. You can try the dashboard
without connecting an agent.

```sh
git clone https://github.com/ruskevych/vibeos.git
cd vibeos
pnpm install
pnpm bootstrap
pnpm start
```

Open [localhost:7420](http://localhost:7420). In another terminal, run `pnpm demo` from the
same folder to populate the queue with sample sessions. Select a session to see what happened
and how long it has been waiting.

### Connect your agents

Run the command for each agent you use, then start a new session. Both installers back up
your settings and accept `--dry-run` to preview changes.

| Agent                                           | Install                    | Next step                                                                      |
| ----------------------------------------------- | -------------------------- | ------------------------------------------------------------------------------ |
| [Claude Code](docs/integrations/claude-code.md) | `pnpm hooks:install`       | Use `pnpm hooks:install --answers` to opt in to answering Claude's questions.  |
| [Codex](docs/integrations/codex.md)             | `pnpm codex-hooks:install` | Trust the new hooks in `/hooks` in the CLI or **Settings → Hooks** in the app. |

With answers enabled, you can respond to Claude's `AskUserQuestion` on the dashboard.
Beacon also supports picking a single option per question and reviewing your choices.
After 60 seconds by default, unanswered questions return to the terminal. Claude permission
prompts and questions from Codex hooks still need your attention in the agent itself.

See the [setup guide](docs/SETUP.md) for troubleshooting and hook removal.

## Install Beacon

[Beacon](apps/k10-alt/README.md) is the default K10 client. The
[v0.2.0 pre-release](https://github.com/ruskevych/vibeos/releases/tag/v0.2.0) includes the
device files. The server keeps running on your computer.

1. Follow the [firmware guide](docs/SETUP.md#4-put-vibeos-on-the-k10) to flash DFRobot's K10
   MicroPython 0.9.8. Use a USB-C data cable and a trusted network with 2.4 GHz Wi-Fi.
2. Set `VIBEOS_HOST=0.0.0.0` in the server's `.env` and restart `pnpm start`. Keep the strong
   `VIBEOS_DEVICE_TOKEN` created by `pnpm bootstrap` private.
3. Back up files on the board, then choose an installation method.

**USB installer** — Install `mpremote`, connect the K10 and run `pnpm k10:install` from the
repository root. Enter your Wi-Fi details and the computer's LAN address when prompted.

**Thonny** — [Download the Beacon v0.2.0 ZIP](https://github.com/ruskevych/vibeos/releases/download/v0.2.0/vibeos-k10-v0.2.0.zip),
extract it and follow `INSTALL.txt`. Copy `config.example.py` to `config.py`, enter the Wi-Fi
details, server address and matching token, then copy the device files to the board's root.

## Beacon controls

On Home, the robot face shows the overall status. The track below it starts with requests,
then moves through sessions and System. The labels along the bottom tell you what A and B
do on the current screen.

| ![Beacon question render showing Chart.js as the second choice and the Next and Pick controls](docs/media/k10-aio-question.jpg) | ![Blender detail of the recessed side keys with a round dish on A and three ridges on B](docs/media/k10-aio-keys.jpg) |
| ------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| **Question** · Tap A to cycle through choices and B to pick one for review.                                                     | **Side keys** · A is the round key nearer the USB ports. B has three ridges.                                          |

| Gesture                   | Result                                                                               |
| ------------------------- | ------------------------------------------------------------------------------------ |
| Tap A                     | Advance to the next item or choice. On an action, switch between Confirm and Cancel. |
| Tap B                     | Open an item or select an option locally.                                            |
| Hold A                    | Leave the current flow without sending.                                              |
| Hold B on a review screen | Hold for **0.8 seconds** until the bar fills to send. Release early to stop.         |

For a local preview, run `pnpm k10:preview` with Python 3 and open
`apps/k10-alt/preview/index.html`. See the [status lights](docs/k10-alt-ui.md) and
[Beacon guide](apps/k10-alt/README.md#use) for offline controls, voice, shake and sound.

## Print files

The **[all-in-one K10 enclosure](hardware/k10-allinone/README.md)** uses four printed parts.
The orange leaf opens into a stand with a 30° screen tilt. Folded flat, its flexible tongue
is designed to clip over a strap. The leaf also has pockets for 13 pairs of magnets.

![Rear Blender render showing the folded T-shaped leaf, hinge, camera opening, carabiner tunnel and side keys](docs/media/k10-aio-back.jpg)

_The small opening above the hinge is the carabiner or lanyard tunnel. The round cutout
leaves the camera clear._

Print one of each STL in the supplied orientation. The suggested starting point is PETG with
a 0.4 mm nozzle and 0.2 mm layers.

| Part                                                                       | Function                                           |
| -------------------------------------------------------------------------- | -------------------------------------------------- |
| [Front shell](hardware/k10-allinone/stl/k10_aio_front_shell.stl)           | Display bezel, sensor and LED windows              |
| [Back shell](hardware/k10-allinone/stl/k10_aio_back_shell.stl)             | Integrated A/B keys, hinge, tunnel and battery bay |
| [Leaf](hardware/k10-allinone/stl/k10_aio_leaf.stl)                         | Kickstand, spring clip and magnet pockets          |
| [Battery retainer](hardware/k10-allinone/stl/k10_aio_battery_retainer.stl) | Plate that secures the cell                        |

Read the [print settings](hardware/k10-allinone/README.md#printed-parts),
[parts list and battery safety notes](hardware/k10-allinone/README.md#hardware-list) and
[assembly guide](hardware/k10-allinone/README.md#assembly) before building.
**Fit, clip force and magnetic holding strength remain unverified.** The shell has room for a
vibration motor, but Beacon does not drive it yet.

## How it works

The server translates hook events into a [common event format](packages/core/src/model.ts),
stores them in local SQLite and derives each session's status. The dashboard receives live
updates over WebSocket. Beacon polls the device summary over Wi-Fi.

- **Access** — The server listens on loopback by default. Remote requests require the device
  token. Observation hooks are local-only and never answer permission prompts.
- **Control** — Set `VIBEOS_PROJECT_ROOTS` in `.env` to allow agent control in specific
  folders ([example settings](.env.example)). To start, message or interrupt an agent or
  hand off work, confirm the proposal on the local dashboard or hold B on the K10.
  Proposals expire after two minutes. Voice cannot confirm.
- **Integration status** — Some Codex hook payloads still need live verification. The Codex
  app-server driver has mock tests only, and Slack triage has yet to run against a live
  workspace. See [current status](docs/STATE.md) and the [security model](docs/ARCHITECTURE.md#security-model).

## Development

Run `pnpm dev` for automatic server restarts and `pnpm check` for type checking, lint,
formatting checks and the TypeScript and Python suites. To integrate another agent, start
with the [HTTP API](docs/ARCHITECTURE.md#http-api-appsserversrcappts) and
[agent conventions](AGENTS.md). The [Blender script](hardware/k10-allinone/render_readme.py)
recreates the product shots from the enclosure model and Beacon screen textures.

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Report a vulnerability](SECURITY.md) · [MIT license](LICENSE)
