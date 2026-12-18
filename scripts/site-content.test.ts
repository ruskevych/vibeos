// Checks the landing page's data files (site/content/*.js) and its local asset paths, so a typo
// in a feature status or a missing image fails `pnpm test` instead of silently breaking the page.
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { runInNewContext } from 'node:vm';
import { describe, expect, it } from 'vitest';

const SITE = join(import.meta.dirname, '..', 'site');
const FEATURE_STATUSES = ['works', 'partial', 'unverified', 'hardware'];
const MILESTONE_STATUSES = ['done', 'progress', 'built', 'todo'];
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

type Content = Record<string, unknown>;

/** Runs every content script the way the page does: in order, sharing one `window`. */
function loadContent(): Content {
  const window: { VIBEOS_CONTENT?: Content } = {};
  for (const file of readdirSync(join(SITE, 'content')).filter((f) => f.endsWith('.js'))) {
    runInNewContext(
      readFileSync(join(SITE, 'content', file), 'utf8'),
      { window },
      {
        filename: file,
      },
    );
  }
  return window.VIBEOS_CONTENT ?? {};
}

const content = loadContent() as {
  release: Record<string, unknown>;
  features: { group: string; id: string; items: Record<string, unknown>[] }[];
  roadmap: { milestones: Record<string, unknown>[]; next: Record<string, unknown>[] };
  news: Record<string, unknown>[];
};

/** Content text may use `code` spans; an odd number of backticks leaves one unclosed. */
function expectText(value: unknown, where: string) {
  expect(typeof value === 'string' && value.trim().length > 0, `${where}: empty`).toBe(true);
  expect(((value as string).match(/`/g) ?? []).length % 2, `${where}: unbalanced backtick`).toBe(0);
}

describe('site content', () => {
  it('loads every section the page renders', () => {
    for (const key of ['release', 'features', 'roadmap', 'news']) {
      expect(content, key).toHaveProperty(key);
    }
  });

  it('has a consistent release', () => {
    const r = content.release;
    expect(r.version).toMatch(/^\d+\.\d+\.\d+(-[\w.]+)?$/);
    expect(r.tag).toBe(`v${r.version as string}`);
    expect(r.asset).toBe(`vibeos-k10-v${r.version as string}.zip`);
    expect(r.date).toMatch(ISO_DATE);
    expect(typeof r.prerelease).toBe('boolean');
    expect(r.repo).toMatch(/^[\w.-]+\/[\w.-]+$/);
    expectText(r.summary, 'release.summary');
  });

  it('gives every feature a known status', () => {
    const ids = new Set<string>();
    for (const g of content.features) {
      expectText(g.group, 'feature group');
      expect(g.id).toMatch(/^[a-z0-9-]+$/);
      expect(ids.has(g.id), `duplicate group id ${g.id}`).toBe(false);
      ids.add(g.id);
      expect(g.items.length, g.group).toBeGreaterThan(0);
      for (const f of g.items) {
        const where = `${g.group} / ${String(f.title)}`;
        expectText(f.title, where);
        expectText(f.text, where);
        if (f.note !== undefined) expectText(f.note, `${where} note`);
        expect(FEATURE_STATUSES, where).toContain(f.status);
      }
    }
  });

  it('gives every milestone a known status', () => {
    for (const m of content.roadmap.milestones) {
      expect(MILESTONE_STATUSES, String(m.id)).toContain(m.status);
      expectText(m.title, String(m.id));
      expectText(m.text, String(m.id));
    }
    for (const n of content.roadmap.next) {
      expectText(n.id, 'next.id');
      expectText(n.title, String(n.id));
      expectText(n.text, String(n.id));
    }
  });

  it('dates news and links it over https', () => {
    for (const n of content.news) {
      expect(n.date, String(n.title)).toMatch(ISO_DATE);
      expectText(n.title, 'news.title');
      expectText(n.text, String(n.title));
      const link = n.link as { label: string; href: string } | undefined;
      if (link) {
        expectText(link.label, String(n.title));
        expect(link.href).toMatch(/^https:\/\//);
      }
    }
  });

  it('labels every status in the renderer', () => {
    const main = readFileSync(join(SITE, 'js', 'main.js'), 'utf8');
    for (const s of [...FEATURE_STATUSES, ...MILESTONE_STATUSES]) {
      expect(main, s).toMatch(new RegExp(`\\b${s}: '`));
    }
  });
});

describe('site assets', () => {
  const html = readFileSync(join(SITE, 'index.html'), 'utf8');
  const refs = [...html.matchAll(/\b(?:src|href|poster)="([^"]+)"/g)].map((m) => m[1] as string);
  const local = refs.filter((r) => !/^(https?:|mailto:|#)/.test(r));

  it('uses only relative local paths (works from file:// and under /vibeos/)', () => {
    expect(local.length).toBeGreaterThan(0);
    for (const r of local) expect(r.startsWith('/') || r.startsWith('..'), r).toBe(false);
  });

  it('references only files that exist in site/', () => {
    for (const r of local)
      expect(existsSync(join(SITE, r.split(/[?#]/)[0] as string)), r).toBe(true);
  });
});
