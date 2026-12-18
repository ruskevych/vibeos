/**
 * Pure, non-destructive edits of a Claude Code settings object (settings.json).
 * Only hook handlers that VibeOS owns (http handlers whose URL contains HOOK_PATH) are touched.
 */

export const HOOK_PATH = '/hooks/claude-code';

/** Hook events VibeOS subscribes to. See docs/integrations/claude-code.md for the mapping. */
export const HOOK_EVENTS = [
  'SessionStart',
  'SessionEnd',
  'UserPromptSubmit',
  'PreToolUse',
  'PostToolUse',
  'PostToolUseFailure',
  'PermissionRequest',
  'Notification',
  'Stop',
  'StopFailure',
] as const;

/** Seconds. HTTP hooks are synchronous, so keep this short; failures never block Claude. */
export const HOOK_TIMEOUT_SECONDS = 2;

type Json = Record<string, unknown>;
interface Group {
  matcher?: string;
  hooks?: Json[];
  [k: string]: unknown;
}

function isOurs(handler: Json): boolean {
  return (
    handler.type === 'http' && typeof handler.url === 'string' && handler.url.includes(HOOK_PATH)
  );
}

function strip(settings: Json): Json {
  const hooks = (settings.hooks ?? {}) as Record<string, Group[]>;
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
  const out: Json = { ...settings, hooks: next };
  if (Object.keys(next).length === 0) delete out.hooks;
  return out;
}

export function installHooks(settings: Json, url: string): Json {
  if (!url.includes(HOOK_PATH)) throw new Error(`hook url must contain ${HOOK_PATH}`);
  const out = strip(settings);
  const hooks = { ...((out.hooks ?? {}) as Record<string, Group[]>) };
  for (const event of HOOK_EVENTS) {
    hooks[event] = [
      ...(hooks[event] ?? []),
      { hooks: [{ type: 'http', url, timeout: HOOK_TIMEOUT_SECONDS }] },
    ];
  }
  return { ...out, hooks };
}

export function uninstallHooks(settings: Json): Json {
  return strip(settings);
}

export function hasHooks(settings: Json): boolean {
  const hooks = (settings.hooks ?? {}) as Record<string, Group[]>;
  return Object.values(hooks).some(
    (groups) => Array.isArray(groups) && groups.some((g) => g.hooks?.some(isOurs)),
  );
}
