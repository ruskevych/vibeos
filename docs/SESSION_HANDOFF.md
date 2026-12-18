# Session handoff — 2026-12-18 (VOS-064 landing page + VOS-065 K10 polish, merged)

Both are merged into local `main`, not pushed. The repository is public; local worktree branches
still hold pre-rewrite history: never push them.

## What changed

**VOS-064 landing page.**

- `site/`: static landing page (plain HTML/CSS + one `@ts-check` renderer, no build step, no
  dependency). Frequently changed parts are data in `site/content/{release,features,roadmap,news}.js`
  (plain scripts, so `file://` works). How to edit, refresh images, preview, deploy:
  `site/README.md`.
- `site/media/`: WebP/MP4 copies of `docs/media` and `assets/robot`, so `site/` is
  self-contained for Pages. `scripts/site-content.test.ts` validates content and image paths.
- `.github/workflows/pages.yml`: deploys `site/` on push to `main` (paths `site/**`) or by hand.
  `.claude/launch.json` has a `site` preview (port 7430).

**VOS-065 K10 release polish** (visual only; no input, safety, device-API or server change).

- `docs/k10-ui-research.md`: constraints, design rules, per-screen audit, sources.
- `apps/k10/view.py`: layout system (`HINT` colour role, `GAP_S`, `footer_hint()`, rounded
  outlines drawn with corner pixels) and every screen moved onto it. `apps/k10/ui.py`: varied
  blink gaps, eyes pass through the middle. New tests for contrast, footer placement, corners and
  timing; three new preview scenarios (15 screens).

## Tested

VOS-064 (on its branch): `pnpm check` ✅, browser pane desktop + mobile, `file://` in headless
Chrome; not checked: the no-JS view, the live Pages deploy. VOS-065 (on its branch):
`pnpm typecheck` ✅ · `pnpm lint` ✅ · `pnpm test` 154 ✅ · `pnpm test:k10` 75 ✅, every preview
screen checked by eye. **Neither run on K10 hardware.**

## Issues

- On the device, check the VOS-065 items listed under VOS-020: corner pixels and `HINT` text on
  the real LCD, glyph widths/baseline (`CW`, `ADV`, `MID`), half-drawn regions before
  `show_draw()`, screen-change and blink timing, stalls during the 3 s poll (VOS-066).
- K10 screen images were regenerated from the VOS-065 preview (`docs/media/k10-screens/*.png`,
  `site/media/screen-*.webp`; recipe in `docs/design/blender-render-notes.md` and
  `site/README.md`). The Blender product renders (`k10-hero`, `k10-lineup`, `k10-screens.jpg`, …)
  still show the pre-VOS-065 screens on the device glass; re-render only if that matters.

## Exact next step

User: push `main`; set Settings › Pages › Source = "GitHub Actions"; check
https://ruskevych.github.io/vibeos/ and close VOS-064. Then VOS-020 with the device.
