import { execFile } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { SpeechToText, TextToSpeech } from '@vibeos/voice';

export type Exec = (
  file: string,
  args: string[],
  opts: { timeout: number },
) => Promise<{ stdout: string }>;

const defaultExec: Exec = (file, args, opts) =>
  new Promise((resolve, reject) =>
    execFile(file, args, { timeout: opts.timeout, maxBuffer: 1024 * 1024 }, (err, stdout) =>
      err ? reject(err) : resolve({ stdout: String(stdout) }),
    ),
  );

/** Run `fn` with a private temp dir that is always removed (audio is never kept). */
async function withTempDir<T>(fn: (dir: string) => Promise<T>): Promise<T> {
  const dir = mkdtempSync(join(tmpdir(), 'vibeos-voice-'));
  try {
    return await fn(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

/**
 * macOS `say` (built in) → 16 kHz 16-bit stereo WAV. Stereo because the K10 docs say TF-card
 * WAV playback only supports two-channel files (unverified on hardware).
 */
export class SayTts implements TextToSpeech {
  readonly id = 'say';
  readonly #voice?: string;
  readonly #exec: Exec;
  constructor(opts: { voice?: string; exec?: Exec } = {}) {
    this.#voice = opts.voice;
    this.#exec = opts.exec ?? defaultExec;
  }
  async synthesize(text: string): Promise<Uint8Array> {
    return withTempDir(async (dir) => {
      const out = join(dir, 'speech.wav');
      const args = ['-o', out, '--file-format=WAVE', '--data-format=LEI16@16000', '--channels=2'];
      if (this.#voice) args.push('-v', this.#voice);
      // `--` ends options so text starting with "-" is spoken, not parsed.
      args.push('--', text.slice(0, 500));
      await this.#exec('/usr/bin/say', args, { timeout: 15_000 });
      return new Uint8Array(readFileSync(out));
    });
  }
}

/**
 * Drop whisper's non-speech labels: `[BLANK_AUDIO]`, `(static)`, `(indistinct chatter)`,
 * `*music*`. A clip with no words then comes back empty, so `/api/voice/prompt` answers
 * "No speech heard." instead of proposing the label as the user's prompt (VOS-095).
 */
export function cleanTranscript(stdout: string): string {
  return stdout
    .replace(/\[[^\]]*\]|\([^)]*\)|\*[^*]*\*/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/**
 * Speech-to-text through a local command configured in `.env` (e.g. whisper.cpp):
 * `VIBEOS_STT_COMMAND="/opt/homebrew/bin/whisper-cli -m /models/ggml-base.en.bin -nt -np -f {wav}"`.
 * Split on whitespace, `{wav}` replaced by the temp file path; run without a shell. The command
 * comes only from the Mac's own config, never from a request.
 */
export class CommandStt implements SpeechToText {
  readonly id = 'command';
  readonly #argv: string[];
  readonly #exec: Exec;
  constructor(command: string, exec?: Exec) {
    this.#argv = command.trim().split(/\s+/);
    if (!this.#argv[0] || !this.#argv.includes('{wav}'))
      throw new Error('VIBEOS_STT_COMMAND must contain {wav}');
    this.#exec = exec ?? defaultExec;
  }
  async transcribe(wav: Uint8Array): Promise<string> {
    return withTempDir(async (dir) => {
      const file = join(dir, 'input.wav');
      writeFileSync(file, wav, { mode: 0o600 });
      const [bin, ...args] = this.#argv.map((a) => (a === '{wav}' ? file : a));
      const { stdout } = await this.#exec(bin!, args, { timeout: 60_000 });
      return cleanTranscript(stdout);
    });
  }
}
