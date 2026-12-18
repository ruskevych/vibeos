# VibeOS landing page

The public page for VibeOS: one static HTML file, a stylesheet, a small renderer and a few data
files. No build step, no framework, no dependencies. GitHub Pages serves this folder as-is
(`.github/workflows/pages.yml`, on every push to `main` that touches `site/`).

```
site/
  index.html        the page; static sections are written here directly
  styles.css        layout and look (same palette as the dashboard)
  js/main.js        renders the data files into the page (@ts-check, no innerHTML)
  content/          the parts that change often: edit these
    release.js        latest release (hero pill, buttons, K10 zip link, footer)
    features.js       feature groups with status badges
    roadmap.js        milestones and "next up"
    news.js           news / changelog
  media/            images and the turntable video, copied and resized from docs/media and assets/robot
```

## Preview locally

```bash
python3 -m http.server 7430 --bind 127.0.0.1 -d site
```

Open http://127.0.0.1:7430. Opening `site/index.html` directly (`file://`) works too. In Claude
Code's browser pane, the `site` entry in `.claude/launch.json` runs the same server.

After editing a content file, run the content check:

```bash
pnpm exec vitest run scripts/site-content.test.ts
```

It loads every content file like the page does and fails on an unknown status, a malformed date,
an unclosed backtick, a release whose tag or zip name doesn't match its version, or an image
path in `index.html` that doesn't exist. `pnpm check` runs it too, along with Prettier and
ESLint on this folder.

## Why `.js` and not `.json`

Browsers block `fetch()` of local files, so JSON data would leave the page empty when it is
opened from `file://`. Each content file is a plain script that adds one key to
`window.VIBEOS_CONTENT`. Edit it like JSON, except that comments, single quotes and trailing
commas are fine. Keep the first line (`(window.VIBEOS_CONTENT ??= {}).<name> = ...`) as it is.

In any `text` or `note`, wrap commands, paths and identifiers in backticks: `` `pnpm k10:install` ``
renders as code. That is the only markup. HTML is shown as plain text, never parsed.

## Add a feature

Add an item to the right group in `content/features.js`:

```js
{
  title: 'Run at login',
  text: 'The server starts when you log in, through a launchd agent.',
  status: 'partial',
  note: 'Tried on macOS 15 only.',
},
```

`status` is one of:

| status       | badge               | use it when                                                    |
| ------------ | ------------------- | -------------------------------------------------------------- |
| `works`      | works               | verified end to end against the real thing                     |
| `partial`    | partly verified     | works, but some paths were not tried live; say which in `note` |
| `unverified` | not verified live   | built and tested with mocks or docs-only payloads              |
| `hardware`   | not yet on hardware | needs a real K10 or a printed case, which nobody has tried yet |

Pick the honest one. `docs/STATE.md` ("Works today", "Known limitations") is the source of truth.
When a feature moves (say the K10 runs on real hardware), change its `status` and `note` here in
the same commit that updates `STATE.md`.

A new group needs `group` (the heading), a unique lowercase `id` and `items`.

## Post a news item

Add an entry at the top of `content/news.js` (the page also sorts by date, newest first):

```js
{
  date: '2027-01-15',
  title: 'VibeOS runs on a real K10',
  text: 'Every screen checked on hardware; text widths tuned to the real font.',
  link: { label: 'Release notes', href: 'https://github.com/ruskevych/vibeos/releases/tag/v0.2.0' },
},
```

`date` is `YYYY-MM-DD`; `link` is optional and must be `https://`. Keep it to two sentences or
so.

## Bump the release

After publishing a release on GitHub (with `pnpm k10:bundle` producing
`dist/vibeos-k10-v<version>.zip` as its asset), edit `content/release.js`:

```js
version: '0.2.0',
tag: 'v0.2.0',
date: '2027-01-15',
prerelease: false,
asset: 'vibeos-k10-v0.2.0.zip',
summary: 'One sentence on what this release means for someone landing on the page.',
```

The release page and the zip download URL are built from `repo`, `tag` and `asset`. Add a news
item for it too.

## Update the roadmap

`content/roadmap.js` mirrors `docs/ROADMAP.md` (milestones) and the top of `docs/BACKLOG.md`
(next up). Milestone `status` is `done`, `progress`, `built` (built, not fully verified) or
`todo`; put the caveat in `note`. Keep "next up" to about five items.

## Images

Images live in `site/media/` so the folder is self-contained: Pages only publishes `site/`, so
`../docs/media/...` paths would break there. They are smaller copies of `docs/media/` and
`assets/robot/` (WebP, about 400 KB in total). To refresh one, re-export from the original, for
example:

The device renders (`k10-hero`, `k10-modes`, `k10-keys`, `k10-back`, `k10-screens`,
`k10-turntable`) come from `hardware/k10-allinone/render_hero.py`; see
`docs/design/blender-render-notes.md`. After re-rendering, refresh their copies here:

```bash
cwebp -q 78 -resize 1600 0 docs/media/k10-hero.jpg -o site/media/k10-hero.webp
cwebp -q 78 -resize 1280 0 docs/media/k10-modes.jpg -o site/media/k10-modes.webp
cwebp -q 78 -resize 960 0 docs/media/k10-keys.jpg -o site/media/k10-keys.webp
cwebp -lossless -z 9 docs/media/k10-screens/question.png -o site/media/screen-question.webp
ffmpeg -i docs/media/k10-turntable.gif -movflags +faststart -pix_fmt yuv420p -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 26 -an site/media/k10-turntable.mp4
ffmpeg -i site/media/k10-turntable.mp4 -frames:v 1 /tmp/poster.png && cwebp -q 78 /tmp/poster.png -o site/media/k10-turntable-poster.webp
```

Give every `<img>` a `width`/`height` (prevents layout shift), `loading="lazy"` below the fold,
and a real `alt` (or `alt=""` when it is decoration). Use only relative paths (`media/…`), never
`/media/…`: the page is served under `/vibeos/` on Pages. The content check enforces both the
relative path and that the file exists.

## Honesty rules

The page must not claim more than `docs/STATE.md` does. Today that means: the K10 client has not
run on real hardware, the case has not been printed, Slack has not been connected to a live
workspace, and the Codex app-server driver has mocked tests only. Renders and K10 screens are
labelled as renders.

## Deploy

`.github/workflows/pages.yml` uploads `site/` and deploys it on every push to `main` that
touches `site/` or the workflow, or by hand from the Actions tab (`workflow_dispatch`). Once
only, a maintainer sets **Settings › Pages › Build and deployment › Source** to **GitHub
Actions**. The page is then at https://ruskevych.github.io/vibeos/.
