// @ts-check
// The VibeOS robot (VOS-052, ADR-022): a small assistant whose face shows what the agents are
// doing, like a Tamagotchi that holds them. Its mood is derived from dashboard state only
// (sessions, questions, pending actions, WebSocket live/offline, a pending prompt). The art comes
// from assets/robot/ (built by assets/robot/build_robot.py in Blender): head.webp is the head
// with a blank screen, head.json says where the screen and antenna lamp sit in it, and faces.json
// holds the pixel faces shared with the K10. The JSON paths below resolve to the same files in
// the browser (/assets/robot/…, fixed allowlist entries) and in TypeScript (the repo folder).
import FACES from '../../../assets/robot/faces.json' with { type: 'json' };
import HEAD from '../../../assets/robot/head.json' with { type: 'json' };

/** @typedef {keyof typeof FACES.moods} Mood */
/** @typedef {import('../../../packages/core/src/model.ts').Session} Session */

export const NAME = 'vibo';
export const HEAD_IMAGE = '/assets/robot/head.webp';
const SVG = 'http://www.w3.org/2000/svg';

/**
 * Mood from dashboard state, most urgent first. `busy`: a prompt is waiting for its answer.
 * `flash`: a short reaction (e.g. 'happy' right after an answer was sent).
 * @param {{ live: boolean, busy?: boolean, flash?: Mood | null, sessions: Session[],
 *   questions: number, actions: number }} s
 * @returns {Mood}
 */
export function moodOf(s) {
  if (!s.live) return 'offline';
  if (s.busy) return 'thinking';
  if (s.flash) return s.flash;
  const live = s.sessions.filter((x) => !x.endedAt);
  const att = (/** @type {string} */ kind) => live.some((x) => x.attention?.kind === kind);
  if (s.actions > 0 || att('approval')) return 'alert';
  if (s.questions > 0 || att('input')) return 'asking';
  if (att('error')) return 'sad'; // dismissing the error cheers it up
  if (live.some((x) => x.status === 'working' || x.status === 'starting')) return 'thinking';
  if (!live.length) return 'sleepy';
  if (att('review') || live.every((x) => x.status === 'completed')) return 'happy';
  return 'idle';
}

/**
 * What the robot says for a mood, with counts from the same state.
 * @param {Mood} mood
 * @param {{ sessions: Session[], questions: number, actions: number, busy?: boolean }} s
 */
export function moodLine(mood, s) {
  const live = s.sessions.filter((x) => !x.endedAt);
  const n = (/** @type {number} */ k, /** @type {string} */ word) =>
    `${k} ${word}${k === 1 ? '' : 's'}`;
  const working = live.filter((x) => x.status === 'working' || x.status === 'starting').length;
  const failed = live.find((x) => x.attention?.kind === 'error');
  const approvals = live.filter((x) => x.attention?.kind === 'approval').length;
  switch (mood) {
    case 'offline':
      return 'I lost the server. Reconnecting…';
    case 'thinking':
      return s.busy ? 'Let me check…' : `${n(working, 'agent')} at work. I’m watching.`;
    case 'alert':
      return s.actions
        ? `${n(s.actions, 'action')} waiting for your OK.`
        : `${n(approvals, 'agent')} waiting for approval in the terminal.`;
    case 'asking':
      return s.questions
        ? `${n(s.questions, 'question')} for you. Pick an answer below.`
        : 'An agent is waiting for your input.';
    case 'sad':
      return `A session failed${failed?.project ? `: ${failed.project}` : ''}.`;
    case 'happy':
      return 'All done. Nothing needs you.';
    case 'sleepy':
      return 'No sessions. Napping until an agent shows up.';
    default:
      return 'All quiet. Nothing needs you.';
  }
}

/** @param {string} tag @param {Record<string, string | number>} attrs */
function svg(tag, attrs = {}) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  return el;
}

/** Halve a pixel face (any lit cell in a 2x2 block lights the block), for small icons. @param {string[]} rows */
export function halve(rows) {
  const out = [];
  for (let r = 0; r < rows.length; r += 2) {
    let line = '';
    for (let c = 0; c < (rows[0]?.length ?? 0); c += 2) {
      const cells = [rows[r]?.[c], rows[r]?.[c + 1], rows[r + 1]?.[c], rows[r + 1]?.[c + 1]];
      line += cells.includes('#') ? '#' : cells.includes('o') ? 'o' : '.';
    }
    out.push(line);
  }
  return out;
}

/**
 * Pixel rects for a face inside a box. @param {Mood} mood @param {string[]} rows
 * @param {number} x @param {number} y @param {number} w @param {number} h
 */
function faceGroup(mood, rows, x, y, w, h) {
  const face = FACES.moods[mood];
  const cw = w / (rows[0]?.length ?? 1);
  const ch = h / rows.length;
  const g = svg('g', { class: 'face' });
  rows.forEach((row, r) =>
    [...row].forEach((cell, c) => {
      if (cell === '.') return;
      g.append(
        svg('rect', {
          x: x + c * cw + cw * 0.08,
          y: y + r * ch + ch * 0.08,
          width: cw * 0.84,
          height: ch * 0.84,
          rx: cw * 0.15,
          fill: cell === 'o' ? face.accent : face.color,
          class: cell === 'o' ? 'acc' : 'px',
        }),
      );
    }),
  );
  return g;
}

/**
 * Small vector robot head for affordances (header, prompt, question box). Square, `size` px.
 * @param {Mood} mood @param {number} [size] @param {string} [title]
 */
export function robotIcon(mood, size = 18, title = `${NAME} · ${mood}`) {
  const face = FACES.moods[mood];
  const el = svg('svg', {
    viewBox: '0 0 32 32',
    width: size,
    height: size,
    class: `robot-icon mood-${mood}`,
    role: 'img',
    'aria-label': title,
  });
  const t = svg('title');
  t.textContent = title;
  el.append(
    t,
    svg('line', { x1: 21, y1: 8, x2: 23, y2: 3.5, stroke: '#3a3533', 'stroke-width': 1.4 }),
    svg('rect', {
      x: 21.4,
      y: 1,
      width: 3.6,
      height: 3.6,
      rx: 1,
      fill: face.accent,
      class: 'lamp',
    }),
    svg('rect', { x: 0.5, y: 13, width: 4, height: 10, rx: 1.6, fill: '#b35a35' }),
    svg('rect', { x: 27.5, y: 13, width: 4, height: 10, rx: 1.6, fill: '#b35a35' }),
    svg('rect', { x: 3, y: 7.5, width: 26, height: 21, rx: 6, fill: '#e2794a' }),
    svg('rect', { x: 5.5, y: 11, width: 21, height: 14, rx: 2.5, fill: '#0b0b0c' }),
    faceGroup(mood, size >= 40 ? face.pixels : halve(face.pixels), 8, 13, 16, 10),
  );
  return el;
}

/**
 * The rendered robot (head.webp) with a live pixel face and antenna lamp drawn on top in SVG,
 * plus a speech bubble. `set()` changes mood and text; idle and happy faces blink now and then
 * unless the user prefers reduced motion. Clicking the robot calls `onPoke`.
 * @param {{ onPoke?: () => void }} [opts]
 */
export function robotCard(opts = {}) {
  const S = HEAD.size;
  const sc = HEAD.screen;
  const img = document.createElement('img');
  img.src = HEAD_IMAGE;
  img.alt = '';
  img.width = 112;
  img.height = 112;
  const overlay = svg('svg', {
    viewBox: `0 0 ${S} ${S}`,
    class: 'robot-face',
    'aria-hidden': 'true',
  });
  const defs = svg('defs');
  const glow = svg('filter', {
    id: 'robot-glow',
    x: '-50%',
    y: '-50%',
    width: '200%',
    height: '200%',
  });
  const merge = svg('feMerge');
  merge.append(svg('feMergeNode', { in: 'b' }), svg('feMergeNode', { in: 'SourceGraphic' }));
  glow.append(svg('feGaussianBlur', { stdDeviation: 2.2, result: 'b' }), merge);
  defs.append(glow);
  const faceSlot = svg('g', { filter: 'url(#robot-glow)' });
  const lamp = svg('circle', {
    cx: HEAD.lamp.x * S,
    cy: HEAD.lamp.y * S,
    r: S * 0.03,
    class: 'lamp',
    filter: 'url(#robot-glow)',
  });
  overlay.append(defs, faceSlot, lamp);

  const robot = document.createElement('button');
  robot.type = 'button';
  robot.className = 'robot';
  robot.title = `Talk to ${NAME}`;
  robot.addEventListener('click', () => opts.onPoke?.());
  robot.append(img, overlay);

  const who = document.createElement('div');
  who.className = 'who';
  const say = document.createElement('div');
  say.className = 'say';
  say.setAttribute('aria-live', 'polite');
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.append(who, say);

  const el = document.createElement('div');
  el.className = 'buddy';
  el.append(robot, bubble);

  /** @type {Mood | null} */
  let current = null;
  /** @param {Mood} face */
  const draw = (face) => {
    faceSlot.replaceChildren(
      faceGroup(face, FACES.moods[face].pixels, sc.x * S, sc.y * S, sc.w * S, sc.h * S),
    );
  };
  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  setInterval(() => {
    if (still.matches || (current !== 'idle' && current !== 'happy')) return;
    if (current === 'idle') draw('blink');
    setTimeout(() => current && draw(current), 160);
  }, 4200);

  return {
    el,
    /** @param {Mood} mood @param {string} text */
    set(mood, text) {
      if (mood !== current) {
        current = mood;
        el.className = `buddy mood-${mood}`;
        lamp.setAttribute('fill', FACES.moods[mood].accent);
        draw(mood);
        who.replaceChildren(
          Object.assign(document.createElement('b'), { textContent: NAME }),
          Object.assign(document.createElement('span'), {
            className: 'c-dim',
            textContent: ` · ${mood}`,
          }),
        );
      }
      if (say.textContent !== text) say.textContent = text;
    },
  };
}
