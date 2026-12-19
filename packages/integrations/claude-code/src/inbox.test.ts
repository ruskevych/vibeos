import { mkdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:net';
import type { Server } from 'node:net';
import { afterEach, describe, expect, it } from 'vitest';
import { INBOX_HEADER, installHooks, postToInbox, validInboxPath } from './index.ts';

// Shaped like Claude's own per-user socket directory so the path check accepts it.
const dir = `/tmp/cc-socks-${process.pid}${Date.now() % 100000}`;
let server: Server | undefined;

function listen(path: string, onData: (s: string) => void = () => {}): Promise<void> {
  mkdirSync(dir, { recursive: true });
  server = createServer((c) => {
    let got = '';
    c.setEncoding('utf8');
    c.on('data', (d: string) => (got += d));
    c.on('end', () => onData(got));
  });
  return new Promise((r) => server!.listen(path, r));
}

afterEach(async () => {
  await new Promise((r) => (server ? server.close(r) : r(null)));
  server = undefined;
  rmSync(dir, { recursive: true, force: true });
});

describe('Claude inbox socket (ADR-027)', () => {
  it('accepts only a real socket in Claude’s socket directory', async () => {
    const sock = `${dir}/123.sock`;
    await listen(sock);
    expect(validInboxPath(sock)).toBe(sock);
    expect(validInboxPath(sock, 999999)).toBeNull(); // owned by someone else
    writeFileSync(`${dir}/5.sock`, 'x');
    expect(validInboxPath(`${dir}/5.sock`)).toBeNull(); // not a socket
    symlinkSync(sock, `${dir}/6.sock`);
    expect(validInboxPath(`${dir}/6.sock`)).toBeNull(); // symlink
    expect(validInboxPath(`${dir}/404.sock`)).toBeNull();
    expect(validInboxPath('/var/run/docker.sock')).toBeNull();
    expect(validInboxPath(`${dir}/../cc-socks/1.sock`)).toBeNull();
    expect(validInboxPath(['/tmp/cc-socks/1.sock'])).toBeNull();
    expect(validInboxPath('')).toBeNull();
  });

  it('posts one user frame and closes; rejects when nobody listens', async () => {
    const sock = `${dir}/124.sock`;
    const received = new Promise<string>((r) => void listen(sock, r));
    await new Promise((r) => setTimeout(r, 20));
    await postToInbox(sock, 'line one\n"quoted"');
    expect(JSON.parse((await received).trim())).toEqual({
      type: 'user',
      message: { role: 'user', content: 'line one\n"quoted"' },
    });
    await expect(postToInbox(`${dir}/125.sock`, 'x')).rejects.toThrow();
  });

  it('the observation hook forwards only the socket variable', () => {
    const out = installHooks({}, 'http://127.0.0.1:7420/hooks/claude-code') as {
      hooks: Record<string, { hooks: Record<string, unknown>[] }[]>;
    };
    expect(out.hooks.Stop![0]!.hooks[0]).toMatchObject({
      headers: { [INBOX_HEADER]: '$CLAUDE_CODE_MESSAGING_SOCKET' },
      allowedEnvVars: ['CLAUDE_CODE_MESSAGING_SOCKET'],
    });
  });
});
