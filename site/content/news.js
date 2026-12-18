// News / changelog, newest first (the page sorts by date anyway). See site/README.md.
// Fields: date (YYYY-MM-DD), title, text, optional link { label, href }.
(window.VIBEOS_CONTENT ??= {}).news = [
  {
    date: '2026-12-18',
    title: 'VibeOS 0.2.0 brings Beacon to the K10',
    text: 'The K10 ZIP and `pnpm k10:install` now include Beacon by default. Run `pnpm k10:preview` to compare Beacon and the classic interface across 15 scenarios.',
    link: {
      label: 'Release notes',
      href: 'https://github.com/ruskevych/vibeos/releases/tag/v0.2.0',
    },
  },
  {
    date: '2026-12-18',
    title: 'VibeOS 0.1.0 pre-release',
    text: 'First tagged release. It ships the K10 client as `vibeos-k10-v0.1.0.zip`, plus `pnpm k10:install`, which puts the client on a K10 over USB. The K10 client has not run on real hardware yet.',
    link: {
      label: 'Release notes',
      href: 'https://github.com/ruskevych/vibeos/releases/tag/v0.1.0',
    },
  },
  {
    date: '2026-12-18',
    title: 'Step-by-step setup guide',
    text: '`docs/SETUP.md` walks from a fresh clone to Claude Code, Codex and the K10 in about 20 minutes, with a troubleshooting table.',
    link: {
      label: 'Read the guide',
      href: 'https://github.com/ruskevych/vibeos/blob/main/docs/SETUP.md',
    },
  },
  {
    date: '2026-12-18',
    title: 'Open source under MIT',
    text: 'The repository is public: code, enclosure models and renders. CONTRIBUTING, SECURITY (private reporting) and a code of conduct came with it.',
    link: { label: 'GitHub', href: 'https://github.com/ruskevych/vibeos' },
  },
  {
    date: '2026-12-18',
    title: 'Product renders and a public README',
    text: 'Cycles renders of the printed K10 case in three variants, and K10 screens rendered off-device from the client’s own display list.',
  },
  {
    date: '2026-12-18',
    title: 'K10 becomes a pocket controller',
    text: 'New two-key UI: A moves, B picks, and only holding B sends anything. Adds the robot, the “needs you” card and confirm, question, session, system and voice screens.',
  },
];
