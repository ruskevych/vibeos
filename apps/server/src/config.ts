import { existsSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, isAbsolute, join, resolve } from 'node:path';

export const REPO_ROOT = resolve(import.meta.dirname, '../../..');
export const VERSION = '0.2.0';

export interface Config {
  host: string;
  port: number;
  dbPath: string;
  deviceToken: string | null;
  /** If set, raw Claude hook payloads are appended here as JSONL (debugging only). */
  captureDir: string | null;
  /** Agents may only start inside these directories (ADR-016). Empty = no agent can start. */
  projectRoots: string[];
  claude: { enabled: boolean; bin: string; permissionMode: 'default' | 'acceptEdits' | 'plan' };
  codex: { enabled: boolean; bin: string };
  slack: {
    mcpUrl: string;
    clientId: string | null;
    clientSecret: string | null;
    channels: string[];
    workspaceUrl: string | null;
    tokenFile: string;
  };
  stt: { command: string | null };
  tts: { provider: 'say' | 'none'; voice: string | null };
  /** How long an agent question is held open for an answer from the K10/dashboard (ADR-015). */
  answerWindowSeconds: number;
  /** How long a Claude permission prompt is held for a K10/dashboard decision (ADR-040). */
  approvalWindowSeconds: number;
  /** Minutes between Claude usage-limit probes while a K10 is polling (ADR-028); 0 = off. */
  limitsProbeMinutes: number;
  /** Empty working folder for the probe (it has no tools). */
  probeDir: string;
}

export const DEFAULT_ANSWER_WINDOW_SECONDS = 60;
export const DEFAULT_LIMITS_PROBE_MINUTES = 15;
/** Must stay below the installed answer-hook timeout (300 s). */
export const MAX_ANSWER_WINDOW_SECONDS = 280;
export const DEFAULT_APPROVAL_WINDOW_SECONDS = 300;
/** Must stay below the installed permission-hook timeout (600 s). */
export const MAX_APPROVAL_WINDOW_SECONDS = 580;

const LOOPBACK_HOSTS = new Set(['127.0.0.1', '::1', 'localhost']);
const PERMISSION_MODES = ['default', 'acceptEdits', 'plan'] as const;

export function isLoopbackHost(host: string): boolean {
  return LOOPBACK_HOSTS.has(host);
}

/** Load `.env` from the repo root (if present) into process.env without overriding it. */
export function loadDotEnv(path = join(REPO_ROOT, '.env')): void {
  if (existsSync(path)) process.loadEnvFile(path);
}

function expandHome(p: string): string {
  return p === '~' || p.startsWith('~/') ? join(homedir(), p.slice(1)) : p;
}

function list(v: string | undefined): string[] {
  return (v ?? '')
    .split(',')
    .map((x) => x.trim())
    .filter(Boolean);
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

  const projectRoots = list(env.VIBEOS_PROJECT_ROOTS).map((r) => resolve(expandHome(r)));
  if (projectRoots.some((r) => r === '/' || r === homedir()))
    throw new Error('VIBEOS_PROJECT_ROOTS must list project folders, not / or your home directory');
  const mode = env.VIBEOS_CLAUDE_PERMISSION_MODE || 'default';
  if (!(PERMISSION_MODES as readonly string[]).includes(mode))
    throw new Error('VIBEOS_CLAUDE_PERMISSION_MODE must be default, acceptEdits or plan');
  const dataDir = dbPath === ':memory:' ? join(REPO_ROOT, 'data') : dirname(dbPath);
  const tts = env.VIBEOS_TTS || (process.platform === 'darwin' ? 'say' : 'none');

  const rawWindow = env.VIBEOS_ANSWER_WINDOW_SECONDS?.trim();
  const window = rawWindow ? Number(rawWindow) : DEFAULT_ANSWER_WINDOW_SECONDS;
  if (!Number.isFinite(window) || window < 0)
    throw new Error('invalid VIBEOS_ANSWER_WINDOW_SECONDS');
  const answerWindowSeconds = Math.min(window, MAX_ANSWER_WINDOW_SECONDS);

  const rawApproval = env.VIBEOS_APPROVAL_WINDOW_SECONDS?.trim();
  const approval = rawApproval ? Number(rawApproval) : DEFAULT_APPROVAL_WINDOW_SECONDS;
  if (!Number.isFinite(approval) || approval < 0)
    throw new Error('invalid VIBEOS_APPROVAL_WINDOW_SECONDS');
  const approvalWindowSeconds = Math.min(approval, MAX_APPROVAL_WINDOW_SECONDS);

  const rawProbe = env.VIBEOS_LIMITS_PROBE_MINUTES?.trim();
  const limitsProbeMinutes = rawProbe ? Number(rawProbe) : DEFAULT_LIMITS_PROBE_MINUTES;
  if (!Number.isFinite(limitsProbeMinutes) || limitsProbeMinutes < 0)
    throw new Error('invalid VIBEOS_LIMITS_PROBE_MINUTES');

  return {
    host,
    port,
    dbPath,
    deviceToken,
    captureDir,
    answerWindowSeconds,
    approvalWindowSeconds,
    limitsProbeMinutes,
    probeDir: join(dataDir, 'probe'),
    projectRoots,
    claude: {
      enabled: env.VIBEOS_CLAUDE_CONTROL !== '0',
      bin: env.VIBEOS_CLAUDE_BIN || 'claude',
      permissionMode: mode as Config['claude']['permissionMode'],
    },
    codex: { enabled: env.VIBEOS_CODEX_APP_SERVER === '1', bin: env.VIBEOS_CODEX_BIN || 'codex' },
    slack: {
      mcpUrl: env.VIBEOS_SLACK_MCP_URL || 'https://mcp.slack.com/mcp',
      clientId: env.SLACK_CLIENT_ID?.trim() || null,
      clientSecret: env.SLACK_CLIENT_SECRET?.trim() || null,
      channels: list(env.VIBEOS_SLACK_CHANNELS),
      workspaceUrl: env.VIBEOS_SLACK_WORKSPACE_URL?.trim() || null,
      tokenFile: join(dataDir, 'secrets', 'slack.json'),
    },
    stt: { command: env.VIBEOS_STT_COMMAND?.trim() || null },
    tts: { provider: tts === 'say' ? 'say' : 'none', voice: env.VIBEOS_TTS_VOICE?.trim() || null },
  };
}
