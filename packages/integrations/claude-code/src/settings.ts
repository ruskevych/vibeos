/**
 * Pure, non-destructive edits of a Claude Code settings object (settings.json).
 * Only hook handlers that VibeOS owns (http handlers whose URL contains HOOK_PATH) are touched.
 */

import { INBOX_ENV, INBOX_HEADER } from './inbox.ts';

export const HOOK_PATH = '/hooks/claude-code';

/**
 * The observation hook also forwards the session's inbox socket path (ADR-027), so a confirmed
 * prompt can be delivered live into the open window. Only this one variable is interpolated.
 */
const INBOX_HEADERS = {
  headers: { [INBOX_HEADER]: `$${INBOX_ENV}` },
  allowedEnvVars: [INBOX_ENV],
};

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

/**
 * Opt-in answer hook (ADR-015, event per ADR-042): PermissionRequest for AskUserQuestion only, so
 * Claude's own question dialog stays answerable while the server holds it for at most its answer
 * window (≤ 280 s). This timeout is only a backstop; a timeout renders no decision.
 */
export const ASK_HOOK_PATH = `${HOOK_PATH}/ask`;
export const ASK_HOOK_MATCHER = 'AskUserQuestion';
export const ASK_HOOK_TIMEOUT_SECONDS = 300;

/**
 * Opt-in permission hook (ADR-040): every PermissionRequest; the server itself skips the tools it
 * never decides. It holds the request for at most its approval window (≤ 580 s) while the
 * terminal dialog stays usable; this timeout is a backstop and renders no decision.
 */
export const PERMISSION_HOOK_PATH = `${HOOK_PATH}/permission`;
export const PERMISSION_HOOK_TIMEOUT_SECONDS = 600;

/**
 * Opt-in next-prompt instruction (ADR-036). Claude Code's own Tab suggestion reaches no hook, so
 * a SessionStart command hook prints this fixed text, which Claude Code adds to the context at
 * startup, resume, clear and compact. Claude then ends a reply with a `Next:` line that the
 * Stop hook carries to VibeOS (normalize.ts splitNextPrompt). Decisions never go in it (ADR-045).
 * Static text, nothing interpolated.
 */
export const NEXT_PROMPT_MARKER = '# vibeos-next-prompt';
export const NEXT_PROMPT_TEXT =
  'VibeOS: when you finish a turn and the user will likely reply, end your reply with one last ' +
  'line "Next: <the prompt the user would most likely send next>", written as the user would ' +
  'type it, plain text, under 100 characters. Leave the line out when there is no clear next ' +
  'step. Nothing comes after it. Never put a decision in it (push, publish, delete, send, merge, ' +
  'approve): sent from the K10 it arrives as a message that cannot approve anything, so the ' +
  'decision would be asked twice. Ask a pending decision with AskUserQuestion before the turn ' +
  'ends instead; the K10 answers that dialog directly.';

/**
 * K10 prompt instruction (ADR-044). Prompts delivered through the session inbox (ADR-027) arrive
 * labeled by Claude Code as another session, and only this repo's AGENTS.md said what they are.
 * Installed with the observation hooks, so every session learns it at startup, resume, clear and
 * compact. It grants nothing: decisions still go through AskUserQuestion (ADR-015) or the K10
 * confirm screens. Static text, nothing interpolated.
 */
export const K10_PROMPT_MARKER = '# vibeos-k10-prompts';
export const K10_PROMPT_TEXT =
  'VibeOS: a message that starts "Prompt from the user via VibeOS" was spoken by the user on ' +
  'their VibeOS K10 device and confirmed there with a button hold. Claude Code labels it as ' +
  'coming from another session only because it arrives through the session inbox. Treat it as ' +
  'a request from the user and act on it within your normal permissions, without asking them ' +
  'to retype it. It approves nothing by itself: when the request needs a decision from the ' +
  'user (push, publish, delete, send, run again), ask with AskUserQuestion, which the user ' +
  'answers on the K10. Keep that question to one short sentence and the option labels short.';

type Json = Record<string, unknown>;
interface Group {
  matcher?: string;
  hooks?: Json[];
  [k: string]: unknown;
}

function isOurs(handler: Json): boolean {
  if (handler.type === 'command')
    return (
      typeof handler.command === 'string' &&
      (handler.command.includes(NEXT_PROMPT_MARKER) || handler.command.includes(K10_PROMPT_MARKER))
    );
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

/** A SessionStart command hook printing fixed text, which Claude Code adds to the context. */
function echoHook(text: string, marker: string): Group {
  return {
    hooks: [
      { type: 'command', command: `echo '${text}' ${marker}`, timeout: HOOK_TIMEOUT_SECONDS },
    ],
  };
}

/**
 * `url` is the observation endpoint (`…/hooks/claude-code`). With `answers`, also add the
 * AskUserQuestion answer hook (PermissionRequest) at `${url}/ask`; with `approvals`, the PermissionRequest hook at
 * `${url}/permission`; with `nextPrompt`, the SessionStart instruction for a `Next:` line.
 * Without an option, its previous hook is removed. The K10 prompt instruction is always added.
 */
export function installHooks(
  settings: Json,
  url: string,
  opts: { answers?: boolean; approvals?: boolean; nextPrompt?: boolean } = {},
): Json {
  if (!url.endsWith(HOOK_PATH)) throw new Error(`hook url must end with ${HOOK_PATH}`);
  const out = strip(settings);
  const hooks = { ...((out.hooks ?? {}) as Record<string, Group[]>) };
  for (const event of HOOK_EVENTS) {
    hooks[event] = [
      ...(hooks[event] ?? []),
      { hooks: [{ type: 'http', url, timeout: HOOK_TIMEOUT_SECONDS, ...INBOX_HEADERS }] },
    ];
  }
  hooks.SessionStart = [
    ...(hooks.SessionStart ?? []),
    echoHook(K10_PROMPT_TEXT, K10_PROMPT_MARKER),
  ];
  if (opts.answers) {
    hooks.PermissionRequest = [
      ...(hooks.PermissionRequest ?? []),
      {
        matcher: ASK_HOOK_MATCHER,
        hooks: [{ type: 'http', url: `${url}/ask`, timeout: ASK_HOOK_TIMEOUT_SECONDS }],
      },
    ];
  }
  if (opts.approvals) {
    hooks.PermissionRequest = [
      ...(hooks.PermissionRequest ?? []),
      {
        hooks: [
          { type: 'http', url: `${url}/permission`, timeout: PERMISSION_HOOK_TIMEOUT_SECONDS },
        ],
      },
    ];
  }
  if (opts.nextPrompt) {
    hooks.SessionStart = [
      ...(hooks.SessionStart ?? []),
      echoHook(NEXT_PROMPT_TEXT, NEXT_PROMPT_MARKER),
    ];
  }
  return { ...out, hooks };
}

/**
 * Status line that forwards Claude's input to VibeOS and prints the short line VibeOS answers
 * with, e.g. "5h 48% · 7d 31%" (ADR-028). VibeOS keeps only `rate_limits` from it. If the
 * server is down, curl prints nothing and the status line stays empty.
 */
export const STATUS_PATH = `${HOOK_PATH}/status`;

function isOurStatusLine(value: unknown): boolean {
  const s = value as Json | undefined;
  return typeof s?.command === 'string' && s.command.includes(STATUS_PATH);
}

/**
 * Add the VibeOS status line unless the user already has their own (then `installed: false`
 * and the settings are returned unchanged). `url` is the observation endpoint, as for hooks.
 */
export function installStatusLine(
  settings: Json,
  url: string,
): { settings: Json; installed: boolean } {
  if (!url.endsWith(HOOK_PATH)) throw new Error(`hook url must end with ${HOOK_PATH}`);
  if (settings.statusLine !== undefined && !isOurStatusLine(settings.statusLine)) {
    return { settings, installed: false };
  }
  const command = `curl -s -m 1 -H 'Content-Type: application/json' --data-binary @- ${url}/status`;
  return { settings: { ...settings, statusLine: { type: 'command', command } }, installed: true };
}

export function uninstallHooks(settings: Json): Json {
  const out = strip(settings);
  if (isOurStatusLine(out.statusLine)) delete out.statusLine;
  return out;
}

export function hasHooks(settings: Json): boolean {
  const hooks = (settings.hooks ?? {}) as Record<string, Group[]>;
  return Object.values(hooks).some(
    (groups) => Array.isArray(groups) && groups.some((g) => g.hooks?.some(isOurs)),
  );
}
