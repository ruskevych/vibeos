/**
 * Install (or remove) VibeOS HTTP hooks in a Claude Code settings file, non-destructively.
 *
 *   pnpm hooks:install                       # ~/.claude/settings.json (all projects)
 *   pnpm hooks:install --settings ./.claude/settings.local.json
 *   pnpm hooks:install --dry-run             # print the result, write nothing
 *   pnpm hooks:install --answers             # also answer AskUserQuestion from K10/dashboard
 *                                            # (opt-in, ADR-015; omit it to remove that hook)
 *   pnpm hooks:uninstall                     # remove only VibeOS handlers
 *
 * A timestamped backup is written next to the settings file before any change.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { HOOK_EVENTS, HOOK_PATH, installHooks, uninstallHooks } from '@vibeos/claude-code';
import { loadDotEnv } from '../apps/server/src/config.ts';

const { values } = parseArgs({
  options: {
    settings: { type: 'string' },
    port: { type: 'string' },
    uninstall: { type: 'boolean', default: false },
    answers: { type: 'boolean', default: false },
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

const next = values.uninstall
  ? uninstallHooks(current)
  : installHooks(current, url, { answers: values.answers });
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
          ? `AskUserQuestion answer hook -> ${url}/ask (answer window: VIBEOS_ANSWER_WINDOW_SECONDS)\n`
          : '') +
        'New Claude Code sessions pick this up; running sessions may need a restart.',
);
