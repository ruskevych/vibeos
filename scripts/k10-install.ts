/**
 * Put VibeOS on a UNIHIKER K10 over USB (VOS-063). Needs DFRobot's MicroPython firmware already
 * flashed and `mpremote` (brew install mpremote, pipx install mpremote, or uv).
 *
 *   pnpm k10:install                         # ask for Wi-Fi, write apps/k10-alt/config.py, upload, reset
 *   pnpm k10:install --device /dev/cu.usbmodem1101
 *   pnpm k10:install --reconfigure           # ignore an existing apps/k10-alt/config.py
 *   pnpm k10:install --host 192.168.1.20     # the Mac address the K10 should use
 *   pnpm k10:install --dry-run               # show what would happen, write and upload nothing
 *
 * The token and port come from .env. apps/k10-alt/config.py (gitignored, 0600) is kept for next time.
 */
import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { networkInterfaces } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline/promises';
import { parseArgs } from 'node:util';
import { REPO_ROOT, loadDotEnv } from '../apps/server/src/config.ts';
import {
  K10_DIR,
  K10_DEVICE_FILES,
  type K10Config,
  mpremoteArgs,
  pickLanAddress,
  renderK10Config,
  validateK10Config,
} from './lib/k10.ts';

const { values } = parseArgs({
  options: {
    device: { type: 'string' },
    host: { type: 'string' },
    'device-id': { type: 'string', default: 'k10-desk' },
    reconfigure: { type: 'boolean', default: false },
    'dry-run': { type: 'boolean', default: false },
  },
});
const dryRun = values['dry-run'];

function fail(msg: string): never {
  console.error(`\n${msg}`);
  process.exit(1);
}

loadDotEnv();
const k10Dir = join(REPO_ROOT, K10_DIR);
// Existing installations can reuse Wi-Fi and token settings without copying secrets.
const legacy =
  !values.reconfigure &&
  !existsSync(join(k10Dir, 'config.py')) &&
  existsSync(join(REPO_ROOT, 'apps/k10/config.py'));
const configFile = legacy ? '../k10/config.py' : 'config.py';
const configPath = join(k10Dir, configFile);
const configLabel = legacy ? 'apps/k10/config.py' : `${K10_DIR}/config.py`;
const bindHost = process.env.VIBEOS_HOST || '127.0.0.1';
const port = Number(process.env.VIBEOS_PORT || 7420);
const token = process.env.VIBEOS_DEVICE_TOKEN?.trim() ?? '';

if (!existsSync(join(REPO_ROOT, '.env'))) fail('No .env yet. Run `pnpm bootstrap` first.');

if (/^(127\.|localhost$|::1$)/.test(bindHost)) {
  console.warn(
    `! .env has VIBEOS_HOST=${bindHost}: the server only listens on this Mac, so the K10 cannot\n` +
      '  reach it. Set VIBEOS_HOST=0.0.0.0 in .env and restart `pnpm start` before using the K10.\n',
  );
}

/** Reads a line without echoing it (for the Wi-Fi password). */
function askHidden(prompt: string): Promise<string> {
  const stdin = process.stdin;
  if (!stdin.isTTY) fail('Run this in a terminal: it asks for the Wi-Fi password.');
  // Echo off before the prompt appears, so nothing typed after it is shown.
  stdin.setRawMode(true);
  process.stdout.write(prompt);
  return new Promise((resolve) => {
    let value = '';
    stdin.resume();
    stdin.setEncoding('utf8');
    const onData = (chunk: string) => {
      for (const ch of chunk) {
        if (ch === '\r' || ch === '\n') {
          stdin.setRawMode(false);
          stdin.pause();
          stdin.off('data', onData);
          process.stdout.write('\n');
          resolve(value);
          return;
        }
        if (ch === '\u0003') {
          stdin.setRawMode(false);
          process.stdout.write('\n');
          process.exit(130);
        }
        if (ch === '\u007f' || ch === '\b') value = value.slice(0, -1);
        else value += ch;
      }
    };
    stdin.on('data', onData);
  });
}

async function askConfig(): Promise<K10Config> {
  const detected = values.host ?? pickLanAddress(networkInterfaces());
  // A fresh readline per question: an open one would echo the hidden password.
  const ask = async (q: string) => {
    const rl = createInterface({ input: process.stdin, output: process.stdout });
    const answer = await rl.question(q);
    rl.close();
    return answer.trim();
  };
  const ssid = await ask('Wi-Fi name (2.4 GHz): ');
  const password = await askHidden('Wi-Fi password (hidden): ');
  const hostAnswer = await ask(`This Mac's address for the K10 [${detected ?? 'none found'}]: `);
  return {
    wifiSsid: ssid,
    wifiPassword: password,
    serverHost: hostAnswer || detected || '',
    serverPort: port,
    deviceToken: token,
    deviceId: values['device-id'],
  };
}

/** mpremote from PATH, else through uv (`uvx mpremote`), else null. */
function findMpremote(): string[] | null {
  const has = (cmd: string) => spawnSync('command', ['-v', cmd], { shell: '/bin/sh' }).status === 0;
  if (has('mpremote')) return ['mpremote'];
  if (has('uvx')) return ['uvx', 'mpremote'];
  return null;
}

let configNote: string;
if (existsSync(configPath) && !values.reconfigure) {
  const existing = readFileSync(configPath, 'utf8');
  if (token && !existing.includes(JSON.stringify(token)) && !existing.includes(`'${token}'`)) {
    fail(
      `${configLabel} has a different DEVICE_TOKEN than .env. Run with --reconfigure to\n` +
        'write a new one, or fix the token in it by hand.',
    );
  }
  configNote = `using the existing ${configLabel} (--reconfigure to write Beacon settings)`;
} else {
  const config = await askConfig();
  const problems = validateK10Config(config);
  if (problems.length) fail(`Cannot write config.py:\n- ${problems.join('\n- ')}`);
  if (dryRun) {
    configNote = `would write apps/k10-alt/config.py for ${config.wifiSsid} → ${config.serverHost}:${port}`;
  } else {
    writeFileSync(configPath, renderK10Config(config), { mode: 0o600 });
    configNote = `wrote apps/k10-alt/config.py (Wi-Fi ${config.wifiSsid} → ${config.serverHost}:${port})`;
  }
}
console.log(`\n${configNote}`);

const mpremote = findMpremote();
if (!mpremote) {
  fail(
    'mpremote not found. Install it with one of:\n' +
      '  brew install mpremote\n  pipx install mpremote\n' +
      'or install uv (then this script uses `uvx mpremote`).',
  );
}
const files = [...K10_DEVICE_FILES.slice(0, -1), configFile, K10_DEVICE_FILES.at(-1) as string];
const args = mpremoteArgs(files, values.device);
console.log(`Beacon upload: ${[...mpremote, ...args].join(' ')}   (in ${K10_DIR})`);
if (dryRun) {
  console.log('\n--dry-run: nothing written or uploaded.');
  process.exit(0);
}
if (!existsSync(configPath)) fail(`${configLabel} is missing.`);

console.log('\nConnect the K10 by USB-C. Close Thonny if it is open (it holds the port).');
try {
  execFileSync(mpremote[0] as string, [...mpremote.slice(1), ...args], {
    cwd: k10Dir,
    stdio: 'inherit',
  });
} catch {
  fail(
    'Upload failed. Check the cable (data, not charge-only), that the K10 runs DFRobot MicroPython,\n' +
      'and that no other program has the port open. List ports: mpremote connect list',
  );
}
console.log(
  '\nDone. The K10 restarts, joins Wi-Fi and polls the server.' +
    '\nIf it shows "offline", check: server running with VIBEOS_HOST=0.0.0.0, the same Wi-Fi,' +
    '\nand macOS allowing incoming connections for node (System Settings → Network → Firewall).',
);
