/**
 * Install (or remove) the VibeOS forwarder in a Codex hooks.json, non-destructively.
 *
 *   pnpm codex-hooks:install                 # $CODEX_HOME/hooks.json (default ~/.codex/hooks.json)
 *   pnpm codex-hooks:install --hooks-file ./.codex/hooks.json
 *   pnpm codex-hooks:install --dry-run       # print the result, write nothing
 *   pnpm codex-hooks:uninstall               # remove only VibeOS handlers
 *
 * A timestamped backup is written next to the file before any change. Codex skips new or changed
 * hooks until you trust them: run `/hooks` in Codex (or Settings › Hooks in the app) afterwards.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import {
  CODEX_HOOK_EVENTS,
  HOOK_PATH,
  installCodexHooks,
  uninstallCodexHooks,
} from '@vibeos/codex';
import { loadDotEnv } from '../apps/server/src/config.ts';

const { values } = parseArgs({
  options: {
    'hooks-file': { type: 'string' },
    port: { type: 'string' },
    uninstall: { type: 'boolean', default: false },
    'dry-run': { type: 'boolean', default: false },
  },
});

loadDotEnv();
const codexHome = process.env.CODEX_HOME ?? join(homedir(), '.codex');
const hooksPath = resolve(values['hooks-file'] ?? join(codexHome, 'hooks.json'));
const port = Number(values.port ?? process.env.VIBEOS_PORT ?? 7420);
const url = `http://127.0.0.1:${port}${HOOK_PATH}`;

let current: Record<string, unknown> = {};
if (existsSync(hooksPath)) {
  try {
    current = JSON.parse(readFileSync(hooksPath, 'utf8')) as Record<string, unknown>;
  } catch (err) {
    console.error(`Cannot parse ${hooksPath}; refusing to modify it. ${(err as Error).message}`);
    process.exit(1);
  }
}

const next = values.uninstall ? uninstallCodexHooks(current) : installCodexHooks(current, url);

if (values['dry-run']) {
  console.log(JSON.stringify(next, null, 2));
  process.exit(0);
}
if (JSON.stringify(current) === JSON.stringify(next)) {
  console.log(`No changes needed in ${hooksPath}`);
  process.exit(0);
}
if (existsSync(hooksPath)) {
  const backup = `${hooksPath}.vibeos-backup-${new Date().toISOString().replace(/[:.]/g, '-')}`;
  copyFileSync(hooksPath, backup);
  console.log(`Backup: ${backup}`);
} else {
  mkdirSync(dirname(hooksPath), { recursive: true });
}
writeFileSync(hooksPath, `${JSON.stringify(next, null, 2)}\n`);
console.log(
  values.uninstall
    ? `Removed VibeOS hooks from ${hooksPath}`
    : `Installed VibeOS hooks (${CODEX_HOOK_EVENTS.length} events -> ${url}) in ${hooksPath}\n` +
        'Codex skips new hooks until trusted: open Codex and run /hooks to review and trust them.',
);
