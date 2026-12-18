// @ts-check
// Right-hand panes: live activity, tasks (+ Slack), system, and the session detail that replaces
// them while a session is selected.
import { ATTENTION, STATUS, ago, btn, clock, get, h, post, rule, span } from './dom.js';

/** @typedef {import('../../../packages/core/src/model.ts').Session} Session */
/** @typedef {import('../../../packages/core/src/model.ts').StoredEvent} StoredEvent */
/** @typedef {import('../../../packages/core/src/task.ts').Task} Task */

/** One log line: `12:01:02 tool.started  project  summary`. @param {StoredEvent} e @param {boolean} [withProject] */
export function eventLine(e, withProject = true) {
  const text = String(e.payload.summary ?? e.payload.text ?? e.payload.message ?? '');
  const kind =
    e.eventType.startsWith('turn.failed') || e.eventType.endsWith('error')
      ? 'c-red'
      : e.eventType.startsWith('approval') || e.eventType.startsWith('input')
        ? 'c-yellow'
        : e.eventType.startsWith('prompt')
          ? 'c-accent'
          : 'c-dim';
  return h(
    'div',
    { class: 'log' },
    h('span', { class: 'c-dim' }, clock(e.timestamp)),
    h('span', { class: kind }, e.eventType),
    withProject ? h('span', { class: 'proj' }, e.project || e.sessionId.slice(0, 8)) : null,
    h('span', { class: 'msg' }, text),
  );
}

/** @param {StoredEvent[]} events */
export function activityPane(events) {
  if (!events.length) return [h('div', { class: 'empty' }, 'No activity yet.')];
  return events
    .slice()
    .reverse()
    .map((e) => eventLine(e));
}

/**
 * @param {Task[]} open @param {any} integrations
 * @param {{ onChange: () => void, say: (text: string) => void }} ctx
 */
export function tasksPane(open, integrations, ctx) {
  const slack = integrations?.slack;
  const slackLine = !slack
    ? h('div', { class: 'c-dim' }, 'slack  …')
    : !slack.configured
      ? h(
          'div',
          { class: 'c-dim' },
          'slack  not configured (SLACK_CLIENT_ID / SLACK_CLIENT_SECRET in .env)',
        )
      : slack.connected
        ? h(
            'div',
            { class: 'row' },
            h('span', { class: 'c-green' }, '● '),
            h('span', {}, `slack  ${slack.teamName ?? 'connected'} · ${slack.channels} channels`),
            h('span', { class: 'grow' }),
            btn('check slack', async () => {
              ctx.say('Checking Slack…');
              const r = await post('/api/integrations/slack/triage', {});
              ctx.say(
                r.ok
                  ? `Slack: ${r.data.proposed.length} new, ${r.data.duplicates.length} duplicates, ${r.data.scannedMessages} messages scanned.`
                  : `Slack: ${r.data?.error ?? 'failed'}`,
              );
              ctx.onChange();
            }),
          )
        : h(
            'div',
            { class: 'row' },
            h('span', { class: 'c-dim' }, '○ slack  not connected '),
            h('a', { href: '/api/integrations/slack/connect', class: 'btn' }, 'connect'),
          );
  const list = open.length
    ? open.map((t) =>
        h(
          'div',
          { class: 'item' },
          h(
            'div',
            { class: 'row' },
            h(
              'span',
              { class: t.priority === 'high' ? 'c-red' : 'c-dim' },
              t.priority === 'high' ? '▲ ' : '· ',
            ),
            h('span', { class: 'title' }, t.title),
          ),
          h(
            'div',
            { class: 'sub c-dim' },
            `${t.approvalStatus} · `,
            t.source.url
              ? h(
                  'a',
                  { href: t.source.url, target: '_blank', rel: 'noopener' },
                  t.source.integration,
                )
              : t.source.integration,
            t.source.channel ? ` #${t.source.channel}` : '',
            t.suggestedAction ? ` · ${t.suggestedAction}` : '',
            t.suggestedAgent ? ` · ${t.suggestedAgent}` : '',
            t.project ? ` · ${t.project}` : '',
          ),
          t.source.excerpt ? h('div', { class: 'sub quote' }, t.source.excerpt) : null,
          t.approvalStatus === 'proposed' ? taskButtons(t, ctx.onChange) : null,
        ),
      )
    : [h('div', { class: 'empty' }, 'No open tasks.')];
  return [slackLine, rule('open tasks', open.length || ''), ...list];
}

/** @param {Task} t @param {() => void} onChange */
export function taskButtons(t, onChange) {
  const review = /** @param {'approved' | 'rejected'} decision */ (decision) => async () => {
    await post(`/api/tasks/${t.id}/review`, { decision });
    onChange();
  };
  return h(
    'div',
    { class: 'row actions' },
    btn('approve', review('approved'), { kind: 'primary' }),
    btn('reject', review('rejected'), { kind: 'quiet' }),
  );
}

/** @param {any} sys @param {boolean} live */
export function systemPane(sys, live) {
  if (!sys) return [h('div', { class: 'empty' }, 'Loading…')];
  /** @param {string} k @param {Node | string} v */
  const kv = (k, v) =>
    h('div', { class: 'kv' }, h('span', { class: 'c-dim' }, k), h('span', {}, v));
  const devices = sys.devices.length
    ? sys.devices.map((/** @type {{id: string, ip: string, lastSeen: string}} */ d) => {
        const age = Date.now() - Date.parse(d.lastSeen);
        return h(
          'div',
          { class: 'log' },
          h('span', { class: age < 30_000 ? 'c-green' : 'c-dim' }, age < 30_000 ? '●' : '○'),
          h('span', {}, d.id),
          h('span', { class: 'c-dim' }, d.ip),
          h('span', { class: 'c-dim' }, `seen ${span(age)} ago`),
        );
      })
    : [h('div', { class: 'empty' }, 'No device has polled yet.')];
  return [
    kv('server', `v${sys.version} · up ${ago(sys.startedAt)}`),
    kv(
      'live',
      h(
        'span',
        { class: live ? 'c-green' : 'c-red' },
        live ? '● websocket connected' : '○ offline',
      ),
    ),
    kv('clients', `${sys.websocketClients} websocket`),
    kv('database', `${sys.db.sessions} sessions · ${sys.db.events} events`),
    kv('last event', sys.db.lastEventAt ? `${ago(sys.db.lastEventAt)} ago` : '—'),
    rule('devices', sys.devices.length || ''),
    ...devices,
  ];
}

const SAFE_ID = /^[\w.:-]{1,128}$/;

/** Single-quote a shell word unless it is plainly safe. @param {string} v */
const shellWord = (v) => (/^[\w./-]+$/.test(v) ? v : `'${v.replaceAll("'", `'\\''`)}'`);

/**
 * Terminal command that reopens a session interactively, for the user to copy (VOS-053). Never
 * run by VibeOS. The folder comes from the newest event that recorded one (prompt.submitted);
 * without it the command has no `cd`, and Claude only finds the session from its project folder.
 * @param {Session} s @param {StoredEvent[] | null} events
 * @returns {{ command: string, cwd: string | null } | null}
 */
export function resumeCommand(s, events) {
  if (!SAFE_ID.test(s.sessionId)) return null;
  const run =
    s.agent === 'claude-code'
      ? `claude --resume ${s.sessionId}`
      : s.agent === 'codex'
        ? `codex resume ${s.sessionId}`
        : null;
  if (!run) return null;
  const cwd =
    (events ?? [])
      .map((e) => e.payload?.cwd)
      .findLast((c) => typeof c === 'string' && c.startsWith('/')) ?? null;
  return { command: cwd ? `cd ${shellWord(String(cwd))} && ${run}` : run, cwd: cwd && String(cwd) };
}

/**
 * Resume row: the command as selectable text, a copy button and "open in terminal".
 * @param {Session} s @param {StoredEvent[]} events @param {(s: Session) => void} openTerminal
 */
function resumeRow(s, events, openTerminal) {
  const r = resumeCommand(s, events);
  if (!r) return null;
  const copy = btn('copy', async () => {
    const label = /** @type {Text} */ (copy.lastChild);
    try {
      await navigator.clipboard.writeText(r.command);
      label.textContent = 'copied';
    } catch {
      // Clipboard API refused (e.g. an embedded browser): select the text, try the old way.
      window.getSelection()?.selectAllChildren(code);
      label.textContent = document.execCommand('copy') ? 'copied' : 'press ⌘C';
    }
    setTimeout(() => (label.textContent = 'copy'), 2500);
  });
  const code = h(
    'code',
    {
      class: 'cmd',
      title:
        s.agent === 'codex'
          ? 'Codex resume syntax from the docs, not yet tried with a real install'
          : 'Paste into a terminal to continue this session there',
    },
    r.command,
  );
  return h(
    'div',
    { class: 'kv' },
    h('span', { class: 'c-dim' }, 'resume'),
    h(
      'span',
      {},
      code,
      ' ',
      copy,
      r.cwd ? ' ' : null,
      // Proposes agent.open_terminal; it runs only after confirm (ADR-017, ADR-023).
      r.cwd ? btn('open in terminal', () => openTerminal(s)) : null,
      r.cwd ? null : h('div', { class: 'c-dim' }, `run it in the ${s.project || 'project'} folder`),
    ),
  );
}

/**
 * Session detail pane.
 * @param {Session} s @param {StoredEvent[] | null} events @param {string | null} questionId
 * @param {{ close: () => void, dismiss: (key: string) => void, answer: (id: string) => void, openTerminal: (s: Session) => void }} ctx
 */
export function detailPane(s, events, questionId, ctx) {
  const [glyph, color] = STATUS[s.status] ?? ['·', 'c-dim'];
  /** @param {string} k @param {Node | string | null} v */
  const kv = (k, v) =>
    h('div', { class: 'kv' }, h('span', { class: 'c-dim' }, k), h('span', {}, v ?? '—'));
  const att = s.attention ? (ATTENTION[s.attention.kind] ?? ['!', 'c-yellow']) : null;
  return [
    h(
      'div',
      { class: 'row dhead' },
      h('span', { class: color }, `${glyph} `),
      h('b', {}, s.project || '(unknown project)'),
      h('span', { class: 'c-dim' }, ` · ${s.agent}`),
      h('span', { class: 'grow' }),
      btn('close', ctx.close, { kind: 'quiet', key: 'esc' }),
    ),
    att && s.attention
      ? h(
          'div',
          { class: 'needs' },
          h('span', { class: att[1] }, `${att[0]} ${s.attention.kind} `),
          h('span', {}, s.attention.reason),
          h(
            'div',
            { class: 'row actions' },
            questionId
              ? btn('answer question', () => ctx.answer(questionId), { kind: 'primary' })
              : null,
            btn('dismiss', () => ctx.dismiss(s.key), { kind: 'quiet' }),
          ),
        )
      : null,
    kv('status', h('span', { class: color }, s.status.replaceAll('_', ' '))),
    kv('task', s.currentTask),
    kv('last', s.lastAction),
    kv('started', `${clock(s.startedAt)} · ${ago(s.startedAt)} ago`),
    kv('activity', `${ago(s.lastActivityAt)} ago · ${s.eventCount} events`),
    s.endedAt ? kv('ended', `${clock(s.endedAt)}`) : null,
    kv('session', h('span', { class: 'c-dim' }, s.sessionId)),
    events ? resumeRow(s, events, ctx.openTerminal) : null,
    rule('events', events?.length ?? ''),
    ...(events === null
      ? [h('div', { class: 'empty' }, 'Loading…')]
      : events.length
        ? events
            .slice()
            .reverse()
            .map((e) => eventLine(e, false))
        : [h('div', { class: 'empty' }, 'No events.')]),
  ];
}

/** Oldest first, like the live stream. @param {string} key */
export async function loadSessionEvents(key) {
  const data = await get(`/api/sessions/${encodeURIComponent(key)}`);
  return /** @type {StoredEvent[]} */ (data.events);
}
