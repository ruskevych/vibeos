/**
 * Build the K10 release asset (VOS-063):
 *
 *   pnpm k10:bundle            # dist/vibeos-k10-v<version>.zip
 *
 * The zip holds the device files, config.example.py, the K10 README, LICENSE and INSTALL.txt.
 * It holds no config.py: Wi-Fi and token are added on the user's Mac by `pnpm k10:install` or by
 * hand. Reproducible: fixed timestamps, fixed order.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { REPO_ROOT } from '../apps/server/src/config.ts';
import { K10_DIR, K10_DEVICE_FILES, type ZipEntry, makeZip } from './lib/k10.ts';

const { version } = JSON.parse(readFileSync(join(REPO_ROOT, 'package.json'), 'utf8')) as {
  version: string;
};
const name = `vibeos-k10-v${version}`;
const k10 = join(REPO_ROOT, K10_DIR);

const INSTALL = `VibeOS ${version} · Beacon for the UNIHIKER K10
${'='.repeat(32 + version.length)}

Full guide (server, Claude Code / Codex hooks, K10):
https://github.com/ruskevych/vibeos/blob/v${version}/docs/SETUP.md

1. Flash DFRobot's K10 MicroPython firmware 0.9.8 once
   (https://www.unihiker.com/wiki/K10/, "MicroPython"; ESP LaunchPad on macOS).

2. On the Mac, in the VibeOS repo: set VIBEOS_HOST=0.0.0.0 in .env and run \`pnpm start\`.

3. Copy the files to the K10, either way:

   a) From the repo, with the K10 on USB (writes config.py for you):
        pnpm k10:install

   b) By hand: copy config.example.py to config.py, fill in Wi-Fi, the Mac's LAN IP and
      VIBEOS_DEVICE_TOKEN from .env, then save these files to the device root with Thonny
      (interpreter: MicroPython ESP32) or mpremote:
        ${K10_DEVICE_FILES.join(' ')} config.py
        mpremote cp ${K10_DEVICE_FILES.join(' ')} config.py : + reset

4. main.py starts on boot. Controls and screens: README.md in this folder.

Not yet verified on K10 hardware. Reports welcome: https://github.com/ruskevych/vibeos/issues
`;

const entries: ZipEntry[] = [
  ...K10_DEVICE_FILES.map((f) => ({ name: `${name}/${f}`, data: readFileSync(join(k10, f)) })),
  { name: `${name}/config.example.py`, data: readFileSync(join(k10, 'config.example.py')) },
  { name: `${name}/README.md`, data: readFileSync(join(k10, 'README.md')) },
  { name: `${name}/LICENSE`, data: readFileSync(join(REPO_ROOT, 'LICENSE')) },
  { name: `${name}/INSTALL.txt`, data: Buffer.from(INSTALL) },
];

const outDir = join(REPO_ROOT, 'dist');
mkdirSync(outDir, { recursive: true });
const out = join(outDir, `${name}.zip`);
const zip = makeZip(entries);
writeFileSync(out, zip);
console.log(`${out} (${entries.length} files, ${(zip.length / 1024).toFixed(1)} KiB)`);
