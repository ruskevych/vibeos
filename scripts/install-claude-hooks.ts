/**
 * Install (or remove) VibeOS HTTP hooks in a Claude Code settings file, non-destructively.
 *
 *   pnpm hooks:install                       # ~/.claude/settings.json (all projects)
 *   pnpm hooks:install --settings ./.claude/settings.local.json
 *   pnpm hooks:install --dry-run             # print the result, write nothing
 *   pnpm hooks:install --answers             # also answer AskUserQuestion from K10/dashboard
 *                                            # (opt-in, ADR-015; omit it to remove that hook)
 *   pnpm hooks:install --approvals           # also allow/deny Claude permission prompts from the
 *                                            # K10/dashboard (opt-in, ADR-040; omit to remove)
 *   pnpm hooks:install --next-prompt         # ask Claude to end replies with a "Next:" line,
 *                                            # shown on the K10 to send (opt-in, ADR-036)
 *   pnpm hooks:uninstall                     # remove only VibeOS handlers
 *
 * Also adds a status line that reports Claude usage limits (ADR-028), unless one exists.
 *
 * A timestamped backup is written next to the settings file before any change.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import {
  HOOK_EVENTS,
  HOOK_PATH,
  installHooks,
  installStatusLine,
  uninstallHooks,
} from '@vibeos/claude-code';
import { loadDotEnv } from '../apps/server/src/config.ts';

const { values } = parseArgs({
  options: {
    settings: { type: 'string' },
    port: { type: 'string' },
    uninstall: { type: 'boolean', default: false },
    answers: { type: 'boolean', default: false },
    approvals: { type: 'boolean', default: false },
    'next-prompt': { type: 'boolean', default: false },
    'dry-run': { type: 'boolean', default: false },
  },
});

loadDotEnv();
const settingsPath = resolve(values.settings ?? join(homedir(), '.claude', 'settings.json'));
const port = Number(values.port ?? process.env.VIBEOS_PORT ?? 7420);
const url = `http://127.0.0.1:${port}${HOOK_PATH}`;

let current: Record<string, unknown> = {};
if (existsSync(settingsPath)) {
  try {
    current = JSON.parse(readFileSync(settingsPath, 'utf8')) as Record<string, unknown>;
  } catch (err) {
    console.error(`Cannot parse ${settingsPath}; refusing to modify it. ${(err as Error).message}`);
    process.exit(1);
  }
}

let statusLine = false;
let next = values.uninstall
  ? uninstallHooks(current)
  : installHooks(current, url, {
      answers: values.answers,
      approvals: values.approvals,
      nextPrompt: values['next-prompt'],
    });
if (!values.uninstall) {
  // Claude usage limits for the K10 (ADR-028); never replaces the user's own status line.
  const res = installStatusLine(next, url);
  next = res.settings;
  statusLine = res.installed;
}
const before = JSON.stringify(current);
const after = JSON.stringify(next);

if (values['dry-run']) {
  console.log(JSON.stringify(next, null, 2));
  process.exit(0);
}
if (before === after) {
  console.log(`No changes needed in ${settingsPath}`);
  process.exit(0);
}
if (existsSync(settingsPath)) {
  const backup = `${settingsPath}.vibeos-backup-${new Date().toISOString().replace(/[:.]/g, '-')}`;
  copyFileSync(settingsPath, backup);
  console.log(`Backup: ${backup}`);
} else {
  mkdirSync(dirname(settingsPath), { recursive: true });
}
writeFileSync(settingsPath, `${JSON.stringify(next, null, 2)}\n`);
console.log(
  values.uninstall
    ? `Removed VibeOS hooks from ${settingsPath}`
    : `Installed VibeOS hooks (${HOOK_EVENTS.length} events -> ${url}) in ${settingsPath}\n` +
        (values.answers
          ? `AskUserQuestion answer hook (PermissionRequest) -> ${url}/ask (answer window: VIBEOS_ANSWER_WINDOW_SECONDS)\n`
          : '') +
        (values.approvals
          ? `Permission hook -> ${url}/permission (allow/deny from K10/dashboard; the terminal ` +
            'dialog stays usable; window: VIBEOS_APPROVAL_WINDOW_SECONDS)\n'
          : '') +
        (values['next-prompt']
          ? 'SessionStart instruction: Claude ends replies with a "Next:" line for the K10\n'
          : '') +
        (statusLine
          ? `Status line -> ${url}/status (Claude usage limits for the K10)\n`
          : 'Kept your own status line: Claude usage limits come only from VibeOS-run sessions.\n') +
        'New Claude Code sessions pick this up; running sessions may need a restart.',
);
