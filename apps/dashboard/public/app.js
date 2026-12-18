// @ts-check
// VibeOS dashboard — dependency-free ES module, no build step. Read-only except "dismiss".
/** @typedef {import('../../../packages/core/src/model.ts').Session} Session */
/** @typedef {import('../../../packages/core/src/model.ts').StoredEvent} StoredEvent */
/** @typedef {import('../../../packages/core/src/summary.ts').Overview} Overview */

/** @type {{ sessions: Map<string, Session>, events: StoredEvent[], overview: Overview | null, selected: string | null }} */
const state = { sessions: new Map(), events: [], overview: null, selected: null };
const ATTENTION_ORDER = { approval: 1, input: 2, error: 3, review: 4 };
const MAX_EVENTS = 200;

/** @param {string} id */
const $ = (id) => /** @type {HTMLElement} */ (document.getElementById(id));

/**
 * Tiny DOM builder. Children are strings (set as text, never HTML) or nodes.
 * @param {string} tag @param {Record<string, string>} [attrs] @param {(Node | string | null)[]} children
 */
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  for (const c of children) if (c !== null) el.append(c);
  return el;
}

/** @param {string} iso */
function ago(iso) {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  return `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`;
}

/** @param {Session} s */
function duration(s) {
  const end = s.endedAt ? Date.parse(s.endedAt) : Date.now();
  return ago(new Date(Date.now() - (end - Date.parse(s.startedAt))).toISOString());
}

/** @param {Session} s */
function card(s) {
  const att = s.attention
    ? h('span', { class: `badge att-${s.attention.kind}` }, s.attention.kind)
    : h('span', { class: 'badge' }, s.status.replaceAll('_', ' '));
  const el = h(
    'div',
    { class: `card st-${s.status}${s.endedAt ? ' ended' : ''}` },
    h('div', { class: 'row' }, h('span', { class: 'agent' }, s.agent), att),
    h('div', { class: 'project' }, s.project || '(unknown project)'),
    h('div', { class: 'task' }, s.attention?.reason || s.currentTask || s.lastAction || '—'),
    h(
      'div',
      { class: 'meta' },
      `last ${ago(s.lastActivityAt)} ago · ${duration(s)} · ${s.eventCount} ev`,
    ),
  );
  el.addEventListener('click', () => select(s.key));
  return el;
}

function render() {
  const sessions = [...state.sessions.values()].sort((a, b) =>
    b.lastActivityAt.localeCompare(a.lastActivityAt),
  );
  const queue = sessions
    .filter((s) => s.attention)
    .sort(
      (a, b) =>
        ATTENTION_ORDER[/** @type {NonNullable<Session['attention']>} */ (a.attention).kind] -
        ATTENTION_ORDER[/** @type {NonNullable<Session['attention']>} */ (b.attention).kind],
    );
  const active = sessions.filter((s) => !s.endedAt);
  const agents = new Set(active.map((s) => s.agent));

  $('stats').replaceChildren(
    ...[
      [agents.size, 'agents'],
      [active.length, 'active'],
      [queue.length, 'attention'],
      [sessions.filter((s) => s.status === 'completed').length, 'completed'],
    ].map(([n, label]) => h('span', { class: 'stat' }, h('b', {}, String(n)), String(label))),
  );
  $('attention-count').textContent = queue.length ? String(queue.length) : '';
  $('attention').replaceChildren(
    ...(queue.length ? queue.map(card) : [h('div', { class: 'empty' }, 'Nothing needs you.')]),
  );
  $('sessions').replaceChildren(
    ...(sessions.length
      ? sessions.map(card)
      : [
          h('div', { class: 'empty' }, 'No sessions yet. Run `pnpm hooks:install` or `pnpm demo`.'),
        ]),
  );
  $('timeline').replaceChildren(
    ...state.events
      .slice()
      .reverse()
      .map((e) =>
        h(
          'li',
          {},
          h(
            'span',
            { class: 't' },
            new Date(e.timestamp).toLocaleTimeString([], { hour12: false }),
          ),
          h(
            'span',
            {},
            h('span', { class: 'type' }, e.eventType),
            ` ${e.project || e.sessionId.slice(0, 8)} `,
            String(e.payload.summary ?? e.payload.text ?? e.payload.message ?? ''),
          ),
        ),
      ),
  );
  renderDetail();
}

async function renderDetail() {
  const box = $('detail');
  const s = state.selected ? state.sessions.get(state.selected) : null;
  if (!s) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const dismiss = s.attention ? h('button', {}, 'Dismiss') : null;
  dismiss?.addEventListener('click', async () => {
    const res = await fetch(`/api/sessions/${encodeURIComponent(s.key)}/dismiss`, {
      method: 'POST',
    });
    if (res.ok) upsert((await res.json()).session);
  });
  const close = h('button', {}, 'Close');
  close.addEventListener('click', () => select(null));
  box.replaceChildren(
    h('div', { class: 'row' }, h('span', { class: 'agent' }, `${s.agent} · ${s.sessionId}`), close),
    h('div', { class: 'project' }, s.project),
    h(
      'div',
      { class: 'meta' },
      `status ${s.status} · started ${new Date(s.startedAt).toLocaleString()}`,
    ),
    h('div', { class: 'task' }, `Task: ${s.currentTask ?? '—'}`),
    h('div', { class: 'task' }, `Last: ${s.lastAction ?? '—'}`),
    s.attention
      ? h('div', { class: 'task' }, `Needs: ${s.attention.kind} — ${s.attention.reason}`)
      : '',
    dismiss ?? '',
  );
}

/** @param {string | null} key */
function select(key) {
  state.selected = key;
  renderDetail();
}

/** @param {Session} s */
function upsert(s) {
  state.sessions.set(s.key, s);
  render();
}

async function resync() {
  const res = await fetch('/api/overview');
  const data = await res.json();
  state.sessions = new Map(data.sessions.map((/** @type {Session} */ s) => [s.key, s]));
  state.events = data.recent;
  render();
}

let backoff = 500;
function connect() {
  const ws = new WebSocket(
    `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`,
  );
  ws.onopen = () => {
    backoff = 500;
    $('conn').textContent = 'live';
    $('conn').classList.add('on');
  };
  ws.onmessage = (msg) => {
    const m = JSON.parse(msg.data);
    if (m.type === 'hello') resync();
    if (m.type === 'event') {
      state.events.push(m.event);
      if (state.events.length > MAX_EVENTS) state.events.shift();
      upsert(m.session);
    }
    if (m.type === 'session') upsert(m.session);
  };
  ws.onclose = () => {
    $('conn').textContent = 'offline';
    $('conn').classList.remove('on');
    setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, 10_000);
  };
}

connect();
setInterval(render, 10_000);
