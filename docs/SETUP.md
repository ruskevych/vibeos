# Setup guide

From nothing to a K10 on your desk that shows what Claude Code and Codex are doing. About 20
minutes. Steps 1–3 are enough for the web dashboard; step 4 adds the K10.

What you need:

- a Mac (the server also runs on Linux) with **Node.js ≥ 24** and **pnpm 10**
  (`brew install node pnpm`);
- Claude Code and/or Codex, already working in a terminal;
- for the device: a **UNIHIKER K10**, a USB-C data cable, a 2.4 GHz Wi-Fi network that the Mac is
  on too, and **mpremote** (`brew install mpremote`, or `pipx install mpremote`).

> See [Beacon hardware checks](../apps/k10-alt/README.md#firmware-and-verification) for what
> has been tested. If the device misbehaves, please [open an issue](https://github.com/ruskevych/vibeos/issues).

## 1. Get VibeOS and start the server

```bash
git clone https://github.com/ruskevych/vibeos.git
cd vibeos
pnpm install
pnpm bootstrap
```

`pnpm bootstrap` creates `.env` with a random `VIBEOS_DEVICE_TOKEN` and the SQLite database. It
changes nothing outside the folder and is safe to re-run.

If you will use the K10, let the server listen on your network. Open `.env` and set:

```bash
VIBEOS_HOST=0.0.0.0
```

The server refuses to do that without a strong device token, which bootstrap already made. Then:

```bash
pnpm start
```

Open http://localhost:7420. The dashboard is empty until an agent reports something; `pnpm demo`
in a second terminal fills it with fake sessions if you want to look around. Keep `pnpm start`
running while you use VibeOS.

If macOS asks whether `node` may accept incoming connections, allow it: the K10 needs that.

## 2. Connect Claude Code

```bash
pnpm hooks:install
```

This adds VibeOS HTTP hooks to `~/.claude/settings.json`, so every Claude Code session on this Mac
reports to the server. Your existing settings are kept, and a timestamped backup is written next
to the file. Use `--dry-run` first to see the result without writing anything.

Optional: `pnpm hooks:install --answers` also lets you answer Claude's multiple-choice questions
(`AskUserQuestion`) from the K10 or the dashboard. If nobody answers within 60 s
(`VIBEOS_ANSWER_WINDOW_SECONDS`), Claude asks in the terminal as usual.

Optional: `pnpm hooks:install --approvals` lets you allow or deny Claude's tool permission
prompts from the K10 (review the call, then hold B) or the dashboard (ADR-040). The terminal
dialog stays usable the whole time, and the first answer wins. With no decision within 300 s
(`VIBEOS_APPROVAL_WINDOW_SECONDS`), only the terminal can answer. VibeOS never adds "always
allow" rules or changes the permission mode.

Without these options, the hooks only observe. They always answer with an empty response, so
they cannot approve or block anything, and Claude Code works normally when the server is not
running.

**Check:** start a new `claude` session in any project and send a prompt. The session appears on
the dashboard within a second or two.

## 3. Connect Codex

```bash
pnpm codex-hooks:install
```

This adds the VibeOS forwarder to `~/.codex/hooks.json` (or `$CODEX_HOME/hooks.json`), with a
backup. **Codex skips new hooks until you trust them:** run `/hooks` in the Codex CLI, or open
Settings › Hooks in the Codex app, and trust the VibeOS entries.

**Check:** run a prompt in Codex; the session appears on the dashboard.

## 4. Put VibeOS on the K10

### 4a. Flash the MicroPython firmware (once)

Flash DFRobot's official **K10 MicroPython firmware 0.9.8** from the
[UNIHIKER K10 wiki](https://www.unihiker.com/wiki/K10/get-started/) (section "MicroPython"). On
macOS use ESP LaunchPad in Chrome: hold the K10's BOOT button while you plug it in, choose the
firmware file, flash at address `0x00`, then unplug and plug it in again.

### 4b. Install VibeOS on it

With the K10 on USB and the server's `.env` set up (step 1), run in the repo:

```bash
pnpm k10:install
```

It asks for the Wi-Fi name, the Wi-Fi password (hidden) and this Mac's address on the network (it
suggests one), writes `apps/k10-alt/config.py` (private, ignored by git), copies the client to the
K10 with mpremote and restarts it. Beacon is the default. The installer reuses the saved config.
If only `apps/k10/config.py` exists, the installer uses that file without changing it.
`--reconfigure` creates fresh Beacon settings.
`--device /dev/cu.usbmodem…` picks the port when several boards are connected, and
`--dry-run` shows the plan without writing or uploading.

**For Thonny**, download the
[Beacon K10 ZIP](https://github.com/ruskevych/vibeos/releases/download/v0.2.0/vibeos-k10-v0.2.0.zip)
or build it under `dist/` with `pnpm k10:bundle`. Extract the archive and copy
`config.example.py` to `config.py`, fill it in (the token is
`VIBEOS_DEVICE_TOKEN` from the server's `.env`), and save all `.py` files to the device root with
[Thonny](https://thonny.org) (interpreter: MicroPython ESP32).

### 4c. Check it

The K10 restarts, joins Wi-Fi and shows vibo above a track of requests and sessions.
Tap **A** to advance and **B** to open or pick. Hold **A** to leave and **B** to send.
See [Beacon controls](../apps/k10-alt/README.md#use). Run `pnpm k10:preview` to see the
[gallery](../apps/k10-alt/preview/index.html) locally.

## Optional

- **Let VibeOS start or message agents** (confirmed on the dashboard or by holding B on the K10):
  set `VIBEOS_PROJECT_ROOTS` in `.env` to the folders that hold your projects (for example
  `~/Projects`), then restart the server. Agents only ever run inside those folders.
- **Voice, Slack:** see [`.env.example`](../.env.example); both are optional and off by default.

## Troubleshooting

**Boot loop after flashing DFRobot 0.9.8.** If the console repeats
`filesystem appears to be corrupted`, the image may have left an invalid VFS partition.
Back up any recoverable board files first. The following command **erases the K10 filesystem**
at the 0.9.8 partition offset. Connect only the affected board and run
`esptool erase-region 0xAFE000 0x100000`, then reset it. MicroPython creates a fresh filesystem.
Run `pnpm k10:install` to restore Beacon.

**Wi-Fi.** The K10 only joins 2.4 GHz networks. A 5 GHz-only network will not work.

| Problem                                  | Check                                                                                                                                                                                                              |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| No sessions on the dashboard             | Server running? Started a **new** agent session after installing hooks? Codex: hooks trusted in `/hooks`?                                                                                                          |
| `pnpm start` says "Refusing to bind"     | `VIBEOS_HOST=0.0.0.0` needs a `VIBEOS_DEVICE_TOKEN` of ≥ 24 characters. `pnpm bootstrap` makes one only when `.env` does not exist yet; otherwise set one yourself, e.g. from `openssl rand -base64 24`.           |
| K10 shows offline                        | Same 2.4 GHz Wi-Fi as the Mac; `VIBEOS_HOST=0.0.0.0` and the server restarted; firewall allows `node`; the Mac's address in `apps/k10-alt/config.py` is current (it can change: `pnpm k10:install --reconfigure`). |
| `pnpm k10:install` cannot find the board | Data cable (not charge-only); close Thonny; list ports with `mpremote connect list` and pass `--device`.                                                                                                           |
| K10 stays offline, server logs 401       | The token in `apps/k10-alt/config.py` must equal `VIBEOS_DEVICE_TOKEN` in `.env`. Re-run `pnpm k10:install --reconfigure`.                                                                                         |

## Remove VibeOS

```bash
pnpm hooks:uninstall
pnpm codex-hooks:uninstall
```

These remove only the VibeOS entries. Then stop the server and delete the folder. On the K10,
flash the firmware again to wipe it.
