// @ts-check
// Renders the data-driven sections of the landing page from site/content/*.js.
// Those files set window.VIBEOS_CONTENT.{release,features,roadmap,news}; they are plain scripts
// (not JSON + fetch) so the page also works when opened from file://. DOM is built with h(),
// never innerHTML, like the dashboard.

/**
 * @typedef {'works' | 'partial' | 'unverified' | 'hardware'} FeatureStatus
 * @typedef {{ title: string, text: string, status: FeatureStatus, note?: string }} Feature
 * @typedef {{ group: string, id: string, items: Feature[] }} FeatureGroup
 * @typedef {'done' | 'progress' | 'built' | 'todo'} MilestoneStatus
 * @typedef {{ id: string, title: string, text: string, status: MilestoneStatus, note?: string }} Milestone
 * @typedef {{ id: string, title: string, text: string }} NextItem
 * @typedef {{ milestones: Milestone[], next: NextItem[] }} Roadmap
 * @typedef {{ label: string, href: string }} Link
 * @typedef {{ date: string, title: string, text: string, link?: Link }} NewsItem
 * @typedef {{ repo: string, version: string, tag: string, date: string, prerelease: boolean,
 *   asset: string, summary: string }} Release
 * @typedef {{ release?: Release, features?: FeatureGroup[], roadmap?: Roadmap,
 *   news?: NewsItem[] }} Content
 */

/** @type {Record<FeatureStatus, string>} */
const FEATURE_LABEL = {
  works: 'works',
  partial: 'partly verified',
  unverified: 'not verified live',
  hardware: 'not yet on hardware',
};

/** @type {Record<MilestoneStatus, string>} */
const MILESTONE_LABEL = {
  done: 'done',
  progress: 'in progress',
  built: 'built',
  todo: 'to do',
};

/**
 * @param {string} tag
 * @param {Record<string, string> | null} [attrs]
 * @param {...(Node | string | null | undefined | false)} children
 * @returns {HTMLElement}
 */
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs ?? {})) el.setAttribute(k, v);
  for (const c of children) {
    if (c === null || c === undefined || c === false) continue;
    el.append(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return el;
}

/**
 * Text with `backticks` → text nodes and <code> elements (the only markup content files use).
 * @param {string} text
 * @returns {(Node | string)[]}
 */
function rich(text) {
  return text.split('`').map((part, i) => (i % 2 ? h('code', null, part) : part));
}

/** @param {string} name */
function target(name) {
  return document.querySelector(`[data-render="${name}"]`);
}

/** @param {string} iso YYYY-MM-DD */
function formatDate(iso) {
  const d = new Date(`${iso}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en', { year: 'numeric', month: 'short', day: 'numeric' });
}

/** @param {FeatureGroup[]} groups */
function renderFeatures(groups) {
  const el = target('features');
  if (!el) return;
  el.replaceChildren(
    ...groups.map((g) =>
      h(
        'section',
        { class: 'feature-group', 'aria-labelledby': `fg-${g.id}` },
        h('h3', { id: `fg-${g.id}` }, g.group),
        h(
          'ul',
          { class: 'feature-list' },
          ...g.items.map((f) =>
            h(
              'li',
              { class: 'card feature' },
              h(
                'div',
                { class: 'feature-head' },
                h('h4', null, f.title),
                h('span', { class: `badge s-${f.status}` }, FEATURE_LABEL[f.status] ?? f.status),
              ),
              h('p', null, ...rich(f.text)),
              f.note ? h('p', { class: 'feature-note' }, ...rich(f.note)) : null,
            ),
          ),
        ),
      ),
    ),
  );
}

/** @param {Roadmap} roadmap */
function renderRoadmap(roadmap) {
  target('milestones')?.replaceChildren(
    ...roadmap.milestones.map((m) =>
      h(
        'li',
        { class: 'milestone' },
        h('span', { class: 'mid' }, m.id),
        h('h4', null, m.title),
        h('span', { class: `badge m-${m.status}` }, MILESTONE_LABEL[m.status] ?? m.status),
        h(
          'p',
          null,
          ...rich(m.text),
          m.note ? h('span', { class: 'm-note' }, ' ', ...rich(m.note)) : null,
        ),
      ),
    ),
  );
  target('next')?.replaceChildren(
    ...roadmap.next.map((n) =>
      h(
        'li',
        null,
        h('span', { class: 'nid' }, n.id),
        h('h4', null, n.title),
        h('p', null, ...rich(n.text)),
      ),
    ),
  );
}

/** @param {NewsItem[]} news */
function renderNews(news) {
  const items = [...news].sort((a, b) => b.date.localeCompare(a.date));
  target('news')?.replaceChildren(
    ...items.map((n) =>
      h(
        'li',
        null,
        h('time', { datetime: n.date }, formatDate(n.date)),
        h('h3', null, n.title),
        h('p', null, ...rich(n.text)),
        n.link ? h('a', { href: n.link.href }, `${n.link.label} →`) : null,
      ),
    ),
  );
}

/** @param {Release} r */
function renderRelease(r) {
  const base = `https://github.com/${r.repo}/releases`;
  const label = `v${r.version}${r.prerelease ? ' pre-release' : ''}`;
  for (const el of document.querySelectorAll('[data-release]')) {
    const kind = el.getAttribute('data-release');
    if (kind === 'pill') el.textContent = label;
    else if (kind === 'link') {
      el.setAttribute('href', `${base}/tag/${r.tag}`);
      el.textContent = `Release v${r.version}`;
    } else if (kind === 'asset') {
      el.setAttribute('href', `${base}/download/${r.tag}/${r.asset}`);
      el.textContent = r.asset;
    } else if (kind === 'summary') el.textContent = r.summary;
    else if (kind === 'footer') el.textContent = `Latest: ${label}, ${formatDate(r.date)}.`;
  }
}

/** Respect reduced motion: no autoplaying turntable. */
function calmVideo() {
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  for (const v of document.querySelectorAll('video[autoplay]')) {
    if (!(v instanceof HTMLVideoElement)) continue;
    v.removeAttribute('autoplay');
    v.pause();
    v.controls = true;
  }
}

/** @param {string} what @param {() => void} fn */
function safely(what, fn) {
  try {
    fn();
  } catch (err) {
    console.error(`VibeOS site: could not render ${what}`, err);
  }
}

/**
 * A content file failed to load or parse: say so instead of leaving a blank section.
 * @param {string} name data-render target
 * @param {string} href where the same information lives in the repo
 */
function missing(name, href) {
  const el = target(name);
  if (!el) return;
  const msg = h(
    'p',
    { class: 'noscript' },
    'This list did not load. ',
    h('a', { href }, 'Read it on GitHub'),
    '.',
  );
  el.replaceChildren(el.tagName === 'DIV' ? msg : h('li', null, msg));
}

const REPO = 'https://github.com/ruskevych/vibeos';

function main() {
  /** @type {Content} */
  const content = /** @type {any} */ (window).VIBEOS_CONTENT ?? {};
  const { release, features, roadmap, news } = content;
  if (release) safely('release', () => renderRelease(release));
  if (features) safely('features', () => renderFeatures(features));
  else missing('features', `${REPO}#features`);
  if (roadmap) safely('roadmap', () => renderRoadmap(roadmap));
  else missing('milestones', `${REPO}/blob/main/docs/ROADMAP.md`);
  if (news) safely('news', () => renderNews(news));
  else missing('news', `${REPO}/releases`);
  calmVideo();
}

main();
