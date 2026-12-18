/**
 * One-time local setup: creates .env with a random device token and migrates the database.
 * Safe to re-run. Does NOT touch Claude Code settings (run `pnpm hooks:install` for that).
 */
import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { REPO_ROOT, loadConfig, loadDotEnv } from '../apps/server/src/config.ts';
import { Store } from '../apps/server/src/db/store.ts';

const envPath = join(REPO_ROOT, '.env');
if (existsSync(envPath)) {
  console.log('.env exists — leaving it unchanged');
} else {
  const template = readFileSync(join(REPO_ROOT, '.env.example'), 'utf8');
  const token = randomBytes(24).toString('base64url');
  writeFileSync(
    envPath,
    template.replace('VIBEOS_DEVICE_TOKEN=change-me', `VIBEOS_DEVICE_TOKEN=${token}`),
    {
      mode: 0o600,
    },
  );
  console.log('Created .env with a random VIBEOS_DEVICE_TOKEN');
}

loadDotEnv(envPath);
const config = loadConfig();
new Store(config.dbPath).close();
console.log(`Database ready: ${config.dbPath}`);
console.log(
  '\nNext:\n  pnpm dev              # start server + dashboard\n  pnpm hooks:install    # connect Claude Code',
);
