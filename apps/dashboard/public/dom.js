// @ts-check
// DOM and fetch helpers shared by the dashboard modules. Text is always set as text, never HTML.

/** @typedef {string | number | boolean | null | undefined | ((ev: any) => void)} AttrValue */
/** @typedef {Node | string | null | undefined | false} Child */

/**
 * Tiny DOM builder. `on*` attributes that are functions become event listeners; `false`, `null`
 * and `undefined` attributes are skipped; children are nodes or text.
 * @param {string} tag @param {Record<string, AttrValue>} [attrs] @param {(Child | Child[])[]} children
 * @returns {HTMLElement}
 */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v === null || v === undefined) continue;
    if (typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c);
  return el;
}

/** Replace an element's children, skipping empty entries. @param {Element} el @param {Child[]} children */
export function fill(el, children) {
  el.replaceChildren(
    .../** @type {(Node | string)[]} */ (
      children.filter((c) => c !== null && c !== undefined && c !== false)
    ),
  );
}

/** @param {string} id */
export const $ = (id) => /** @type {HTMLElement} */ (document.getElementById(id));

/** Compact age: 12s, 4m, 2h5m. @param {number} ms */
export function span(ms) {
  const s = Math.max(0, Math.round(ms / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  return `${Math.floor(s / 3600)}h${Math.floor((s % 3600) / 60)}m`;
}

/** @param {string} iso */
export const ago = (iso) => span(Date.now() - Date.parse(iso));

/** @param {string} iso */
export const clock = (iso) => new Date(iso).toLocaleTimeString([], { hour12: false });

/** @param {string} url @param {unknown} [body] */
export async function post(url, body) {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: body === undefined ? {} : { 'content-type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    return { ok: res.ok, status: res.status, data: await res.json().catch(() => null) };
  } catch {
    return { ok: false, status: 0, data: { error: 'server unreachable' } };
  }
}

/** @param {string} url */
export async function get(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

/**
 * Terminal-style button. `key` is shown as a hint, e.g. `[y] confirm`.
 * @param {string} label @param {() => unknown} onClick
 * @param {{ key?: string, kind?: 'primary' | 'danger' | 'quiet', title?: string }} [opts]
 */
export function btn(label, onClick, opts = {}) {
  return h(
    'button',
    {
      type: 'button',
      class: `btn${opts.kind ? ` ${opts.kind}` : ''}`,
      title: opts.title,
      onclick: (/** @type {Event} */ ev) => {
        ev.stopPropagation();
        void onClick();
      },
    },
    opts.key ? h('span', { class: 'key' }, opts.key) : null,
    label,
  );
}

/** Section rule: `── title (n) ─────`. @param {string} title @param {number | string} [count] */
export function rule(title, count) {
  return h(
    'div',
    { class: 'rule' },
    h('span', {}, title),
    count !== undefined && count !== '' ? h('span', { class: 'count' }, String(count)) : null,
  );
}

/** Session status → glyph and color class, shared by lists and detail. */
export const STATUS = /** @type {Record<string, [string, string]>} */ ({
  starting: ['◌', 'c-blue'],
  working: ['●', 'c-blue'],
  waiting_for_input: ['?', 'c-yellow'],
  waiting_for_approval: ['◆', 'c-yellow'],
  completed: ['✓', 'c-green'],
  failed: ['✗', 'c-red'],
  interrupted: ['■', 'c-dim'],
  idle: ['○', 'c-dim'],
  unknown: ['·', 'c-dim'],
});

/** Attention kind → glyph and color class. */
export const ATTENTION = /** @type {Record<string, [string, string]>} */ ({
  approval: ['◆', 'c-yellow'],
  input: ['?', 'c-yellow'],
  error: ['✗', 'c-red'],
  review: ['✓', 'c-green'],
});
