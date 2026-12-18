# K10 all-in-one enclosure (VOS-071)

A 3D-printable, battery-powered case for the UNIHIKER K10 (DFRobot DFR0992), the VibeOS pocket
controller. One back leaf works three ways: as a **kickstand**, as a **spring clip** for a strap
or belt, and as the carrier of a **MagSafe-pattern magnet ring**. There is also a **carabiner
tunnel**, a **coin vibration motor** with a driver tray, and large **A/B keys** you can tell
apart by touch.

It builds on [`../k10-enclosure`](../k10-enclosure/README.md): the same board pocket, windows,
battery bay, charge module, switch and screws. That folder is unchanged. Research, sources and
rejected ideas are in [RESEARCH.md](RESEARCH.md).

**Status:** designed and checked in Blender only. **It has not been printed and not been fitted
on a real board.** Every force in this file is a hand estimate. See [Verification](#verification).

![On the stand](previews/01_hero_on_stand.png)

| Preview                                                        |                                                         |
| -------------------------------------------------------------- | ------------------------------------------------------- |
| ![Back, leaf see-through](previews/02_back_magnets_xray.png)   | ![Stand, side view](previews/03_stand_side.png)         |
| ![Back, closed](previews/04_back_closed.png)                   | ![Clipped to a strap](previews/05_clipped_to_strap.png) |
| ![Hanging from a carabiner](previews/06_hanging_carabiner.png) | ![Exploded](previews/07_exploded.png)                   |
| ![A and B keys](previews/08_keys_closeup.png)                  | ![Tunnel and hinge](previews/09_tunnel_and_hinge.png)   |

In the see-through view, red discs show N outward and blue discs show S outward.

## What it is

- **Size:** 64 × 88.4 × 30.2 mm, 2.45 mm thicker than the plain handheld case. Corners are R6
  and edges have 45° chamfers.
- **Three printed parts plus the battery retainer:**
  - front shell (bezel);
  - back shell;
  - leaf;
  - battery retainer plate.
    4 × M2 countersunk screws go into heat-set inserts, as in `k10-enclosure`.
- **Leaf.** One orange part on the back, on a 2 mm steel pin near the top edge. It is T-shaped:
  - a full-width upper body with two knuckles and a camera keyhole;
  - a 36 mm wide tongue down the middle that reaches the bottom edge.
- **Kickstand.** Swing the leaf out until it hits its stop at 55°. The screen then leans back
  30°. The tongue's tip is cut flat along the desk plane, so it stands on a face, not an edge.
  - Tip margins: 15° forward, 56° backward.
  - Footprint: 73 mm deep.
- **Clip.**
  - The tongue is a cantilever spring, open at the bottom. Below the stubs (y < −6 mm) nothing
    else lies on the back, so a belt or bag strap slides under it from below and runs out
    sideways.
  - The tongue root is thinned to 1.6 mm for 17.5 mm so it flexes. The tip stays 2.6 mm thick
    and carries magnets.
  - A lead-in on the tip and a thumb notch in the shell's bottom edge help start the strap.
  - It suits webbing up to about 2.5–3 mm thick. See [Clip and leaf lock](#clip-and-leaf-lock).
- **Leaf lock.** The clip pushes the tongue outward, and on its own that would just swing the
  whole leaf open on the hinge. To stop that, eight discs in the leaf body sit on eight steel
  washers glued into the back shell. The leaf stays shut until you lift a stub corner.
- **MagSafe-pattern ring.** The leaf holds 13 radial pairs of 4 × 2 mm discs on the 54 mm
  MagSafe ring diameter:
  - inner discs (r 22.5) show N outward;
  - outer discs (r 27.5) show S outward;
  - this mimics the poles an iPhone presents to an accessory.

  It holds the device on a fridge, a whiteboard or a steel plate. Mating with real MagSafe
  accessories is **not verified**, because it is not a continuous Apple ring.

- **Carabiner tunnel.** An L-shaped channel at the top centre, 7 × 5 mm. It runs from the back
  face to the top face, around a 4.7 × 5 mm bar.
  - Its load runs in the layer plane, not across layers.
  - It also takes a lanyard.
  - It is meant for keeping the device with you, not for climbing loads.
- **Keys.** A and B are flexures cut into the right wall, sitting in 45° wells with a divider
  between them:
  - **A** (upper, nearer USB) has a round dished pad, Ø6.6 mm;
  - **B** has a 9 × 6.4 mm pill pad with three ridges;
  - the letters are engraved above each key.

  The wells keep the pads below the wall surface, so a bag or a desk can't press them.

- **Haptics.** A 10 mm coin ERM motor sits in a slide-in cradle on a foam pad in the shell's
  bottom-left corner, under a retaining bridge. Next to it is a tray for a small MOSFET driver
  board. A PH2.0 plug pocket at the K10's left edge and a wire groove past the battery bay lead
  to it.
- **Everything else stays open**, using the same windows as `k10-enclosure`:
  - USB-C (K10) and USB-C (charge) on the top edge;
  - the speaker grille, microSD slot and power switch;
  - the sensor strip (mics, light sensor) and RGB-LED window;
  - the camera, through the leaf keyhole and the shell cone. The camera keyhole stays clear in
    every leaf position.

## Clip and leaf lock

These numbers come from an Euler–Bernoulli estimate with PETG E ≈ 1.75 GPa. Nothing was
measured.

| Strap thickness, top edge position | Clamp force | Root strain | Opening moment on the leaf |
| ---------------------------------- | ----------- | ----------- | -------------------------- |
| 1.5 mm, 22 mm below the root       | ~8 N        | 0.6 %       | 0.4 Nm                     |
| 2.5 mm, 27 mm below the root       | ~8 N        | 0.8 %       | 0.4 Nm                     |
| 2.5 mm, 22 mm below the root       | ~14 N       | 1.1 %       | 0.7 Nm                     |
| 4 mm, 27 mm below the root         | ~13 N       | 1.3 %       | 0.7 Nm                     |

- **Strain.** PETG yields at about 3.5 % strain. The usual limit for repeated flexing is about
  60 % of that, so ≤ 2 % is fine.
- **Gravity tightens the clip.** The device hangs, so the strap rides up toward the root and
  wedges tighter.
- **Lock moment.** The 8 body discs sit on M4 washers about 0.3 mm away, at a mean lever of
  22 mm from the pin. At 1.5–3 N per disc that gives **~0.5–1.0 Nm**. That covers thin webbing;
  a 4 mm belt is borderline.
- **Opening the stand takes the same moment.** Expect a firm 15–25 N pull on a stub corner.
  There is a nail chamfer under each stub. To tune it, leave out the 0° and 180° washers (the
  longest lever) for an easier stand, or add them back if the leaf lifts when clipped.

## Printed parts

| File (`stl/`)                  | Qty | Orientation (as exported)    | Notes                                   |
| ------------------------------ | --- | ---------------------------- | --------------------------------------- |
| `k10_aio_front_shell.stl`      | 1   | face down                    | bezel, key-well tops, A/B letters       |
| `k10_aio_back_shell.stl`       | 1   | back down                    | keys, hinge block, tunnel, motor cradle |
| `k10_aio_leaf.stl`             | 1   | outer face down, knuckles up | stand, clip tongue, 26 magnet pockets   |
| `k10_aio_battery_retainer.stl` | 1   | flat                         | same plate as `k10-enclosure`           |

- **Material:** PETG for every part. The keys and the clip tongue are flexures, and PLA creeps
  and softens in a hot car. Prusament PETG data: yield elongation 3.5–3.7 %, E 1.7–1.8 GPa.
- **Layers:** 0.2 mm layers, 0.4 mm nozzle.
- **Walls and infill:** 4 perimeters, 5 top and 5 bottom layers, 25–30 % gyroid. The key tongues
  (0.8 mm) and the clip tongue then print solid.
- **Supports: none.** The overhang scan (faces steeper than 45° that are not on the bed) finds
  only these:
  - **Bridges:**
    - knuckle-slot roofs in the back shell: 6 mm span;
    - motor retaining bridge: about 10 mm;
    - tunnel roof: 7 mm;
    - covered wire groove: 2 mm;
    - washer pocket roofs: round, Ø9.4 mm, 0.85 mm above the bed.
      Turn on "detect bridging perimeters".
  - **Horizontal holes:** the pin holes, Ø2.05 in the shell and Ø2.4 in the knuckles.
  - **Shallow grooves:** the 0.8 mm grip grooves on the leaf tip, and the engraved letters.
  - **Leaf knuckle stop faces:** 35° from the bed (a 55° overhang), 2.25 mm tall, growing from
    the bed. They print fine with part cooling on. If they droop, sand the face flat: it is the
    stand's stop.
- **Tolerances:**
  - board-to-wall 0.3 mm;
  - leaf-to-shell gap 0.25 mm;
  - knuckle-to-slot 0.3 mm per side;
  - key nose to switch actuator 0.15 mm;
  - key tongue slits 0.5 mm;
  - magnet pockets +0.2 mm on the diameter;
  - washer pockets Ø9.4 × 0.85 mm.

## Hardware list

The power parts are the same as in `k10-enclosure`; follow its
[Power](../k10-enclosure/README.md#power-how-the-k10-runs-on-a-battery),
[polarity](../k10-enclosure/README.md#polarity-check-before-plugging-anything-in) and
[LiPo safety](../k10-enclosure/README.md#lipo-safety) sections.

| Item                                                                         | Qty | Notes                                                                      |
| ---------------------------------------------------------------------------- | --- | -------------------------------------------------------------------------- |
| 103450 LiPo 2000 mAh, PH2.0 plug, with protection board                      | 1   | as `k10-enclosure` option A                                                |
| TP4056 + DW01A USB-C charge module, 28 × 17 mm                               | 1   | as `k10-enclosure`                                                         |
| SS12D00 mini slide switch                                                    | 1   | as `k10-enclosure`                                                         |
| M2 heat-set inserts, 3 mm long, 3.2 mm OD                                    | 4   | back shell rim                                                             |
| M2 × 8 countersunk screws                                                    | 4   | front shell → inserts                                                      |
| M2 × 6 self-tapping pan-head screws                                          | 4   | retainer plate                                                             |
| **4 × 2 mm N52 neodymium discs**                                             | 26  | leaf ring: 13 inner (N out), 13 outer (S out)                              |
| **M4 flat washers, DIN 125 / ISO 7089, 9 × 4.3 × 0.8 mm, zinc-plated steel** | 8   | back face, under the body discs. **Not stainless** (A2/A4 is not magnetic) |
| **2 mm steel rod** (silver steel or a 2 mm drill blank), cut to 55.5 mm      | 1   | hinge pin; inserted from the left side                                     |
| **10 mm coin ERM motor, 3 V** (1027: 10 × 2.7 mm, or 1030: 10 × 3.0 mm)      | 1   | 80–100 mA; cradle Ø10.6 × 3.6 incl. foam                                   |
| **AO3400A N-MOSFET** (SOT-23)                                                | 1   | low-side switch                                                            |
| **1N4148W or BAT54 diode**                                                   | 1   | flyback, across the motor                                                  |
| **100 Ω resistor** (0603 or 0805)                                            | 1   | gate series                                                                |
| **100 kΩ resistor**                                                          | 1   | gate pull-down (motor off while the K10 boots)                             |
| 100 nF ceramic capacitor (optional)                                          | 1   | across the motor, against brush noise                                      |
| Perfboard, about 12 × 9 mm                                                   | 1   | fits the 13.5 × 11.8 mm tray                                               |
| **PH2.0 3-pin cable** (JST-PH compatible, 2.0 mm pitch), ~80 mm              | 1   | K10 J4 (P0) or J5 (P1) → driver                                            |
| Double-sided foam tape, ~0.6 mm                                              | 1   | motor pad (decouples the motor from the shell floor)                       |
| Cyanoacrylate (CA) glue                                                      | —   | magnets, washers, pin end                                                  |

**Not used:** a DRV2605L breakout (Adafruit #2305 is 25.8 × 17.8 × 4.6 mm and does not fit in
the free strip), and an LRA (it needs an AC drive such as the DRV2605L). See RESEARCH.md.

## Vibration motor wiring

```
K10 PH2.0 J4 (or J5)              driver board in the tray, next to the motor

  3V3 ─────────────────────┬────────────────┐
                           │                │
                      motor (+)        1N4148W cathode (K)
                      ERM coin              │
                      motor (−)        1N4148W anode (A)
                           │                │
                           ├────────────────┘
                           │
                       D (drain)
  P0 ──── 100 Ω ──┬─── G    AO3400A
                  │    S (source)
               100 kΩ      │
                  │        │
  GND ────────────┴────────┘
```

In words:

- the motor's + goes to 3V3 and its − goes to the MOSFET drain;
- the MOSFET source goes to GND;
- the diode sits across the motor with its cathode on 3V3;
- P0 drives the gate through 100 Ω, and 100 kΩ pulls the gate to GND.

- **Pins.** P0 (GPIO1) and P1 (GPIO2) are the only free native GPIOs on the PH2.0 ports. The
  other P pins go through the XL9535 expander, which can't do PWM. With P0, the motor can run at
  partial strength (PWM at a few kHz) and in short pulses.
- **Which socket is J4.** The board model shows the two PH2.0 sockets at the left edge, at
  y −9…1 and 3…13 mm. Which one is J4 is **not known**: read the silkscreen and check with a
  multimeter before plugging in.
- **Power.** The motor draws 80–100 mA from the K10's 3V3 rail (JW3651 buck-boost regulator,
  board ~200 mA). This is **not tested**: watch for brown-outs on the first try.
- **Firmware** is a separate task, VOS-072. This task does not change `apps/k10` or `apps/k10-alt`. A sketch, to
  be verified on the device:
  `from unihiker_k10 import pin; pin(0).write_digital(1)`, or PWM with
  `pin(0).write_analog(value, freq)`.

## Assembly

1. **Inserts:** press the 4 M2 inserts into the back shell rim, as in `k10-enclosure`.
2. **Washers:**
   - Glue the 8 washers into the pockets on the back face with a drop of CA.
   - They sit 0.05 mm below flush.
   - Check each with a magnet: stainless washers won't hold one.
3. **Magnets (polarity matters).**
   1. Stack all 26 discs into one column and mark the top face of the stack with a marker. Every
      marked face is now the same pole.
   2. Find which pole is marked: the N end of a compass needle swings toward a magnet's S pole.
   3. **Inner ring (r 22.5, nearer the centre):** N must face the **outer** face of the leaf,
      the pocket bottom. **Outer ring (r 27.5):** S toward the pocket bottom.
   4. Glue each disc with CA and let it cure before closing the leaf. The washers pull hard on
      the discs, and an unglued disc will jump out.
4. **Haptics.**
   1. Solder the driver on the perfboard and put it in the tray.
   2. Stick the foam pad to the motor's back. Slide the motor in from the right, under the
      bridge, and route its leads to the driver.
   3. Run the PH2.0 cable from the driver along the groove to the plug pocket at the left edge.
5. **Battery, module, switch, retainer:** as in `k10-enclosure`.
6. **Leaf.**
   1. Set the knuckles into the two slots from the back.
   2. Push the 2 mm pin in from the left side until it bottoms in the blind hole.
   3. Seal the entry with a drop of CA on the pin end. Keep the CA off the knuckles.
   4. Swing the leaf: it should stop at 55° and close flat.
7. **Close:** plug the PH2.0 cable into J4/J5. Then fit the front shell and the 4 M2 × 8 screws.
8. **Check:**
   - A and B click;
   - the stand holds at 30°;
   - the clip slides onto a strap and the leaf stays shut;
   - the device sticks to a fridge.

## Files and regeneration

| File                 | What                                                                                                                       |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `build_allinone.py`  | Parametric model: all dimensions at the top. Builds the parts, placeholder hardware and checks; prints `AIO_REPORT {json}` |
| `render_previews.py` | Runs the build, exports the STLs in print orientation, renders `previews/` (Cycles)                                        |
| `stl/`, `previews/`  | Generated output, committed                                                                                                |

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 --python hardware/k10-allinone/render_previews.py
```

- **Options:** `AIO_SKIP_RENDER=1` exports the STLs only. `AIO_SHOTS=hero,keys` renders a
  subset. `AIO_SAMPLES` and `AIO_RES` (percent) make quick drafts.
- **Checks only:** run `build_allinone.py` the same way. Set `K10_REF_STL=<path>` to also check
  the parts against an STL of DFRobot's K10 model. That model is not committed: convert their
  STEP file (link in RESEARCH.md).
- **Built with** Blender 5.3.1. No `.blend` is saved, so no file embeds local paths.

## Verification

**Checked:**

- **Build script.** `build_allinone.py` runs headless in ~1.5 s.
  - Every part has 0 non-manifold and 0 boundary edges, and is 1 shell.
  - No boolean cutters are left over.
- **Exported STLs**, checked by a separate Python script:
  - every edge is paired with consistent winding after a 1 µm vertex merge;
  - there are no degenerate triangles;
  - each part is 1 shell with positive volume;
  - each part sits on z = 0.
- **Leaf swing.** The leaf clears the shell at every angle from 0° to 54.6° and collides at
  56.1°, so the hard stop at 55.15° works.
- **Hardware fit.** The placeholder hardware (magnets, washers, pin, motor, foam, driver,
  battery, module, switch) does not overlap any printed part.
- **Board fit.** Against DFRobot's K10 model (STEP converted to STL), every part has 0 surface
  intersections.
- **Stand geometry:** opening 55.15°, lean 30.0°, tip margins 15.4° forward and 55.7° backward.
  The centre of mass is an estimate.
- **Overhangs:** the scan result is listed under Printed parts.

**Not checked:**

- **Not printed, not test-fitted on a real K10.** This includes the key feel, the hinge fit and
  the clip.
- **Estimates only:** all forces (keys ~2.3 N for B and ~3–3.5 N for A, clip, leaf lock, magnet
  hold) and the centre of mass.
- **MagSafe accessory mating.** The disc pattern copies Apple's pole layout, but it is not a
  continuous ring and has no orientation magnet.
- **Electrical:** the J4/J5 identity, the motor on the K10's 3V3 rail and PWM on P0. No firmware
  was written; that is VOS-072.
- **Reused windows.** The windows for the sensors, speaker, LED and microSD are reused from
  `k10-enclosure` and were not re-measured.
