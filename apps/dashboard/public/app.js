// @ts-check
// VibeOS dashboard — dependency-free ES modules, no build step (ADR-008, ADR-021). The dashboard
// is a trusted confirmation surface (ADR-017): it confirms/cancels pending actions, reviews tasks
// and answers agent questions (ADR-015). Layout: "needs you" + sessions on the left, a tabbed
// pane (activity / tasks / system, or the selected session) on the right, a prompt and status
// line at the bottom.
import { ATTENTION, STATUS, $, ago, btn, fill, get, h, post, rule, span } from './dom.js';
import {
  activityPane,
  detailPane,
  loadSessionEvents,
  systemPane,
  taskButtons,
  tasksPane,
} from './panels.js';
import { focusQuestion, handleQuestionKey, left, renderQuestions } from './question.js';
import { NAME, moodLine, moodOf, robotCard, robotIcon } from './robot.js';

/** @typedef {import('../../../packages/core/src/model.ts').Session} Session */
/** @typedef {import('../../../packages/core/src/model.ts').StoredEvent} StoredEvent */
/** @typedef {import('../../../packages/core/src/permissions.ts').PendingAction} PendingAction */
/** @typedef {import('../../../packages/core/src/task.ts').Task} Task */
/** @typedef {import('../../server/src/questions.ts').QuestionView} QuestionView */
/** @typedef {import('../../server/src/permissions.ts').PermissionView} PermissionView */
/** @typedef {'activity' | 'tasks' | 'system'} Tab */
/** @typedef {import('./robot.js').Mood} Mood */

const state = {
  /** @type {Map<string, Session>} */ sessions: new Map(),
  /** @type {StoredEvent[]} */ events: [],
  /** @type {Map<string, PendingAction>} */ actions: new Map(),
  /** @type {Map<string, Task>} */ tasks: new Map(),
  /** @type {QuestionView[]} */ questions: [],
  /** @type {PermissionView[]} */ permissions: [],
  /** @type {any} */ integrations: null,
  /** @type {any} */ system: null,
  /** @type {string | null} */ selected: null,
  /** @type {StoredEvent[] | null} */ detailEvents: null,
  /** @type {Tab} */ tab: 'activity',
  showEnded: false,
  live: false,
  version: '',
  busy: 0, // prompts waiting for /api/voice/converse
  /** @type {{ mood: Mood, text: string, until: number } | null} */ flash: null,
  /** @type {{ text: string, until: number } | null} */ reply: null,
};
const ATTENTION_ORDER = { approval: 1, input: 2, error: 3, review: 4 };
const MAX_EVENTS = 200;
let needsCount = 0;

// --- derived lists --------------------------------------------------------------------------

function sortedSessions() {
  return [...state.sessions.values()].sort((a, b) =>
    b.lastActivityAt.localeCompare(a.lastActivityAt),
  );
}

function attentionQueue() {
  return sortedSessions()
    .filter((s) => s.attention)
    .sort(
      (a, b) =>
        ATTENTION_ORDER[/** @type {NonNullable<Session['attention']>} */ (a.attention).kind] -
        ATTENTION_ORDER[/** @type {NonNullable<Session['attention']>} */ (b.attention).kind],
    );
}

function pendingActions() {
  const now = Date.now();
  return [...state.actions.values()]
    .filter((a) => a.status === 'pending' && Date.parse(a.expiresAt) > now)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

function openTasks() {
  return [...state.tasks.values()]
    .filter((t) => t.approvalStatus !== 'rejected' && t.executionStatus !== 'done')
    .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
}

/** @param {string} key */
const questionFor = (key) => state.questions.find((q) => q.sessionKey === key)?.id ?? null;

// --- left column ------------------------------------------------------------------------------

/** @param {Session} s */
function attentionLine(s) {
  const a = /** @type {NonNullable<Session['attention']>} */ (s.attention);
  const [glyph, color] = ATTENTION[a.kind] ?? ['!', 'c-yellow'];
  const qid = questionFor(s.key);
  return h(
    'div',
    {
      class: `line needs-line${state.selected === s.key ? ' sel' : ''}`,
      onclick: () => select(s.key),
    },
    h('span', { class: color }, glyph),
    h('span', { class: `kind ${color}` }, a.kind),
    h('span', { class: 'proj' }, s.project || '?'),
    h('span', { class: 'msg' }, a.reason || s.currentTask || ''),
    h('span', { class: 'age c-dim' }, ago(a.since)),
    h(
      'span',
      { class: 'actions' },
      qid ? btn('answer', () => focusQuestion(qid), { kind: 'primary' }) : null,
      btn('dismiss', () => dismiss(s.key), { kind: 'quiet' }),
    ),
  );
}

/** @param {PendingAction} a */
function actionLine(a) {
  return h(
    'div',
    { class: 'line needs-line' },
    h('span', { class: 'c-yellow' }, '◆'),
    h('span', { class: 'kind c-yellow' }, 'confirm'),
    h('span', { class: 'proj c-dim' }, `by ${a.requestedBy}`),
    h('span', { class: 'msg' }, a.preview, h('span', { class: 'c-dim' }, `  ${a.capability}`)),
    h(
      'span',
      { class: 'age c-dim', 'data-until': a.expiresAt },
      span(Date.parse(a.expiresAt) - Date.now()),
    ),
    h(
      'span',
      { class: 'actions' },
      btn('confirm', () => decide(a, 'confirm'), { kind: 'primary' }),
      btn('cancel', () => decide(a, 'cancel'), { kind: 'quiet' }),
    ),
  );
}

/**
 * A held Claude permission prompt (ADR-040): the full call as the server shows it, then Allow or
 * Deny. Each click sends that one decision; the terminal dialog stays usable meanwhile.
 * @param {PermissionView} p
 */
function permissionLine(p) {
  return h(
    'div',
    {},
    h(
      'div',
      { class: 'line needs-line' },
      h('span', { class: 'c-yellow' }, '!'),
      h('span', { class: 'kind c-yellow' }, 'approve'),
      h('span', { class: 'proj c-dim' }, p.project),
      h('span', { class: 'msg' }, p.tool),
      h('span', { class: 'age c-dim' }, span(p.expiresInS * 1000)),
      h(
        'span',
        { class: 'actions' },
        p.complete
          ? btn('allow', () => decidePermission(p, 'allow'), { kind: 'primary' })
          : h('span', { class: 'c-dim' }, 'allow in terminal'),
        btn('deny', () => decidePermission(p, 'deny'), { kind: 'quiet' }),
      ),
    ),
    h('div', { class: 'qtext permission-call' }, p.detail),
  );
}

/** @param {PermissionView} p @param {'allow' | 'deny'} behavior */
async function decidePermission(p, behavior) {
  const r = await post(`/api/permissions/${p.id}/decide`, { behavior });
  if (!r.ok) say(`${behavior} failed: ${r.data?.error ?? r.status}`);
  else say(`${behavior === 'allow' ? 'Allowed' : 'Denied'}: ${p.preview}`);
}

/** @param {Task} t */
function taskLine(t) {
  return h(
    'div',
    { class: 'line needs-line' },
    h('span', { class: t.priority === 'high' ? 'c-red' : 'c-accent' }, '▲'),
    h('span', { class: 'kind c-accent' }, 'task'),
    h('span', { class: 'proj c-dim' }, t.source.integration),
    h('span', { class: 'msg' }, t.title),
    h('span', { class: 'age c-dim' }, ago(t.createdAt)),
    h('span', { class: 'actions' }, taskButtons(t, loadWork)),
  );
}

/** @param {Session} s */
function sessionLine(s) {
  const [glyph, color] = s.attention
    ? (ATTENTION[s.attention.kind] ?? ['!', 'c-yellow'])
    : (STATUS[s.status] ?? ['·', 'c-dim']);
  const sel = state.selected === s.key;
  return h(
    'div',
    {
      class: `line session${sel ? ' sel' : ''}${s.endedAt ? ' ended' : ''}`,
      onclick: () => select(sel ? null : s.key),
    },
    h('span', { class: 'cur' }, sel ? '❯' : ' '),
    h('span', { class: `${color}${s.status === 'working' ? ' pulse' : ''}` }, glyph),
    h('span', { class: 'agent c-dim' }, s.agent),
    h('span', { class: 'proj' }, s.project || '?'),
    h(
      'span',
      { class: `st ${color}` },
      s.attention
        ? s.attention.kind
        : s.status.replace('waiting_for_', 'needs ').replaceAll('_', ' '),
    ),
    h('span', { class: 'msg c-dim' }, s.currentTask || s.lastAction || ''),
    h('span', { class: 'age c-dim' }, ago(s.lastActivityAt)),
  );
}

function renderLeft() {
  const queue = attentionQueue();
  const actions = pendingActions();
  const proposed = openTasks().filter((t) => t.approvalStatus === 'proposed');
  // Sessions whose question box is shown above don't get a second "input" line.
  const asked = new Set(state.questions.map((q) => q.sessionKey));
  // A held permission prompt replaces its session's "approval" line.
  const held = new Set(state.permissions.map((p) => p.sessionKey));
  const att = queue.filter(
    (s) =>
      !(asked.has(s.key) && s.attention?.kind === 'input') &&
      !(held.has(s.key) && s.attention?.kind === 'approval'),
  );
  const count =
    state.questions.length +
    state.permissions.length +
    actions.length +
    att.length +
    proposed.length;
  needsCount = count;
  document.title = count ? `(${count}) VibeOS` : 'VibeOS';

  $('needs-rule').replaceChildren(rule('needs you', count || ''));
  fill($('needs'), [
    ...state.permissions.map(permissionLine),
    ...actions.map(actionLine),
    ...att.map(attentionLine),
    ...proposed.map(taskLine),
    ...(count
      ? []
      : [
          h('div', { class: 'empty' }, h('span', { class: 'c-green' }, '✓ '), 'Nothing needs you.'),
        ]),
  ]);

  const all = sortedSessions();
  const live = all.filter((s) => !s.endedAt);
  const ended = all.filter((s) => s.endedAt);
  $('sessions-rule').replaceChildren(rule('sessions', live.length || ''));
  fill($('sessions'), [
    ...live.map(sessionLine),
    ...(all.length
      ? []
      : [
          h(
            'div',
            { class: 'empty' },
            'No sessions yet. Run ',
            h('code', {}, 'pnpm hooks:install'),
            ' or ',
            h('code', {}, 'pnpm demo'),
            '.',
          ),
        ]),
    ...(ended.length
      ? [
          h(
            'div',
            {
              class: 'line fold c-dim',
              onclick: () => ((state.showEnded = !state.showEnded), renderLeft()),
            },
            `${state.showEnded ? '▾' : '▸'} ${ended.length} ended`,
          ),
          ...(state.showEnded ? ended.map(sessionLine) : []),
        ]
      : []),
  ]);
}

// --- right pane ------------------------------------------------------------------------------

function renderPane() {
  const s = state.selected ? state.sessions.get(state.selected) : undefined;
  for (const b of $('tabs').querySelectorAll('button'))
    b.classList.toggle('on', !s && b.getAttribute('data-tab') === state.tab);
  const pane = $('pane');
  if (s) {
    fill(pane, [
      ...detailPane(s, state.detailEvents, questionFor(s.key), {
        close: () => select(null),
        dismiss,
        answer: focusQuestion,
        openTerminal,
      }),
    ]);
  } else if (state.tab === 'tasks') {
    fill(pane, [...tasksPane(openTasks(), state.integrations, { onChange: loadWork, say })]);
  } else if (state.tab === 'system') {
    fill(pane, [...systemPane(state.system, state.live)]);
  } else {
    fill(pane, [...activityPane(state.events)]);
  }
}

/** @param {Tab} tab */
function setTab(tab) {
  state.tab = tab;
  state.selected = null;
  if (tab === 'system') void loadSystem();
  render();
}

// --- status line -------------------------------------------------------------------------------

function renderStatus() {
  const all = [...state.sessions.values()];
  const live = all.filter((s) => !s.endedAt);
  const agents = new Set(live.map((s) => s.agent));
  const waiting = needsCount;
  const failed = all.filter((s) => s.status === 'failed').length;
  /** @param {string} text @param {string} [cls] */
  const part = (text, cls = '') => h('span', { class: cls }, text);
  fill($('status'), [
    part(state.live ? '● live' : '○ offline', state.live ? 'c-green' : 'c-red'),
    part(`${agents.size} agents`),
    part(`${live.length} active`),
    part(`${waiting} need you`, waiting ? 'c-yellow' : 'c-dim'),
    part(`${all.filter((s) => s.status === 'completed').length} done`, 'c-dim'),
    failed ? part(`${failed} failed`, 'c-red') : null,
    h('span', { class: 'grow' }),
    h('button', { type: 'button', class: 'link', onclick: toggleHelp }, '? shortcuts'),
  ]);
}

// --- robot -------------------------------------------------------------------------------------

const buddy = robotCard({ onPoke: () => $('prompt-text').focus() });
$('buddy').replaceChildren(buddy.el);
/** @type {Mood | null} */
let iconMood = null;

function renderRobot() {
  const now = Date.now();
  if (state.flash && state.flash.until < now) state.flash = null;
  if (state.reply && state.reply.until < now) state.reply = null;
  const s = {
    live: state.live,
    busy: state.busy > 0,
    flash: state.flash?.mood ?? null,
    sessions: [...state.sessions.values()],
    questions: state.questions.length,
    actions: pendingActions().length,
  };
  const mood = moodOf(s);
  // A fresh prompt reply stays in the bubble unless something more urgent comes up.
  const urgent = mood === 'alert' || mood === 'asking' || mood === 'offline';
  const text =
    state.flash && mood === state.flash.mood
      ? state.flash.text
      : state.reply && !urgent && !s.busy
        ? state.reply.text
        : moodLine(mood, s);
  buddy.set(mood, text);
  if (mood !== iconMood) {
    iconMood = mood;
    $('logo').replaceChildren(robotIcon(mood, 20, `${NAME} · ${mood}`));
    $('prompt-robot').replaceChildren(robotIcon(mood, 20, `ask ${NAME}`));
  }
}

/** Short reaction, e.g. happy after an answer was sent. @param {Mood} mood @param {string} text */
function react(mood, text, ms = 4000) {
  state.flash = { mood, text, until: Date.now() + ms };
  renderRobot();
  setTimeout(renderRobot, ms + 50);
}
document.addEventListener('vibeos:answered', () =>
  react('happy', 'Answer sent. The agent continues.'),
);

function render() {
  renderLeft();
  renderPane();
  renderStatus();
  renderRobot();
}

// --- actions -----------------------------------------------------------------------------------

/** @param {string} text */
function say(text) {
  $('reply').replaceChildren(h('span', { class: 'c-accent' }, '⏺ '), text);
}

/** @param {string} key */
async function dismiss(key) {
  const r = await post(`/api/sessions/${encodeURIComponent(key)}/dismiss`);
  if (r.ok) upsert(r.data.session);
}

/** Propose opening the session in a terminal; it runs after confirm (ADR-023). @param {Session} s */
async function openTerminal(s) {
  const r = await post(
    `/api/agents/${encodeURIComponent(s.agent)}/sessions/${encodeURIComponent(s.sessionId)}/terminal`,
  );
  if (!r.ok || !r.data?.id) return say(`open in terminal: ${r.data?.error ?? r.status}`);
  state.actions.set(r.data.id, r.data);
  say(`${r.data.preview}: confirm it under "needs you"`);
  render();
}

/** @param {PendingAction} a @param {'confirm' | 'cancel'} decision */
async function decide(a, decision) {
  const r = await post(`/api/actions/${a.id}/${decision}`);
  if (r.data?.id) state.actions.set(a.id, r.data);
  if (!r.ok) say(`${decision} failed: ${r.data?.error ?? r.status}`);
  else if (decision === 'confirm')
    say(`${a.preview}: ${r.data.status}${r.data.error ? ` (${r.data.error})` : ''}`);
  if (r.ok && decision === 'confirm')
    react(r.data?.status === 'failed' ? 'sad' : 'happy', `${a.preview}: ${r.data?.status}`);
  render();
}

/** @param {string | null} key */
function select(key) {
  state.selected = key;
  state.detailEvents = null;
  render();
  if (key)
    loadSessionEvents(key)
      .then((events) => {
        if (state.selected !== key) return;
        state.detailEvents = events;
        renderPane();
      })
      .catch(() => {
        state.detailEvents = [];
        renderPane();
      });
}

/** @param {Session} s */
function upsert(s) {
  state.sessions.set(s.key, s);
  render();
}

/** @param {QuestionView[]} questions */
function setQuestions(questions) {
  state.questions = questions;
  renderQuestions($('questions'), questions);
  render();
}

async function loadWork() {
  const [actions, tasks, integrations] = await Promise.all(
    ['/api/actions', '/api/tasks', '/api/integrations'].map((u) => get(u).catch(() => null)),
  );
  if (actions) state.actions = new Map(actions.map((/** @type {PendingAction} */ a) => [a.id, a]));
  if (tasks) state.tasks = new Map(tasks.map((/** @type {Task} */ t) => [t.id, t]));
  state.integrations = integrations;
  render();
}

async function loadSystem() {
  state.system = await get('/api/system').catch(() => null);
  if (state.tab === 'system' && !state.selected) renderPane();
}

async function resync() {
  const data = await get('/api/overview');
  state.sessions = new Map(data.sessions.map((/** @type {Session} */ s) => [s.key, s]));
  state.events = data.recent;
  render();
  await loadWork();
  setQuestions(await get('/api/questions').catch(() => []));
  state.permissions = await get('/api/permissions').catch(() => []);
  render();
  if (state.selected) select(state.selected);
}

// --- prompt, keyboard, help --------------------------------------------------------------------

$('prompt').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const input = /** @type {HTMLInputElement} */ ($('prompt-text'));
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  say('…');
  state.busy++;
  renderRobot();
  const r = await post('/api/voice/converse', { text });
  state.busy--;
  const answer = r.data?.speech ?? r.data?.error ?? 'No answer.';
  say(answer);
  state.reply = { text: answer, until: Date.now() + 30_000 };
  renderRobot();
  await loadWork();
});

function toggleHelp() {
  $('help').hidden = !$('help').hidden;
}
$('help').addEventListener('click', toggleHelp);

for (const b of $('tabs').querySelectorAll('button'))
  b.addEventListener('click', () => setTab(/** @type {Tab} */ (b.getAttribute('data-tab'))));

/** Move the session selection with j/k. @param {number} delta */
function stepSession(delta) {
  const list = sortedSessions().filter((s) => state.showEnded || !s.endedAt);
  if (!list.length) return;
  const i = list.findIndex((s) => s.key === state.selected);
  const next =
    list[i < 0 ? (delta > 0 ? 0 : list.length - 1) : (i + delta + list.length) % list.length];
  if (next) select(next.key);
}

document.addEventListener('keydown', (ev) => {
  const t = /** @type {HTMLElement} */ (ev.target);
  if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA') {
    if (ev.key === 'Escape') t.blur();
    return;
  }
  if (!$('help').hidden) {
    if (ev.key === 'Escape' || ev.key === '?') toggleHelp();
    return;
  }
  if (ev.key === 'Escape' && state.selected) return select(null);
  if (handleQuestionKey(ev)) return ev.preventDefault();
  if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
  /** @type {Record<string, () => void>} */
  const keys = {
    '?': toggleHelp,
    '/': () => $('prompt-text').focus(),
    j: () => stepSession(1),
    k: () => stepSession(-1),
    a: () => setTab('activity'),
    t: () => setTab('tasks'),
    s: () => setTab('system'),
  };
  const fn = keys[ev.key];
  if (fn) {
    ev.preventDefault();
    fn();
  }
});

// --- live updates ------------------------------------------------------------------------------

let backoff = 500;
function connect() {
  const ws = new WebSocket(
    `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`,
  );
  ws.onopen = () => {
    backoff = 500;
    state.live = true;
    renderStatus();
    renderRobot();
  };
  ws.onmessage = (msg) => {
    const m = JSON.parse(msg.data);
    if (m.type === 'hello') {
      state.version = m.version;
      $('version').textContent = `v${m.version}`;
      void resync();
    }
    if (m.type === 'event') {
      state.events.push(m.event);
      if (state.events.length > MAX_EVENTS) state.events.shift();
      if (state.selected === m.session.key) state.detailEvents?.push(m.event);
      upsert(m.session);
    }
    if (m.type === 'session') upsert(m.session);
    if (m.type === 'action') {
      state.actions.set(m.action.id, m.action);
      render();
    }
    if (m.type === 'task') {
      state.tasks.set(m.task.id, m.task);
      render();
    }
    if (m.type === 'questions') setQuestions(m.questions);
    if (m.type === 'permissions') {
      state.permissions = m.permissions;
      render();
    }
  };
  ws.onclose = () => {
    state.live = false;
    renderStatus();
    renderRobot();
    setTimeout(connect, backoff);
    backoff = Math.min(backoff * 2, 10_000);
  };
}

$('host').textContent = location.host;
connect();
// Countdowns every second; ages and expiry every 10 s.
setInterval(() => {
  for (const el of document.querySelectorAll('[data-deadline]'))
    el.textContent = left(Number(el.getAttribute('data-deadline')));
  for (const el of document.querySelectorAll('[data-until]'))
    el.textContent = span(Date.parse(String(el.getAttribute('data-until'))) - Date.now());
}, 1000);
setInterval(() => {
  render();
  if (state.tab === 'system') void loadSystem();
}, 10_000);
