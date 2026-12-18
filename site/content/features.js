// Features on the landing page, in groups. See site/README.md.
// status: 'works'      verified end to end
//         'partial'    works, but part of it is not verified yet (say which in `note`)
//         'unverified' built and unit-tested, not yet tried against the real service
//         'hardware'   not yet run or built on real hardware
// In text and note, `backticks` render as code; nothing else is markup.
(window.VIBEOS_CONTENT ??= {}).features = [
  {
    group: 'Agents & hooks',
    id: 'agents',
    items: [
      {
        title: 'Claude Code via HTTP hooks',
        text: '`pnpm hooks:install` adds observation hooks to `~/.claude/settings.json`, with a backup. Every session on your Mac reports prompts, tools, questions and finishes.',
        status: 'works',
        note: 'Permission and notification payloads not yet checked against live captures.',
      },
      {
        title: 'Codex via hooks',
        text: '`pnpm codex-hooks:install` forwards Codex hook events into the same model. Trust the hooks once with `/hooks`.',
        status: 'partial',
        note: 'Lifecycle and failures captured live with `codex exec`; tool, permission and Stop payloads are docs-only.',
      },
      {
        title: 'Answer agent questions',
        text: 'Claude’s `AskUserQuestion` can be answered from the K10 or the dashboard. Nobody answers in time? Claude asks in the terminal as usual. Opt-in.',
        status: 'partial',
        note: 'Verified with `claude -p`; not yet tried in an interactive terminal.',
      },
      {
        title: 'Bring your own agent',
        text: 'POST normalized events to `/api/events`, or add an integration package with one pure normalize function. You get the queue, the dashboard and the K10 for free.',
        status: 'works',
      },
    ],
  },
  {
    group: 'Dashboard',
    id: 'dashboard',
    items: [
      {
        title: 'Needs-you queue',
        text: 'Approvals, questions, errors and finished work in one list, with the reason and how long it has been waiting.',
        status: 'works',
      },
      {
        title: 'Terminal-style web UI',
        text: 'Sessions, activity, tasks and system tabs, a keyboard question picker, and a prompt with a status line. No build step, no framework.',
        status: 'works',
      },
      {
        title: 'Resume or open a session',
        text: 'Copy the resume command for any session, or open it in a terminal window as a confirmed action (macOS).',
        status: 'works',
        note: 'Codex resume not tried yet.',
      },
      {
        title: 'vibo, the robot',
        text: 'A pixel face that follows the mood of your agents: idle, thinking, alert, sleepy, offline.',
        status: 'works',
      },
    ],
  },
  {
    group: 'K10 pocket controller',
    id: 'k10',
    items: [
      {
        title: 'Two keys, hold B to send',
        text: 'Tap A to move or hold to leave. Tap B to pick and hold B for 0.8 seconds to send.',
        status: 'hardware',
        note: 'Logic tested under CPython; not run on a K10 yet.',
      },
      {
        title: 'Home, question, confirm, session, voice',
        text: 'Beacon shows one request below vibo. Three LEDs signal work, decisions and other attention.',
        status: 'hardware',
        note: 'Screens rendered off-device from the client’s display list.',
      },
      {
        title: 'Device API with a token',
        text: 'The K10 polls one compact snapshot from `/api/device/summary` with a bearer token. It keeps no state, so a Wi-Fi drop loses nothing.',
        status: 'works',
      },
      {
        title: 'One-command install',
        text: '`pnpm k10:install` writes the device config and copies Beacon over USB. Build a ZIP for Thonny with `pnpm k10:bundle`.',
        status: 'hardware',
        note: 'Tested with a fake mpremote, not a real board.',
      },
    ],
  },
  {
    group: 'Confirmed agent control',
    id: 'control',
    items: [
      {
        title: 'Start, message, interrupt, hand off',
        text: 'Each action is proposed first and runs only after you confirm it on the dashboard or by holding B on the K10. Only inside `VIBEOS_PROJECT_ROOTS`.',
        status: 'partial',
        note: 'Verified live with Claude Code; the Codex driver has mocked tests only.',
      },
      {
        title: 'Codex approval relay',
        text: 'A Codex approval request becomes a confirmed action. Nothing is ever auto-approved.',
        status: 'unverified',
        note: 'Mocked tests only.',
      },
      {
        title: 'Tasks',
        text: 'Create, deduplicate, approve or reject tasks, including ones proposed from Slack threads.',
        status: 'works',
      },
    ],
  },
  {
    group: 'Voice & Slack',
    id: 'voice',
    items: [
      {
        title: 'Ask “what needs me?”',
        text: 'Conversational voice on the Mac with follow-ups and corrections. Speech-to-text runs through a local command you choose; replies use macOS `say`. A spoken “yes” never confirms.',
        status: 'partial',
        note: 'Server side built; push-to-talk on the K10 not verified.',
      },
      {
        title: 'Slack triage, read-only',
        text: 'Turn Slack threads into proposed tasks with permalinks, through the official Slack MCP server. VibeOS never posts.',
        status: 'unverified',
        note: 'Not yet connected to a live workspace.',
      },
    ],
  },
  {
    group: 'Security & local-first',
    id: 'security',
    items: [
      {
        title: 'Nothing leaves your machine',
        text: 'No cloud, no accounts. Events live in SQLite on your disk, truncated and redacted. Tool output is never stored.',
        status: 'works',
      },
      {
        title: 'Loopback by default',
        text: 'The server binds 127.0.0.1, checks the Host header, and refuses to listen on the network without a strong device token.',
        status: 'works',
      },
      {
        title: 'Hooks can’t steer agents',
        text: 'Observation endpoints always answer an empty 204, so they can never approve or block anything.',
        status: 'works',
      },
    ],
  },
  {
    group: 'Printable case',
    id: 'case',
    items: [
      {
        title: 'One battery-powered case',
        text: 'Front bezel, back shell, leaf and a battery bay for a 103450 LiPo with USB-C charging, printed in PETG.',
        status: 'hardware',
        note: 'Designed and checked in Blender; not printed or fitted yet.',
      },
      {
        title: 'Stand, clip and magnets in one leaf',
        text: 'The back leaf folds out into a 30° stand, clips onto a strap or belt, and holds a MagSafe-pattern magnet ring. A carabiner tunnel sits at the top.',
        status: 'hardware',
        note: 'Clip and magnet forces are estimates.',
      },
      {
        title: 'Keys you can feel',
        text: 'A and B sit in recessed wells with different pads, so they are easy to find and hard to press by accident. Room for a coin vibration motor.',
        status: 'hardware',
        note: 'The motor has no firmware yet.',
      },
      {
        title: 'Parametric',
        text: 'One Blender script rebuilds every part, so you can change the battery bay, the stand angle or the clip.',
        status: 'works',
      },
    ],
  },
];
