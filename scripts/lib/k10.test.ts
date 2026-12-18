import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { crc32, inflateRawSync } from 'node:zlib';
import { describe, expect, it } from 'vitest';
import {
  K10_DIR,
  K10_DEVICE_FILES,
  type K10Config,
  makeZip,
  mpremoteArgs,
  pickLanAddress,
  renderK10Config,
  validateK10Config,
} from './k10.ts';

const REPO = join(import.meta.dirname, '..', '..');

const good: K10Config = {
  wifiSsid: 'Home "5G"',
  wifiPassword: 'p\\ss\nword',
  serverHost: '192.168.1.20',
  serverPort: 7420,
  deviceToken: 'x'.repeat(32),
  deviceId: 'k10-desk',
};

describe('K10 device files', () => {
  it('ships Beacon with its voice handling built into main.py', () => {
    expect(K10_DIR).toBe('apps/k10-alt');
    expect(K10_DEVICE_FILES).toEqual([
      'faces.py',
      'ui.py',
      'view.py',
      'vibeos_client.py',
      'main.py',
    ]);
    for (const file of K10_DEVICE_FILES)
      expect(readFileSync(join(REPO, K10_DIR, file)).length).toBeGreaterThan(0);
  });

  it('lists every module main.py imports, main.py last', () => {
    const main = readFileSync(join(REPO, K10_DIR, 'main.py'), 'utf8');
    for (const mod of ['ui', 'view', 'vibeos_client']) {
      expect(main).toMatch(new RegExp(`^(import ${mod}|from ${mod} import)`, 'm'));
      expect(K10_DEVICE_FILES).toContain(`${mod}.py`);
    }
    expect(K10_DEVICE_FILES).toContain('faces.py');
    expect(K10_DEVICE_FILES.at(-1)).toBe('main.py');
  });
});

describe('renderK10Config', () => {
  it('has the same keys as config.example.py', () => {
    const keys = (src: string) => [...src.matchAll(/^([A-Z_]+) =/gm)].map((m) => m[1]).sort();
    const example = readFileSync(join(REPO, K10_DIR, 'config.example.py'), 'utf8');
    expect(keys(renderK10Config(good))).toEqual(keys(example));
  });

  it('escapes quotes, backslashes and newlines as Python literals', () => {
    const out = renderK10Config(good);
    expect(out).toContain('WIFI_SSID = "Home \\"5G\\""');
    expect(out).toContain('WIFI_PASSWORD = "p\\\\ss\\nword"');
    expect(out).toContain('SERVER_PORT = 7420\n');
  });
});

describe('validateK10Config', () => {
  it('accepts a good config', () => {
    expect(validateK10Config(good)).toEqual([]);
  });

  it('rejects a weak token, bad host, long ssid and odd device id', () => {
    const problems = validateK10Config({
      ...good,
      wifiSsid: 'x'.repeat(33),
      serverHost: 'mac.local',
      deviceToken: 'change-me',
      deviceId: 'my k10',
    });
    expect(problems).toHaveLength(4);
  });
});

describe('pickLanAddress', () => {
  it('prefers a private en* address and skips loopback, VPN and link-local', () => {
    const ip = pickLanAddress({
      lo0: [{ address: '127.0.0.1', family: 'IPv4', internal: true }],
      utun3: [{ address: '10.8.0.2', family: 'IPv4', internal: false }],
      bridge100: [{ address: '192.168.64.1', family: 'IPv4', internal: false }],
      en7: [{ address: '169.254.10.1', family: 'IPv4', internal: false }],
      en0: [
        { address: 'fe80::1', family: 'IPv6', internal: false },
        { address: '192.168.1.20', family: 'IPv4', internal: false },
      ],
    });
    expect(ip).toBe('192.168.1.20');
  });

  it('returns null without a usable address', () => {
    expect(pickLanAddress({ lo0: [{ address: '127.0.0.1', family: 4, internal: true }] })).toBe(
      null,
    );
  });
});

describe('mpremoteArgs', () => {
  it('copies to the device root, then resets', () => {
    expect(mpremoteArgs(['a.py', 'main.py'])).toEqual(['cp', 'a.py', 'main.py', ':', '+', 'reset']);
    expect(mpremoteArgs(['a.py'], '/dev/cu.usbmodem1101').slice(0, 2)).toEqual([
      'connect',
      '/dev/cu.usbmodem1101',
    ]);
  });
});

describe('makeZip', () => {
  it('writes entries a zip reader can list and inflate', () => {
    const entries = [
      { name: 'vibeos-k10/a.py', data: Buffer.from('print("a")\n') },
      { name: 'vibeos-k10/b.txt', data: Buffer.from('é'.repeat(500)) },
    ];
    const zip = makeZip(entries);

    const eocd = zip.length - 22;
    expect(zip.readUInt32LE(eocd)).toBe(0x06054b50);
    expect(zip.readUInt16LE(eocd + 10)).toBe(2);
    let p = zip.readUInt32LE(eocd + 16);
    for (const e of entries) {
      expect(zip.readUInt32LE(p)).toBe(0x02014b50);
      const packed = zip.readUInt32LE(p + 20);
      const nameLen = zip.readUInt16LE(p + 28);
      const local = zip.readUInt32LE(p + 42);
      expect(zip.toString('utf8', p + 46, p + 46 + nameLen)).toBe(e.name);
      expect(zip.readUInt32LE(local)).toBe(0x04034b50);
      const start = local + 30 + zip.readUInt16LE(local + 26);
      const data = inflateRawSync(zip.subarray(start, start + packed));
      expect(data.equals(e.data)).toBe(true);
      expect(zip.readUInt32LE(p + 16)).toBe(crc32(e.data));
      p += 46 + nameLen;
    }
  });

  it('is reproducible', () => {
    const e = [{ name: 'x', data: Buffer.from('same') }];
    expect(makeZip(e).equals(makeZip(e))).toBe(true);
  });
});
