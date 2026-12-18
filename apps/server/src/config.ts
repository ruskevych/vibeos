import { existsSync } from 'node:fs';
import { isAbsolute, join, resolve } from 'node:path';

export const REPO_ROOT = resolve(import.meta.dirname, '../../..');
export const VERSION = '0.1.0';

export interface Config {
  host: string;
  port: number;
  dbPath: string;
  deviceToken: string | null;
  /** If set, raw Claude hook payloads are appended here as JSONL (debugging only). */
  captureDir: string | null;
  /** How long an agent question is held open for an answer from the K10/dashboard (ADR-015). */
  answerWindowSeconds: number;
}

export const DEFAULT_ANSWER_WINDOW_SECONDS = 60;
/** Must stay below the installed answer-hook timeout (300 s). */
export const MAX_ANSWER_WINDOW_SECONDS = 280;

const LOOPBACK_HOSTS = new Set(['127.0.0.1', '::1', 'localhost']);

export function isLoopbackHost(host: string): boolean {
  return LOOPBACK_HOSTS.has(host);
}

/** Load `.env` from the repo root (if present) into process.env without overriding it. */
export function loadDotEnv(path = join(REPO_ROOT, '.env')): void {
  if (existsSync(path)) process.loadEnvFile(path);
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): Config {
  const host = env.VIBEOS_HOST || '127.0.0.1';
  const port = Number(env.VIBEOS_PORT || 7420);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error(`invalid VIBEOS_PORT`);
  const rawDb = env.VIBEOS_DB_PATH || 'data/vibeos.db';
  const dbPath = rawDb === ':memory:' || isAbsolute(rawDb) ? rawDb : join(REPO_ROOT, rawDb);
  const token = env.VIBEOS_DEVICE_TOKEN?.trim();
  const deviceToken = token && token !== 'change-me' ? token : null;
  if (!isLoopbackHost(host) && (!deviceToken || deviceToken.length < 24)) {
    throw new Error(
      `Refusing to bind ${host} without a strong VIBEOS_DEVICE_TOKEN (>= 24 chars). Run \`pnpm bootstrap\`.`,
    );
  }
  const rawCapture = env.VIBEOS_CAPTURE_DIR?.trim();
  const captureDir = rawCapture
    ? isAbsolute(rawCapture)
      ? rawCapture
      : join(REPO_ROOT, rawCapture)
    : null;
  const rawWindow = env.VIBEOS_ANSWER_WINDOW_SECONDS?.trim();
  const window = rawWindow ? Number(rawWindow) : DEFAULT_ANSWER_WINDOW_SECONDS;
  if (!Number.isFinite(window) || window < 0)
    throw new Error('invalid VIBEOS_ANSWER_WINDOW_SECONDS');
  const answerWindowSeconds = Math.min(window, MAX_ANSWER_WINDOW_SECONDS);
  return { host, port, dbPath, deviceToken, captureDir, answerWindowSeconds };
}
