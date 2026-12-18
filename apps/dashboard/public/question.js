// @ts-check
// Agent question picker (ADR-015), styled like the Claude Code AskUserQuestion dialog: one tab
// per question plus a Submit step, a ❯ cursor over numbered options, and an optional free-text
// row. Keyboard: 1-9 pick, ↑/↓ move, ←/→ or Tab switch question, Space toggles (multi-select),
// Enter selects / sends, Esc twice gives the question back to the terminal. Everything is also
// clickable. Nothing is sent without an explicit Send (Enter or click on the Submit step).
import { btn, h, post, span } from './dom.js';
import { robotIcon } from './robot.js';

/** @typedef {import('../../server/src/questions.ts').QuestionView} QuestionView */
/** @typedef {{ option: number | null, options: Set<number>, text: string }} Draft */
/**
 * @typedef {{ view: QuestionView, deadline: number, step: number, cursor: number,
 *   drafts: Draft[], escArmed: boolean, status: string, busy: boolean, done: boolean }} UiState
 */

/** @type {Map<string, UiState>} */
const ui = new Map();
/** Question set that receives keyboard input (the first one unless the user clicked another). */
let activeId = /** @type {string | null} */ (null);
/** @type {HTMLElement | null} */
let root = null;

/** @param {QuestionView} view @returns {UiState} */
function initial(view) {
  return {
    view,
    deadline: Date.now() + view.expiresInS * 1000,
    step: 0,
    cursor: 0,
    drafts: view.questions.map(() => ({ option: null, options: new Set(), text: '' })),
    escArmed: false,
    status: '',
    busy: false,
    done: false,
  };
}

/** Rows of the current step: option indices, then 'other' (free text) for questions. */
function rows(/** @type {UiState} */ s) {
  if (s.step >= s.view.questions.length) return ['send', 'terminal'];
  const q = s.view.questions[s.step];
  if (!q) return [];
  /** @type {(number | string)[]} */
  const r = q.options.map((_, i) => i);
  if (q.allowOther) r.push('other');
  return r;
}

/** @param {Draft} d */
const answered = (d) => d.text.trim() !== '' || d.option !== null || d.options.size > 0;

/**
 * The submitted answer for question `qi`, or null when unanswered.
 * @param {UiState} s @param {number} qi
 * @returns {{ text: string } | { options: number[] } | { option: number } | null}
 */
function answerOf(s, qi) {
  const d = /** @type {Draft} */ (s.drafts[qi]);
  const q = s.view.questions[qi];
  const text = d.text.trim();
  if (text) return { text };
  if (q?.multiSelect) return d.options.size ? { options: [...d.options].sort() } : null;
  return d.option === null ? null : { option: d.option };
}

/** Short label for an answer on the Submit step. @param {UiState} s @param {number} qi */
function answerLabel(s, qi) {
  const a = answerOf(s, qi);
  const opts = s.view.questions[qi]?.options ?? [];
  if (!a) return '—';
  if ('text' in a) return `“${a.text}”`;
  if ('options' in a) return a.options.map((i) => opts[i]?.label ?? '?').join(', ');
  return opts[a.option]?.label ?? '?';
}

/** @param {UiState} s @param {number} step */
function goTo(s, step) {
  s.step = Math.max(0, Math.min(step, s.view.questions.length));
  s.cursor = 0;
  s.escArmed = false;
}

/** Choose row `r` of the current step. @param {UiState} s @param {number | string} r */
function choose(s, r) {
  s.escArmed = false;
  if (r === 'send') return void send(s);
  if (r === 'terminal') return void release(s);
  const q = s.view.questions[s.step];
  const d = s.drafts[s.step];
  if (!q || !d) return;
  if (r === 'other') {
    s.cursor = rows(s).indexOf('other');
    rerender(s, true);
    return;
  }
  const i = /** @type {number} */ (r);
  if (q.multiSelect) {
    if (d.options.has(i)) d.options.delete(i);
    else d.options.add(i);
    d.text = '';
    s.cursor = rows(s).indexOf(i);
  } else {
    d.option = i;
    d.text = '';
    goTo(s, s.step + 1);
  }
  rerender(s);
}

/** @param {UiState} s */
async function send(s) {
  const answers = s.view.questions.map((_, qi) => answerOf(s, qi));
  const missing = answers.findIndex((a) => a === null);
  if (missing >= 0) {
    s.status = `Answer “${s.view.questions[missing]?.header || `question ${missing + 1}`}” first.`;
    goTo(s, missing);
    return rerender(s);
  }
  s.busy = true;
  s.status = 'Sending…';
  rerender(s);
  const r = await post(`/api/questions/${encodeURIComponent(s.view.id)}/answer`, {
    answers,
    source: 'dashboard',
  });
  s.busy = false;
  s.done = r.ok;
  s.status = r.ok
    ? r.data?.duplicate
      ? 'Already sent.'
      : 'Sent. Claude continues.'
    : `Not sent: ${r.data?.error ?? `HTTP ${r.status}`}`;
  rerender(s);
  // The robot reacts (app.js listens); nothing else depends on this event.
  if (r.ok) document.dispatchEvent(new CustomEvent('vibeos:answered'));
}

/** @param {UiState} s */
async function release(s) {
  s.busy = true;
  rerender(s);
  const r = await post(`/api/questions/${encodeURIComponent(s.view.id)}/release`);
  s.busy = false;
  s.done = r.ok;
  s.escArmed = false;
  s.status = r.ok ? 'Released: answer it in the terminal.' : `Failed: ${r.data?.error ?? r.status}`;
  rerender(s);
}

/** @param {UiState} s @param {boolean} [focusText] */
function rerender(s, focusText = false) {
  const old = root?.querySelector(`[data-qid="${CSS.escape(s.view.id)}"]`);
  if (!old) return;
  const hadFocus =
    old.contains(document.activeElement) && document.activeElement?.tagName === 'INPUT';
  const next = box(s);
  old.replaceWith(next);
  if (focusText || (hadFocus && rows(s)[s.cursor] === 'other')) {
    const input = /** @type {HTMLInputElement | null} */ (next.querySelector('input.other'));
    input?.focus();
    input?.setSelectionRange(input.value.length, input.value.length);
  }
}

/** @param {UiState} s */
function box(s) {
  const { view } = s;
  const n = view.questions.length;
  const onReview = s.step >= n;
  const q = view.questions[s.step];
  const d = s.drafts[s.step];
  const r = rows(s);
  const activate = () => {
    activeId = view.id;
    for (const el of root?.querySelectorAll('.qbox') ?? [])
      el.classList.toggle('active', el.getAttribute('data-qid') === view.id);
  };

  const tabs = h(
    'div',
    { class: 'tabs' },
    ...view.questions.map((qq, qi) =>
      h(
        'button',
        {
          type: 'button',
          class: `tab${qi === s.step ? ' on' : ''}`,
          onclick: () => (goTo(s, qi), rerender(s)),
        },
        `${answered(/** @type {Draft} */ (s.drafts[qi])) ? '☒' : '☐'} ${qq.header || `Q${qi + 1}`}`,
      ),
    ),
    h(
      'button',
      {
        type: 'button',
        class: `tab${onReview ? ' on' : ''}`,
        onclick: () => (goTo(s, n), rerender(s)),
      },
      '✔ Submit',
    ),
  );

  /** @param {number | string} row @param {number} ri */
  const line = (row, ri) => {
    const sel = ri === s.cursor;
    const num = h('span', { class: 'num' }, `${ri + 1}.`);
    const cursor = h('span', { class: 'cur' }, sel ? '❯' : ' ');
    if (row === 'send' || row === 'terminal') {
      return h(
        'div',
        {
          class: `opt${sel ? ' sel' : ''}`,
          onclick: () => ((s.cursor = ri), choose(s, row)),
        },
        cursor,
        num,
        h('span', { class: 'label' }, row === 'send' ? 'Send answers' : 'Answer in terminal'),
      );
    }
    if (row === 'other') {
      const input = h('input', {
        class: 'other',
        type: 'text',
        maxlength: 500,
        placeholder: 'Type something…',
        value: d?.text ?? '',
        onfocus: () => ((s.cursor = ri), activate(), syncCursor()),
        oninput: (/** @type {InputEvent} */ ev) => {
          if (!d) return;
          d.text = /** @type {HTMLInputElement} */ (ev.target).value;
          if (d.text.trim() && q && !q.multiSelect) d.option = null;
        },
        onkeydown: (/** @type {KeyboardEvent} */ ev) => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            if (d?.text.trim()) {
              d.options.clear();
              goTo(s, s.step + 1);
              rerender(s);
            }
          } else if (ev.key === 'Escape' || ev.key === 'ArrowUp') {
            ev.preventDefault();
            /** @type {HTMLInputElement} */ (ev.target).blur();
            if (ev.key === 'ArrowUp') {
              s.cursor = Math.max(0, ri - 1);
              syncCursor();
            }
          }
          ev.stopPropagation();
        },
      });
      return h('div', { class: `opt${sel ? ' sel' : ''}` }, cursor, num, input);
    }
    const o = /** @type {QuestionView['questions'][number]} */ (q).options[
      /** @type {number} */ (row)
    ];
    const picked = q?.multiSelect
      ? d?.options.has(/** @type {number} */ (row))
      : d?.option === row && !d?.text.trim();
    return h(
      'div',
      {
        class: `opt${sel ? ' sel' : ''}${picked ? ' picked' : ''}`,
        onclick: () => ((s.cursor = ri), activate(), choose(s, row)),
      },
      cursor,
      num,
      q?.multiSelect ? h('span', { class: 'check' }, picked ? '[✔]' : '[ ]') : null,
      h('span', { class: 'label' }, o?.label ?? '?'),
      o?.description ? h('span', { class: 'desc' }, o.description) : null,
      !q?.multiSelect && picked ? h('span', { class: 'c-green' }, '✔') : null,
    );
  };
  // Moves the ❯ without rebuilding (keeps the text input focused while typing).
  const syncCursor = () => {
    const el = root?.querySelector(`[data-qid="${CSS.escape(view.id)}"]`);
    el?.querySelectorAll('.opt').forEach((o, i) => {
      o.classList.toggle('sel', i === s.cursor);
      const c = o.querySelector('.cur');
      if (c) c.textContent = i === s.cursor ? '❯' : ' ';
    });
  };

  const body = onReview
    ? [
        h('div', { class: 'qtext' }, 'Review your answers'),
        h(
          'div',
          { class: 'review' },
          ...view.questions.map((qq, qi) =>
            h(
              'div',
              {},
              h('span', { class: 'c-dim' }, '● '),
              h('span', { class: 'c-dim' }, `${qq.header || qq.question} → `),
              h('span', {}, answerLabel(s, qi)),
            ),
          ),
        ),
        h('div', { class: 'c-dim' }, `Send to ${view.agent} in ${view.project || '?'}?`),
      ]
    : [
        h('div', { class: 'qtext' }, q?.question ?? ''),
        q?.multiSelect
          ? h('div', { class: 'c-dim' }, 'Choose any · space toggles · enter next')
          : null,
      ];

  const hints = onReview
    ? '⏎ send · ↑↓ move · ← back · esc esc terminal'
    : q?.multiSelect
      ? '1-9 toggle · ⏎ next · ←→ question · esc esc terminal'
      : '1-9 pick · ↑↓ move · ⏎ select · ←→ question · esc esc terminal';

  return h(
    'div',
    {
      class: `qbox${activeId === view.id ? ' active' : ''}${s.done ? ' done' : ''}`,
      'data-qid': view.id,
      onclick: activate,
    },
    h(
      'div',
      { class: 'qhead' },
      robotIcon('asking', 18, 'an agent asks'),
      h('span', {}, `${view.agent} · ${view.project || '?'}`),
      h('span', { class: 'grow' }),
      h('span', { class: 'c-dim', 'data-deadline': s.deadline }, left(s.deadline)),
    ),
    n > 1 || onReview ? tabs : null,
    ...body,
    h('div', { class: 'opts' }, ...r.map(line)),
    h(
      'div',
      { class: 'qfoot' },
      h(
        'span',
        { class: 'c-dim hint' },
        s.escArmed ? 'Press Esc again to answer in the terminal' : hints,
      ),
      h('span', { class: 'grow' }),
      onReview
        ? btn('send', () => send(s), { kind: 'primary', key: '⏎' })
        : btn('next', () => (goTo(s, s.step + 1), rerender(s)), { key: '→' }),
      btn('answer in terminal', () => release(s), { kind: 'quiet', key: 'esc' }),
    ),
    s.status ? h('div', { class: s.done ? 'c-green' : 'c-yellow' }, s.status) : null,
  );
}

/** @param {number} deadline */
export function left(deadline) {
  const ms = deadline - Date.now();
  return ms > 0 ? `${span(ms)} left, then terminal` : 'expired';
}

/**
 * Render the pending question sets. Keeps per-set progress across live updates.
 * @param {HTMLElement} container @param {QuestionView[]} list
 */
export function renderQuestions(container, list) {
  root = container;
  const ids = new Set(list.map((v) => v.id));
  for (const id of ui.keys()) if (!ids.has(id)) ui.delete(id);
  for (const v of list) if (!ui.has(v.id)) ui.set(v.id, initial(v));
  if (!activeId || !ids.has(activeId)) activeId = list[0]?.id ?? null;
  container.replaceChildren(...list.map((v) => box(/** @type {UiState} */ (ui.get(v.id)))));
}

/** Make a question set the keyboard target and scroll it into view. @param {string} id */
export function focusQuestion(id) {
  if (!ui.has(id)) return;
  activeId = id;
  const el = root?.querySelector(`[data-qid="${CSS.escape(id)}"]`);
  root?.querySelectorAll('.qbox').forEach((b) => b.classList.toggle('active', b === el));
  el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

/**
 * Global keyboard handler for the active question. Returns true when the key was used.
 * @param {KeyboardEvent} ev
 */
export function handleQuestionKey(ev) {
  const s = activeId ? ui.get(activeId) : undefined;
  if (!s || s.busy || s.done || ev.metaKey || ev.ctrlKey || ev.altKey) return false;
  const r = rows(s);
  const n = s.view.questions.length;
  const k = ev.key;
  if (k !== 'Escape') s.escArmed = false;
  if (k === 'ArrowDown' || k === 'ArrowUp') {
    s.cursor = (s.cursor + (k === 'ArrowDown' ? 1 : r.length - 1)) % r.length;
    if (r[s.cursor] === 'other') rerender(s, true);
    else rerender(s);
  } else if (k === 'ArrowRight' || (k === 'Tab' && !ev.shiftKey)) {
    if (s.step >= n) return false;
    goTo(s, s.step + 1);
    rerender(s);
  } else if (k === 'ArrowLeft' || (k === 'Tab' && ev.shiftKey)) {
    if (s.step === 0) return false;
    goTo(s, s.step - 1);
    rerender(s);
  } else if (/^[1-9]$/.test(k)) {
    const row = r[Number(k) - 1];
    if (row === undefined) return false;
    s.cursor = Number(k) - 1;
    choose(s, row);
  } else if (k === ' ') {
    const row = r[s.cursor];
    if (row === undefined) return false;
    choose(s, row);
  } else if (k === 'Enter') {
    const row = r[s.cursor];
    const q = s.view.questions[s.step];
    if (q?.multiSelect && typeof row === 'number') {
      goTo(s, s.step + 1);
      rerender(s);
    } else if (row !== undefined) choose(s, row);
  } else if (k === 'Escape') {
    if (s.escArmed) void release(s);
    else {
      s.escArmed = true;
      rerender(s);
    }
  } else return false;
  return true;
}
