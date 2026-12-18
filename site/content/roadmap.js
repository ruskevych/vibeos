// Roadmap and status, mirrored from docs/ROADMAP.md and docs/BACKLOG.md. See site/README.md.
// milestone status: 'done' | 'progress' | 'built' (built, not fully verified) | 'todo'
(window.VIBEOS_CONTENT ??= {}).roadmap = {
  milestones: [
    {
      id: 'M0',
      title: 'Foundation',
      text: 'Monorepo, TypeScript, lint/format, CI, agent-ready docs.',
      status: 'done',
    },
    {
      id: 'M1',
      title: 'Backend',
      text: 'Fastify, SQLite, normalized events, sessions, WebSocket.',
      status: 'done',
    },
    {
      id: 'M2',
      title: 'Claude Code',
      text: 'Hook installer, ingestion, lifecycle, questions.',
      status: 'progress',
      note: 'Interactive permission/notification payloads still to capture.',
    },
    {
      id: 'M3',
      title: 'Codex',
      text: 'Hooks for your sessions, app-server driver for VibeOS-run threads.',
      status: 'progress',
      note: 'Hooks verified with `codex exec`; app-server driver mocked only.',
    },
    {
      id: 'M4',
      title: 'Dashboard',
      text: 'Needs-you queue, sessions, activity, tasks, system.',
      status: 'done',
      note: 'Basic version; polish in the backlog.',
    },
    {
      id: 'M5',
      title: 'UNIHIKER K10',
      text: 'Screens, two-key navigation, robot, LEDs, notifications.',
      status: 'built',
      note: 'Code drafted and previewed off-device; not run on hardware.',
    },
    {
      id: 'M6',
      title: 'Reliability',
      text: 'Event retention, run at login, integration health, stale sessions.',
      status: 'todo',
    },
    {
      id: 'M7',
      title: 'Safe agent control',
      text: 'Confirmed actions, Claude Code + Codex drivers, handoffs, tasks, Slack (read-only).',
      status: 'built',
      note: 'Claude Code verified live; Codex and Slack mocked only.',
    },
    {
      id: 'M8',
      title: 'Voice',
      text: 'Intents, conversation context, STT/TTS on the Mac.',
      status: 'built',
      note: 'Server side built; on-device audio open.',
    },
  ],
  next: [
    {
      id: 'VOS-020',
      title: 'K10 hardware bring-up',
      text: 'Run every screen on a real K10 over Wi-Fi and tune text widths.',
    },
    {
      id: 'VOS-034',
      title: 'Answer hook in an interactive terminal',
      text: 'Check how the terminal behaves while a question waits for the K10.',
    },
    {
      id: 'VOS-028',
      title: 'Codex on a real install',
      text: 'Capture the tool, permission and Stop payloads that are docs-only today.',
    },
    {
      id: 'VOS-049',
      title: 'Slack, live',
      text: 'Set up a Slack app and verify OAuth and triage against a real workspace.',
    },
    {
      id: 'Case',
      title: 'First print of the case',
      text: 'Print and fit the enclosure on a real board. Prints and photos are welcome.',
    },
  ],
};
