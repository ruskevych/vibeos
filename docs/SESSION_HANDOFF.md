# Session handoff — 2026-12-18 (VOS-064 landing page)

On branch `claude/landing-page-c94987` (worktree), not merged, not pushed.

## What changed

- `site/`: static landing page (plain HTML/CSS + one `@ts-check` renderer, no build step, no
  dependency). Sections: hero, what it answers, the K10 device, features, how it works, get
  started, printable case, security model, roadmap, news, contributing, footer.
- Frequently changed parts are data: `site/content/{release,features,roadmap,news}.js`. They are
  plain scripts setting `window.VIBEOS_CONTENT.*`, not JSON, so the page also works from
  `file://` (browsers block `fetch` there). `<noscript>` notes link to the README/ROADMAP/releases.
- `site/media/`: WebP/MP4 copies of `docs/media` and `assets/robot` (~520 KB), so `site/` is
  self-contained for Pages.
- `scripts/site-content.test.ts`: validates the content files (statuses, dates, release
  tag/asset, backticks) and that every local path in `index.html` is relative and exists.
- `.github/workflows/pages.yml`: deploys `site/` on push to `main` (paths `site/**`) or by hand.
- `tsconfig.json` includes `site/js`; ESLint gives `site/**/*.js` browser globals; Prettier
  already covered `site/`. `.claude/launch.json` gains a `site` preview (port 7430).
- `site/README.md`: add a feature, post news, bump the release, refresh images, preview, deploy.

## Tested

`pnpm typecheck` ✅ · `pnpm lint` (ESLint + Prettier, now covering `site/`) ✅ · `pnpm test` 162 ✅
(8 new site-content tests) · `pnpm test:k10` 70 ✅. Browser pane: desktop 1280 px and
mobile 375 px, every section, no console errors, no horizontal overflow on mobile. `file://`
checked with headless Chrome (all data sections rendered). **Not checked:** the no-JS view
visually; the live Pages deploy (Pages not enabled).

## Exact next step

User: merge the branch into `main` and push; set Settings › Pages › Source = "GitHub Actions";
check https://ruskevych.github.io/vibeos/ and close VOS-064. Then VOS-020 with the device.
