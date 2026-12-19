import { mkdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import type { AgentEvent } from '@vibeos/core';
import { ClaudeCodeDriver, discoverClaudeSkills } from '@vibeos/claude-code';
import { CodexAppServerDriver } from '@vibeos/codex';
import type { ProviderDriver } from '@vibeos/orchestration';
import { McpHttpClient, SlackOAuth, SlackReader, TokenFile } from '@vibeos/slack';
import { buildApp } from './app.ts';
import { VERSION, loadConfig, loadDotEnv } from './config.ts';
import { Store } from './db/store.ts';
import { LimitsStore } from './limits.ts';
import type { SlackSetup } from './orchestrator.ts';
import { Orchestrator } from './orchestrator.ts';
import { CommandStt, SayTts } from './speech.ts';

loadDotEnv();
const config = loadConfig();
const store = new Store(config.dbPath);

// Driver events (VibeOS-run sessions) enter the same pipeline as hook events. `ingest` is set
// once the app exists so WebSocket clients see them too.
let ingest: (e: AgentEvent) => void = (e) => store.ingest(e);
const onEvent = (e: AgentEvent) => ingest(e);

const limits = new LimitsStore();
const drivers: ProviderDriver[] = [];
let claude: ClaudeCodeDriver | undefined;
if (config.claude.enabled) {
  drivers.push(
    (claude = new ClaudeCodeDriver({
      bin: config.claude.bin,
      permissionMode: config.claude.permissionMode,
      onEvent,
      onLimits: (l) => limits.update(l, new Date()),
      skills: () =>
        discoverClaudeSkills([
          { dir: join(homedir(), '.claude'), scope: 'user' },
          ...config.projectRoots.map((r) => ({ dir: join(r, '.claude'), scope: 'project' })),
        ]),
    })),
  );
}
if (config.codex.enabled) {
  drivers.push(
    new CodexAppServerDriver({ bin: config.codex.bin, onEvent, clientVersion: VERSION }),
  );
}

let slack: SlackSetup | null = null;
const tokenFile = new TokenFile(config.slack.tokenFile);
const oauth =
  config.slack.clientId && config.slack.clientSecret
    ? new SlackOAuth(
        {
          mcpUrl: config.slack.mcpUrl,
          clientId: config.slack.clientId,
          clientSecret: config.slack.clientSecret,
          redirectUri: `http://localhost:${config.port}/api/integrations/slack/callback`,
        },
        tokenFile,
      )
    : null;
if (oauth) {
  const mcp = new McpHttpClient({ url: config.slack.mcpUrl, getToken: () => oauth.accessToken() });
  slack = {
    reader: new SlackReader(mcp, { workspaceUrl: config.slack.workspaceUrl ?? undefined }),
    oauth,
    channels: config.slack.channels,
    // Read lazily: the user may connect Slack after the server started.
    get selfUserId() {
      return tokenFile.load()?.userId;
    },
  };
}

const orchestrator = new Orchestrator({
  store,
  drivers,
  projectRoots: config.projectRoots,
  slack,
});
const app = await buildApp({
  store,
  config,
  logger: true,
  orchestrator,
  stt: config.stt.command ? new CommandStt(config.stt.command) : null,
  tts: config.tts.provider === 'say' ? new SayTts({ voice: config.tts.voice ?? undefined }) : null,
  bindIngest: (fn) => (ingest = fn),
  claudeInbox: claude,
  limits,
  probeLimits: claude
    ? () => {
        mkdirSync(config.probeDir, { recursive: true });
        return claude.probeLimits(config.probeDir);
      }
    : undefined,
  limitsProbeMinutes: config.limitsProbeMinutes,
});

const shutdown = async () => {
  await Promise.all(drivers.map((d) => d.close?.()));
  await app.close();
  store.close();
  process.exit(0);
};
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

await app.listen({ host: config.host, port: config.port });
app.log.info(`VibeOS dashboard: http://localhost:${config.port}/`);
if (config.projectRoots.length === 0)
  app.log.info('Agent control disabled: set VIBEOS_PROJECT_ROOTS to allow starting sessions.');
