/**
 * Pure, non-destructive edits of a Codex hooks.json object (`$CODEX_HOME/hooks.json`).
 * Only handlers VibeOS owns (command handlers whose command contains HOOK_PATH) are touched.
 * Codex has no HTTP handler type, so the handler is a `curl` forwarder that pipes stdin to the
 * server, discards the response (stdout from a hook can be read by Codex) and always exits 0.
 */

export const HOOK_PATH = '/hooks/codex';

/** Hook events VibeOS subscribes to. See docs/integrations/codex.md for the mapping. */
export const CODEX_HOOK_EVENTS = [
  'SessionStart',
  'SessionEnd',
  'UserPromptSubmit',
  'PreToolUse',
  'PostToolUse',
  'PermissionRequest',
  'Stop',
  'Interrupt',
  'PostModelRequest',
] as const;

/** Seconds. Codex clamps SessionEnd/Interrupt to ≤ 3 s; async hooks cannot block anyway. */
export const CODEX_HOOK_TIMEOUT_SECONDS = 3;

/** Shell command that forwards the hook's stdin JSON to VibeOS. */
export function forwarderCommand(url: string): string {
  if (!url.includes(HOOK_PATH)) throw new Error(`hook url must contain ${HOOK_PATH}`);
  if (!/^http:\/\/(127\.0\.0\.1|localhost|\[::1\])(:\d+)?\//.test(url))
    throw new Error('hook url must be a loopback http url');
  return (
    `curl -s -o /dev/null --max-time 2 -X POST -H 'Content-Type: application/json' ` +
    `--data-binary @- '${url}' || true`
  );
}

type Json = Record<string, unknown>;
interface Group {
  matcher?: string;
  hooks?: Json[];
  [k: string]: unknown;
}

function isOurs(handler: Json): boolean {
  return (
    handler.type === 'command' &&
    typeof handler.command === 'string' &&
    handler.command.includes(HOOK_PATH)
  );
}

function strip(config: Json): Json {
  const hooks = (config.hooks ?? {}) as Record<string, Group[]>;
  const next: Record<string, Group[]> = {};
  for (const [event, groups] of Object.entries(hooks)) {
    if (!Array.isArray(groups)) {
      next[event] = groups;
      continue;
    }
    const kept = groups
      .map((g) => (Array.isArray(g.hooks) ? { ...g, hooks: g.hooks.filter((h) => !isOurs(h)) } : g))
      .filter((g) => !Array.isArray(g.hooks) || g.hooks.length > 0);
    if (kept.length > 0) next[event] = kept;
  }
  const out: Json = { ...config, hooks: next };
  if (Object.keys(next).length === 0) delete out.hooks;
  return out;
}

export function installCodexHooks(config: Json, url: string): Json {
  const command = forwarderCommand(url);
  const out = strip(config);
  const hooks = { ...((out.hooks ?? {}) as Record<string, Group[]>) };
  for (const event of CODEX_HOOK_EVENTS) {
    hooks[event] = [
      ...(hooks[event] ?? []),
      {
        hooks: [
          {
            type: 'command',
            command,
            // Codex always runs SessionEnd synchronously (and warns if marked async).
            async: event !== 'SessionEnd',
            timeout: CODEX_HOOK_TIMEOUT_SECONDS,
          },
        ],
      },
    ];
  }
  return { ...out, hooks };
}

export function uninstallCodexHooks(config: Json): Json {
  return strip(config);
}

export function hasCodexHooks(config: Json): boolean {
  const hooks = (config.hooks ?? {}) as Record<string, Group[]>;
  return Object.values(hooks).some(
    (groups) => Array.isArray(groups) && groups.some((g) => g.hooks?.some(isOurs)),
  );
}
