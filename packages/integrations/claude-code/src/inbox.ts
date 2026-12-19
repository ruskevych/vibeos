/**
 * Live delivery into an open Claude Code session through its cross-session inbox socket
 * (ADR-027). Each session binds a per-user Unix socket and exports its path to hooks as
 * CLAUDE_CODE_MESSAGING_SOCKET; our HTTP hook forwards it in a header. A message posted there
 * starts a turn in the open window (desktop app or terminal) as "a message from another session".
 *
 * The frame is `{"type":"user","message":{"role":"user","content":"…"}}` plus a newline, the
 * example Claude Code itself documents for a script posting to its own socket (verified against
 * Claude Code 2.1.337 in the desktop app). The docs do not publish the frame, so callers must
 * fall back to `claude -p --resume` when posting fails.
 */
import { lstatSync } from 'node:fs';
import { createConnection } from 'node:net';

/** HTTP header the observation hook sends the socket path in (see settings.ts). */
export const INBOX_HEADER = 'x-claude-messaging-socket';
export const INBOX_ENV = 'CLAUDE_CODE_MESSAGING_SOCKET';

/** Where Claude Code puts inbox sockets on macOS/Linux: /tmp/cc-socks[-uid]/<pid>.sock. */
const SOCKET_PATH = /^\/(private\/)?tmp\/cc-socks(-\d+)?\/\d+\.sock$/;

/**
 * Accept a header value only if it names a real socket (not a symlink) in Claude's socket
 * directory, owned by the user this server runs as. The value comes from a loopback hook, but it
 * is still external input: never connect anywhere else.
 */
export function validInboxPath(value: unknown, uid = process.getuid?.()): string | null {
  if (typeof value !== 'string' || !SOCKET_PATH.test(value)) return null;
  try {
    const st = lstatSync(value);
    if (!st.isSocket()) return null;
    if (uid !== undefined && st.uid !== uid) return null;
    return value;
  } catch {
    return null;
  }
}

const INBOX_LABEL =
  'Prompt from the user via VibeOS (answer here; there is no session to reply to):';

/** The text Claude reads. It arrives labeled as another session, so say where it came from. */
export function inboxText(prompt: string): string {
  return `${INBOX_LABEL}\n${prompt}`;
}

/** The prompt as the person said it: the hook reports the label too, which is ours, not theirs. */
export function withoutInboxLabel(text: string): string {
  return text.startsWith(INBOX_LABEL) ? text.slice(INBOX_LABEL.length).trimStart() : text;
}

export type InboxPoster = (socketPath: string, text: string) => Promise<void>;

/** Write one frame and close. Rejects if the socket is gone or does not accept it in time. */
export const postToInbox: InboxPoster = (socketPath, text) =>
  new Promise((resolve, reject) => {
    const frame = `${JSON.stringify({ type: 'user', message: { role: 'user', content: text } })}\n`;
    const sock = createConnection(socketPath);
    const timer = setTimeout(() => {
      sock.destroy();
      reject(new Error('inbox socket timed out'));
    }, 3000);
    sock.on('error', (err) => {
      clearTimeout(timer);
      reject(err);
    });
    sock.on('connect', () => {
      sock.end(frame, () => {
        clearTimeout(timer);
        resolve();
      });
    });
  });
