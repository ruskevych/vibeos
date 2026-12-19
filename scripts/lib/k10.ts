/**
 * Pure helpers for the K10 release bundle and installer (VOS-063): the device file list, the
 * generated `config.py`, LAN address choice, the mpremote command line and a minimal zip writer.
 * No I/O here; `scripts/k10-bundle.ts` and `scripts/k10-install.ts` do the side effects.
 */
import { crc32, deflateRawSync } from 'node:zlib';

export const K10_DIR = 'apps/k10-alt';

/** Files `main.py` needs on the device, in upload order (main.py last: it runs on boot). */
export const K10_DEVICE_FILES = [
  'faces.py',
  'ui.py',
  'view.py',
  'vibeos_client.py',
  'main.py',
] as const;

export interface K10Config {
  wifiSsid: string;
  wifiPassword: string;
  serverHost: string;
  serverPort: number;
  deviceToken: string;
  deviceId: string;
}

const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;

/** Returns a list of problems; empty when the config can be written. */
export function validateK10Config(c: K10Config): string[] {
  const problems: string[] = [];
  const ssidBytes = Buffer.byteLength(c.wifiSsid);
  if (ssidBytes < 1 || ssidBytes > 32) problems.push('Wi-Fi name must be 1-32 bytes');
  if (Buffer.byteLength(c.wifiPassword) > 63) problems.push('Wi-Fi password must be <= 63 bytes');
  if (!IPV4.test(c.serverHost)) problems.push(`server address "${c.serverHost}" is not an IPv4`);
  if (!Number.isInteger(c.serverPort) || c.serverPort < 1 || c.serverPort > 65535) {
    problems.push('server port must be 1-65535');
  }
  if (c.deviceToken.length < 24 || c.deviceToken === 'change-me') {
    problems.push('device token must be the >= 24 char VIBEOS_DEVICE_TOKEN (run `pnpm bootstrap`)');
  }
  if (!/^[A-Za-z0-9._-]{1,32}$/.test(c.deviceId)) {
    problems.push('device id: 1-32 of letters, digits, ".", "_", "-"');
  }
  return problems;
}

/** A Python string literal. JSON escapes (\" \\ \n \uXXXX) are valid Python escapes too. */
function py(s: string): string {
  return JSON.stringify(s);
}

/** `config.py` for the device, same keys and defaults as `apps/k10-alt/config.example.py`. */
export function renderK10Config(c: K10Config): string {
  return `# Written by \`pnpm k10:install\`. Holds your Wi-Fi password and device token: keep it private.
WIFI_SSID = ${py(c.wifiSsid)}
WIFI_PASSWORD = ${py(c.wifiPassword)}

SERVER_HOST = ${py(c.serverHost)}
SERVER_PORT = ${c.serverPort}

DEVICE_TOKEN = ${py(c.deviceToken)}
DEVICE_ID = ${py(c.deviceId)}

VOICE = False
RECORD_MAX_SECONDS = 30
VOICE_SECONDS = 4
PROMPT_SECONDS = 8
SHAKE = False
CHIME = False
`;
}

export interface NetIf {
  address: string;
  family: string | number;
  internal: boolean;
}

/** Picks the address the K10 should use to reach this Mac: Wi-Fi/Ethernet (en*) first, private
 * ranges before others, never loopback, link-local or VPN/virtual interfaces. */
export function pickLanAddress(ifaces: Record<string, NetIf[] | undefined>): string | null {
  const candidates: { name: string; address: string }[] = [];
  for (const [name, list] of Object.entries(ifaces)) {
    if (
      /^(lo|utun|llw|awdl|bridge|vmnet|vboxnet|docker|veth|tun|tap|gif|stf|anpi|ap)\d*/.test(name)
    ) {
      continue;
    }
    for (const a of list ?? []) {
      const v4 = a.family === 'IPv4' || a.family === 4;
      if (!v4 || a.internal || a.address.startsWith('169.254.')) continue;
      candidates.push({ name, address: a.address });
    }
  }
  const isPrivate = (ip: string) => /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip);
  const score = (c: { name: string; address: string }) =>
    (c.name.startsWith('en') || c.name.startsWith('eth') || c.name.startsWith('wl') ? 0 : 2) +
    (isPrivate(c.address) ? 0 : 1);
  candidates.sort((a, b) => score(a) - score(b) || a.name.localeCompare(b.name));
  return candidates[0]?.address ?? null;
}

/** Arguments for one mpremote run: copy every file to the device root, then soft-reset so
 * `main.py` starts. `device` is an mpremote connect spec (e.g. /dev/cu.usbmodem1101); omit it to
 * let mpremote pick the first USB serial device. */
export function mpremoteArgs(files: string[], device?: string): string[] {
  return [...(device ? ['connect', device] : []), 'cp', ...files, ':', '+', 'reset'];
}

export interface ZipEntry {
  name: string;
  data: Buffer;
}

/** A minimal zip (deflate, no zip64, fixed 1980-01-01 timestamp so builds are reproducible). */
export function makeZip(entries: ZipEntry[]): Buffer {
  const DOS_TIME = 0;
  const DOS_DATE = (0 << 9) | (1 << 5) | 1; // 1980-01-01
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const e of entries) {
    const name = Buffer.from(e.name, 'utf8');
    const packed = deflateRawSync(e.data, { level: 9 });
    const crc = crc32(e.data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4); // version needed
    local.writeUInt16LE(0x0800, 6); // UTF-8 names
    local.writeUInt16LE(8, 8); // deflate
    local.writeUInt16LE(DOS_TIME, 10);
    local.writeUInt16LE(DOS_DATE, 12);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(packed.length, 18);
    local.writeUInt32LE(e.data.length, 22);
    local.writeUInt16LE(name.length, 26);
    local.writeUInt16LE(0, 28);
    locals.push(local, name, packed);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE((3 << 8) | 20, 4); // made by: Unix, 2.0
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt16LE(8, 10);
    central.writeUInt16LE(DOS_TIME, 12);
    central.writeUInt16LE(DOS_DATE, 14);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(packed.length, 20);
    central.writeUInt32LE(e.data.length, 24);
    central.writeUInt16LE(name.length, 28);
    central.writeUInt32LE((0o100644 << 16) >>> 0, 38); // -rw-r--r--
    central.writeUInt32LE(offset, 42);
    centrals.push(central, name);
    offset += local.length + name.length + packed.length;
  }
  const centralSize = centrals.reduce((n, b) => n + b.length, 0);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(centralSize, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, ...centrals, end]);
}
