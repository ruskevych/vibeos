# Session handoff — 2026-12-18 · VOS-064, VOS-073

**Landing page (VOS-064).**

- Live at https://ruskevych.github.io/vibeos/, deployed from `site/` by
  `.github/workflows/pages.yml` on push to `main`.
- How to update features, news, roadmap, release and images: `site/README.md`.

**One device (VOS-073).**

- Every product render now shows the all-in-one case (VOS-071). The renders are made by
  `hardware/k10-allinone/render_hero.py`:
  - `docs/media/k10-hero.jpg`, `k10-modes.jpg` (stand, clip, carabiner), `k10-keys.jpg`,
    `k10-back.jpg`, `k10-screens.jpg` and `k10-turntable.gif`;
  - the screens show Beacon.
- Updated to match: `README.md` (device, features, "Build the device", BOM, STLs),
  `site/index.html` case section, `site/content/features.js`, `site/media/`, and
  `docs/design/blender-render-notes.md`.
- The cradle, kickstand and carabiner variant images were removed.
- `hardware/k10-enclosure/` stays as the base design: the all-in-one README links its power,
  polarity and LiPo safety sections. Its README says it is superseded.

## Checks and next step

- See the VOS-073 commit for check results.
- No K10 hardware was used and nothing was printed.
- Open question: whether to fold the shared power/safety sections into
  `hardware/k10-allinone/README.md` and delete `hardware/k10-enclosure/`.

Next, with the device: VOS-020/022 on a board (see [setup](SETUP.md#4-put-vibeos-on-the-k10)),
then VOS-072 (haptics).
