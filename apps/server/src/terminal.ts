import { execFile } from 'node:child_process';
import { chmod, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

/** Single-quote a word for /bin/sh. */
export function shellQuote(word: string): string {
  return /^[\w./=:@-]+$/.test(word) ? word : `'${word.replaceAll("'", `'\\''`)}'`;
}

/**
 * The `.command` script that opens a session in a terminal (ADR-023): it deletes itself, changes
 * into the session's folder and replaces itself with the agent's resume command.
 */
export function terminalScript(cwd: string, argv: readonly string[]): string {
  if (!argv.length) throw new Error('empty command');
  return [
    '#!/bin/sh',
    '# Opened by VibeOS (ADR-023): resume an agent session in this window.',
    'rm -f -- "$0"',
    `cd -- ${shellQuote(cwd)} || exit 1`,
    `exec ${argv.map(shellQuote).join(' ')}`,
    '',
  ].join('\n');
}

/**
 * Open `argv` in `cwd` in the user's default terminal app (macOS: `open file.command`). The
 * terminal starts a fresh login shell, so the server's environment is not inherited.
 */
export async function openInTerminal(cwd: string, argv: readonly string[]): Promise<void> {
  if (process.platform !== 'darwin') throw new Error('opening a terminal works only on macOS');
  const dir = await mkdtemp(join(tmpdir(), 'vibeos-term-'));
  const file = join(dir, 'vibeos-resume.command');
  await writeFile(file, terminalScript(cwd, argv), { mode: 0o700 });
  await chmod(file, 0o700);
  const env = Object.fromEntries(
    Object.entries(process.env).filter(([k]) => !/^(VIBEOS_|SLACK_)/.test(k)),
  );
  try {
    await new Promise<void>((resolve, reject) =>
      execFile('open', [file], { env, timeout: 10_000 }, (err) => (err ? reject(err) : resolve())),
    );
  } finally {
    setTimeout(() => void rm(dir, { recursive: true, force: true }), 60_000).unref();
  }
}
