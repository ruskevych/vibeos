# Blender render notes: K10 product shots

How the marketing renders in `docs/media/` were made, and where the techniques come from. They
show the one VibeOS case, the all-in-one enclosure (VOS-071). The scene is built by
`hardware/k10-allinone/render_hero.py` (Blender 5.3, Cycles on Metal), which reuses the build and
studio of `render_previews.py` in the same folder. No `.blend` is saved. The four root README
images (`docs/media/k10-aio-*.jpg`) come from `render_readme.py` next to it, which uses the same
rig.

## Sources (annotated)

Most free material on this topic is scattered. Many results are paid add-ons whose docs still
describe the technique well.

| Source                                                                                                                                                                                                                                                                                                                                                               | What it is useful for                                                                                                                                                                     |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Lynda / LinkedIn Learning: Creating Product Shots in Blender](https://www.lynda.com/Blender-tutorials/Setting-up-scene/160819/187874-4.html)                                                                                                                                                                                                                        | Seamless backdrop (a curved wall with no corner, so there are no hard shadow lines); emission planes as temporary lights.                                                                 |
| [Skillshare: Product rendering for beginners (D. Jaasma)](https://www.skillshare.com/en/classes/blender-product-rendering-for-beginners/1750327548)                                                                                                                                                                                                                  | Course outline: studio set, lighting, render settings in that order.                                                                                                                      |
| [Brighton Uni product render assignment](https://blogs.brighton.ac.uk/canntech/2020/12/08/assignment-3/)                                                                                                                                                                                                                                                             | Three-point lighting, studio backdrop, changing backdrop colour (older Blender, same ideas).                                                                                              |
| [Mastering studio lighting setups for product renders](https://efbmedia.vercel.app/blog/mastering-studio-lighting-blender-product-renders)                                                                                                                                                                                                                           | Concrete starting values: key area light about 2× the product size, larger fill at about half its power, narrow rim behind and above. One unofficial blog; used as a starting point only. |
| [xo3d product lighting guide](https://xo3d.co.uk/resources/3d-rendering/product-rendering/lighting-guide/), [Creative Bloq: key, fill and rim](https://www.creativebloq.com/3d/how-to-use-key-fill-and-rim-lighting-in-3d-art), [Vagon: product lighting in Blender](https://vagon.io/blog/mastering-product-lighting-in-blender-techniques-for-stunning-3d-renders) | Size and distance set shadow softness and highlight width; the rim separates the product from the backdrop.                                                                               |
| [Blender Studio: Sprite Fright lighting & rendering](https://studio.blender.org/blog/Sprite-Fright-Master-Class-Lighting-Rendering/)                                                                                                                                                                                                                                 | Cycles denoising with OpenImageDenoise for render and viewport.                                                                                                                           |
| [Tripo: Blender render settings for consistent product shots](https://www.tripo3d.ai/blog/explore/blender-render-settings-for-consistent-product-shots)                                                                                                                                                                                                              | AgX over Filmic for highlights; DoF focused on the key detail; real-world scale so DoF behaves.                                                                                           |
| [BlenderNation: DoF in macro renders](https://www.blendernation.com/2023/01/11/how-to-use-depth-of-field-in-macro-renders/), [GarageFarm: depth of field guide](https://garagefarm.net/blog/mastering-depth-of-field-in-photography-and-cgi), [BlenderArtists speaker viz thread](https://blenderartists.org/t/speaker-cgi-product-viz-feedback-welcomed/1525089)    | Product photographers keep the product sharp (around f/8); save shallow DoF for macro details.                                                                                            |
| [Product Visualizer Pro docs](https://superhivemarket.com/products/product-visualizer-pro/docs), [BMW/QUT: turntable animations](https://bmwgroupqutdesignacademy.squarespace.com/blog/turntable-animations)                                                                                                                                                         | Turntables: rotate the product, keep lights and camera fixed; linear, constant speed for a seamless loop.                                                                                 |
| [BlenderArtists: emission and reflections on screens](https://blenderartists.org/t/in-real-life-things-that-emit-light-e-g-a-screen-have-reflections-but-blenders-emission/1254959)                                                                                                                                                                                  | A real screen reflects because of its glass. Mix emission with a glossy surface (or a separate glass layer).                                                                              |
| [iPhone X modelling tutorial (summary)](https://gist.ly/youtube-summarizer/modeling-an-iphone-x-in-blender-detailed-tutorial), [Creative Bloq: luminous surfaces](https://www.creativebloq.com/features/model-luminous-3d-surfaces-with-these-texture-tips)                                                                                                          | UV-unwrapped plane with an image as emission; too much emission washes the image out.                                                                                                     |
| [ChrisP 3D Printed Shader](https://blendermarket.com/products/3d-printed-shader) (+ [tips digest](https://recapio.com/digest/3d-printed-shader-tips-blender-how-to-by-chris-p)), [3D Print Shaders](https://superhivemarket.com/products/3dprintshaders), [Hariedo FDM pack (free)](https://hariedo.gumroad.com/l/layers)                                            | FDM look: layer bands along the print direction, layer scale and bump intensity as the two controls, top-layer fill and small imperfections.                                              |
| [Poly Haven](https://polyhaven.com) and [its FAQ](https://polyhaven.com/faq)                                                                                                                                                                                                                                                                                         | Free, unclipped CC0 HDRIs if you prefer image-based light. Not used here: the shots are lit by area lights only, so the repo needs no HDRI file.                                          |

## What the scene does

**Studio**

- Seamless cyclorama: a floor, a 260 mm quarter-circle bend and a wall, all one smooth mesh.
- Backdrops: charcoal `#2a2a2f` for the hero and the key and back close-ups (the screens and
  orange edges pop), cream `#efe4d3` for the three-ways triptych and the turntable, and peach
  `#e9a07a` for the flat lay.
- Lights (all area lights): a large warm key on the left (380 × 260 mm), a broad fill on the
  right, two narrow rim strips behind (one warm, one white) and a soft top light.
- The world is a dim warm grey at 0.35, so shadows never go pure black.

**Screens**

- Each device has a UV plane over the K10 active area (43.2 × 57.6 mm, from DFRobot's model
  measurements in the enclosure README).
- Material: Principled BSDF, near-black base, roughness 0.04 for glossy glass, the UI image as
  emission colour, strength 2.2.
- Run `pnpm k10:preview` and render the Beacon SVGs from `apps/k10-alt/preview/` in headless
  Chrome at 480 × 640 for `docs/media/k10-screens/`. The case renders load the same files, so
  re-render them after the screens change.
- **Light linking** keeps every studio light off the screens. A tilted-back screen otherwise
  mirrors the key softbox and turns grey, which was the biggest problem in early tests. The
  screens still reflect the backdrop and the other devices.

**Printed plastic**

- Principled BSDF with subsurface weight 0.18 (scale 0.8 mm), so thin walls glow slightly.
- Specular 0.55. Roughness 0.38, varied ±0.08 by a large noise for a satin look.
- Layer lines are procedural, from object coordinates along the print axis (Z). The height per
  layer is a round bead profile: `sqrt(1 − (2·fract(z/0.2) − 1)²)`, with 0.2 mm layers, fed into
  a Bump node at 0.03 mm.
- Edges: smooth shading with sharp edges above 35°, plus a 0.3 mm angle-limited bevel modifier
  with hardened normals, so chamfers catch a highlight. Render-only: the STLs stay exact.
- Magnets are nickel-plated steel in the marketing shots. The red/blue pole colours are only for
  the x-ray preview in `hardware/k10-allinone/previews/`.
- Several devices per shot are copies of the built parts (same meshes), each with its own
  colourway and screen material. Colourways: vibo (charcoal front, graphite back, orange leaf),
  cream, ember (orange front) and night.

**Camera and render**

- Lenses: 50–58 mm for wide shots, 85 mm for close-ups.
- DoF: f/3.2 for the hero (side devices fall off softly), f/4 for the key close-up, f/5.6–8 for
  the triptych tiles and the back, f/11 for the flat lay.
- Close-up cameras are placed relative to the device (e.g. "left-back of the device"), so they
  stay right when the pose changes.
- Cycles on GPU, 256 samples, OpenImageDenoise, indirect clamp 8. AgX view transform with the
  "Medium High Contrast" look.
- Finals are written straight to JPEG (quality 90). The triptych `k10-modes.jpg` is three
  640 × 1080 portrait tiles (stand, clip, carabiner) joined with ffmpeg `hstack`.
- The turntable renders 48 frames at 64 samples: the device on its stand turns 360° about its
  footprint centre while the lights and camera stay fixed. ffmpeg encodes it as a 400 px GIF
  with a 96-colour palette:

```bash
ffmpeg -framerate 16 -i f_%03d.png -vf "scale=400:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" k10-turntable.gif
```

## Regenerate

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
    --python hardware/k10-allinone/render_hero.py
```

It writes `docs/media/k10-{hero,modes,keys,back,screens}.jpg` and `k10-turntable.gif` (ffmpeg
must be on the PATH). `HERO_SHOTS=hero,modes` renders a subset, `HERO_SAMPLES=24 HERO_RES=50`
makes quick drafts and `HERO_OUT=<dir>` writes them elsewhere. A full run takes about 10 minutes
on an M-series GPU. Then refresh the landing page copies (see `site/README.md`, "Images").

## Limits

- The board is a stand-in: a PCB slab, a black screen module, three LEDs and four sensor pads.
  It is only seen through the bezel openings. DFRobot's model is not redistributed.
- The renders show the printed parts as designed. The case has not been printed yet (see the
  enclosure README). The clip's bend in the strap tile is drawn from a beam estimate.
- The UI on the screens is Beacon (VOS-069), rendered off-device, not photographed from a K10.
