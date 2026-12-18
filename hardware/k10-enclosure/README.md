# K10 portable enclosure

> **Superseded as a product option.** VibeOS has one device design: the
> [all-in-one enclosure](../k10-allinone/README.md), whose single back leaf is the stand, the
> strap clip and the magnet mount. This folder is its base design. Its power, polarity and LiPo
> safety sections still apply and are linked from there. The cradle, kickstand and carabiner
> variants below are kept for reference only.

A 3D-printable, battery-powered handheld case for the UNIHIKER K10 (DFRobot DFR0992), the
VibeOS desk device. For desk use there are two options: a separate 20° desk cradle that stays on
the desk, or a [fold-out kickstand](#kickstand-option) built into an alternative back shell.
The handheld goes in a bag either way. A [carabiner variant](#carabiner-variant-optional) of
the back shell clips it onto a bag strap or belt loop.

**Status:** designed and checked in Blender only. It has **not been printed and not been fitted
on a real board**. See [Verification](#verification).

![Front](previews/01_front_three_quarter.png)

| Preview                                                |                                                                |
| ------------------------------------------------------ | -------------------------------------------------------------- |
| ![Back](previews/02_back_three_quarter.png)            | ![Right side](previews/03_right_side.png)                      |
| ![Interior](previews/04_back_shell_interior.png)       | ![Exploded](previews/05_exploded.png)                          |
| ![On the cradle](previews/06_on_desk_cradle.png)       | ![Cradle side, 20°](previews/07_cradle_side.png)               |
| ![Kickstand folded](previews/08_kickstand_folded.png)  | ![On the kickstand](previews/09_on_kickstand.png)              |
| ![Kickstand side, 30°](previews/10_kickstand_side.png) | ![Hanging from a carabiner](previews/11_carabiner_hanging.png) |
| ![Carabiner eye](previews/12_carabiner_eye.png)        |                                                                |

## What it is

- **Size:** 64 × 88.4 × 27.75 mm. Rounded corners (R6), 45° edge chamfers.
- **Two shells:** the front shell (bezel) and back shell split at the PCB underside. They are
  held by **4 × M2 countersunk screws** from the front into **M2 heat-set inserts** in the back
  shell.
  - Screws were chosen over snap fits because the battery must stay serviceable.
  - The DFRobot community case by CosmicBee notes its corner snaps "will likely wear in time".
- **Screen:** the screen is recessed 2.1 mm below the bezel, which protects it in a bag. The
  window has a 45° chamfer so it reads at an angle.
- **Buttons A/B** are side-actuated on the right edge. Two printed caps sit in finger scoops.
  The caps are flush-ish (0.2 mm below the rail surface), so they are easy to press but hard to
  hit by accident in a bag.
- **Openings:**
  - Sensor strip on the front: both MEMS mics, the light sensor and the AHT20.
  - RGB-LED window under the screen.
  - Speaker grille in the left side.
  - Camera port on the back.
  - K10 USB-C ("USB") and the charge port ("CHG") on the top edge.
  - microSD slot on the right.
  - Slide power switch, recessed in the right side so it doesn't toggle in a bag.
  - Lanyard channel in the top-left corner.
- **Battery bay:** for a 103450 LiPo (2000 mAh), held by ribs and a screwed-down retainer plate.
  The plate also separates the cell from the K10's connectors.
- **Desk cradle:** 20° lean, open sides, flat base for silicone bumpers. The charge port is on
  top, so the device can charge in the cradle.
- **Kickstand (alternative back shell):** a leaf on the back folds out to a hard stop and stands
  the device at 30°. Two magnets keep it shut in a bag. Adds 2.6 mm to the depth where the leaf
  lies. See [Kickstand option](#kickstand-option).
- **Carabiner eye (alternative back shell):** a D-shaped eye on the top edge for a small
  carabiner. See [Carabiner variant](#carabiner-variant-optional). The kickstand and the eye
  are separate back shells; there is no shell with both.

## Power: how the K10 runs on a battery

Facts from DFRobot's docs:

- **Battery input exists.** The K10 has a 2-pin **PH2.0 "BAT IN"** port on the back. The
  getting-started page gives "3.0~4.5V DC" and recommends a 3.7 V LiPo
  ([get-started](https://www.unihiker.com/wiki/K10/get-started/)).
- **The voltage range is inconsistent.** The spec page says 3.0–6.0 V
  ([specs](https://www.unihiker.com/wiki/K10/HardwareReference/hardwarereference_specs/)), and
  the [DFRobot wiki](https://wiki.dfrobot.com/dfr0992-en/) lists both. A 1S LiPo (max 4.2 V)
  fits either.
- **There is no on-board charger.** DFRobot says: "For safety reasons, the UNIHIKER K10 does
  not have an integrated battery charging function." The K10's USB-C will **not** charge the
  cell.
- **Power path:** schematic V1.0, p. 8:
  - USB goes through an SS34 diode.
  - The battery goes through an AO3401 ideal-diode stage.
  - Both feed a JW3651 buck converter to 3V3.
  - So USB and battery can be connected at the same time. This is read from the schematic, not
    measured.
- **Operating current:** "200 mA" at 3.3 V, per the DFRobot wiki. No Wi-Fi/idle breakdown is
  published.

So the case adds an external charger:

```
CHG USB-C ─► TP4056 + DW01A module ─► OUT+ ─► slide switch ─► PH2.0 plug (red)   ─► K10 BAT IN +
                 │  B+/B−                OUT− ───────────────► PH2.0 plug (black) ─► K10 BAT IN −
                 ▼
         PH2.0 socket ◄── 103450 LiPo (own PH2.0 plug, protection board)
```

The switch sits after the charger, so the cell charges even when the device is off.

### Battery options

The AliExpress product pages could not be read by the research tools (they returned only
footer links). **All data below comes from listing titles, not spec tables.** Pouch sizes follow
the cell code: `103450` means 10 × 34 × 50 mm (H × W × L). Measure the cell you receive before
printing.

**A. 103450 2000 mAh LiPo, PH2.0 plug — recommended**

- Links:
  - [listing 1](https://www.aliexpress.com/item/1005012903593648.html): multi-size 2-pack. The
    title says "with protection board, PH2.0". Pick the 103450 variant.
  - [listing 2](https://www.aliexpress.com/item/1005011644288901.html): PH2.0. Protection is not
    stated, so check for it.
- Size (L × W × H): 50 × 34 × 10 mm nominal.
- **Fits the bay:** 51.98 × 35 × 11.1 mm.
- Runtime (estimate): **about 9 h** (2000 × 0.9 / 200 mA). About 7 h at 250 mA.

**B. 803040 1000 mAh LiPo, PH2.0 plug**

- Link: [listing](https://www.aliexpress.com/item/1005013788347996.html). The title says "PCB
  protection". A tag says 1500 mAh; treat it as 1000 mAh.
- Size (L × W × H): 40 × 30 × 8 mm nominal.
- **Fits with foam shims:** about 10 mm in length, 4 mm in width, 3 mm under the cell.
- Runtime (estimate): about 4.5 h.
- With this cell, change the TP4056 program resistor to 2 kΩ (about 580 mA charge).
- An 803450 (1500 mAh, 8 × 34 × 50) also fits, with a 2 mm shim.

**C. One protected 18650 cell (about 3000 mAh) in a single holder**

- Link: [holder](https://www.aliexpress.com/item/1005007181821630.html).
- Size (L × W × H): holder about 77 × 21 × 19 mm. This is an estimate; no listing gives a size.
- **Does not fit** this case. It would need a back shell about 10 mm deeper.
- Runtime (estimate): about 13 h.
- Use **one** cell. Most "2 × 18650" PH2.0 holders are in series (8.4 V) and would damage the
  K10. Ignore 18650 listings claiming 4400 mAh or more.

**Charge module:** TP4056 + DW01A protection, USB-C, 1 A
([listing](https://www.aliexpress.com/item/1005007791646079.html)).

- The pocket is sized for a **28 × 17 mm** board with the USB-C centred on a short edge. This is
  assumed: typical for these modules, but not stated in the listing.
- 1 A is 0.5 C for option A, which is fine.

**Recommendation: option A** (103450 2000 mAh with a protection board) plus the TP4056/DW01A
USB-C module. It gives a full workday on one charge and fits the bay without shims. The
1-A module charges it in about 2.5 h.

### Polarity: check before plugging anything in

JST-PH polarity is **not standardised** between vendors. Red/black on a cheap PH2.0 lead can be
reversed relative to the K10's marking.

- The K10 drawing shows BAT IN "+" toward the USB-C edge and "−" toward the gold fingers.
- Confirm with a multimeter on the plug you made before connecting it to the board.
- Do the same between the cell's plug and the socket on the charge module. Re-pin a PH housing
  if needed (lift the latch with a needle).

### LiPo safety

- Use a cell **with a protection board** and keep the module's DW01A in circuit. Never bypass
  either. A short on an unprotected cell is the main fire risk.
- Don't let the cell be crushed or punctured.
  - The bay has 0.5–1 mm clearance on every side, and the retainer plate must not press on the
    cell.
  - Use 0.5–1 mm foam tape under the cell, not a press fit.
  - No screw tips or sharp edges point into the bay.
- The cell needs room to swell.
  - The bay is not sealed: the retainer has vent slots, and the case has open grilles and ports.
  - Never glue the cell in hard.
  - Retire a cell that is puffy, dented or hot.
- Charge with the switch **off**, on a non-flammable surface, and not unattended for long
  periods. The TP4056 can't terminate cleanly while the K10 draws current.
- Temperature: charge at 0–45 °C, use below about 60 °C.
  - Print the case in **PETG**, not PLA. PLA softens at 55–60 °C, for example in a hot car.
  - Don't leave the device in the sun.
- Insulate every solder joint (switch, pigtails) with heat-shrink.

## Printed parts

The STL files in `stl/` are exported **in print orientation** (millimetres, sitting on z = 0).
No supports are needed. The model was checked: the front shell has no faces steeper than 45°.
The back shell's only overhangs are bridges over the side holes and slots. Most are 10 mm or
shorter; the longest is the microSD slot's chamfered mouth, at about 15 mm.

| File                           | Qty | Orientation as exported | Notes                                     |
| ------------------------------ | --- | ----------------------- | ----------------------------------------- |
| `k10_front_shell.stl`          | 1   | face down               | bezel, board pocket                       |
| `k10_back_shell.stl`           | 1   | back down               | bay, module and switch pockets, inserts   |
| `k10_button_cap_a.stl`         | 1   | head down               | print both caps together; brim optional   |
| `k10_button_cap_b.stl`         | 1   | head down               | identical to A                            |
| `k10_battery_retainer.stl`     | 1   | flat                    | 1.2 mm plate                              |
| `k10_desk_cradle.stl`          | 1   | base down               | optional, stays on the desk               |
| `k10_kickstand_back_shell.stl` | 1   | back down               | kickstand option: replaces the back shell |
| `k10_kickstand_leaf.stl`       | 1   | outer face down         | kickstand option: the fold-out leaf       |
| `k10_carabiner_back_shell.stl` | 1   | back down               | carabiner option: replaces the back shell |

**Print settings**

- **Material:** PETG for both shells and the caps. The cradle can be PLA.
- **Layers:** 0.2 mm. Use 0.12–0.16 mm for the button caps.
- **Walls:** 4 perimeters (about 1.7 mm at 0.4 mm nozzle), so the 2.0–2.4 mm walls print
  nearly solid. 5 top and 5 bottom layers.
- **Infill:** 25% gyroid for the shells. 100% for the caps. 20% for the cradle (add weight
  with 30% or more if you like).
- **First layer:**
  - Enable elephant-foot compensation (0.1–0.2 mm). The screen window and the
    countersinks are on the bed side.
  - Turn on "detect bridging perimeters" for the side openings of the back shell.
- **Tolerances designed in:**
  - 0.3 mm board-to-wall.
  - 0.2 mm cap-to-hole (cap 4.6 × 1.8 in a 5.0 × 2.2 hole).
  - 0.19 mm cap-to-switch gap.
  - 0.4 mm per side in the cradle pocket.
  - Print the caps first and check them in the back shell: if they bind, set horizontal
    expansion to −0.05 mm.

## Hardware list

| Item                                                              | Qty    | Notes                                                |
| ----------------------------------------------------------------- | ------ | ---------------------------------------------------- |
| UNIHIKER K10 (DFR0992)                                            | 1      |                                                      |
| 103450 LiPo 2000 mAh, PH2.0 plug, with protection board           | 1      | option A above                                       |
| TP4056 + DW01A USB-C charge module, 28 × 17 mm                    | 1      | pocket assumes this size                             |
| SS12D00 (SPDT) mini slide switch, ~8.6 × 3.6 × 3.5 mm, 4 mm lever | 1      | pocket assumes these sizes; secure with hot glue     |
| JST-PH 2.0 2-pin plug with ~15 cm leads                           | 1      | to K10 BAT IN                                        |
| JST-PH 2.0 2-pin socket with leads                                | 1      | on the module's B+/B−, so the cell stays unpluggable |
| M2 heat-set inserts, 3 mm long, 3.2 mm OD                         | 4      | holes are Ø3.2 × 4.5 mm with an entry chamfer        |
| M2 × 8 countersunk screws (ISO 10642 / DIN 7991)                  | 4      | front shell → inserts                                |
| M2 × 6 self-tapping pan-head screws                               | 4      | retainer plate → bosses (Ø1.7 pilot holes)           |
| 26 AWG silicone wire, red/black                                   | ~20 cm |                                                      |
| Heat-shrink, foam tape (0.5–1 mm), double-sided foam tape         | —      | cell bed, module mount                               |
| 10 mm self-adhesive silicone bumpers                              | 4      | cradle underside at (±28, −24) and (±28, 38) mm      |
| 6 × 2 mm neodymium disc magnets                                   | 2      | kickstand option: holds the leaf shut (press fit)    |

## Assembly

1. **Inserts.** Press the 4 heat-set inserts into the back shell's rail tops with a soldering
   iron (about 230 °C for PETG). They should sit flush with the rim.
2. **Pre-wire, on the bench.**
   1. Solder the PH2.0 socket to the module's B+/B−.
   2. Solder OUT+ to the switch's middle pin, and one outer switch pin to the red lead of the
      K10 plug.
   3. Solder OUT− to the black lead.
   4. Heat-shrink every joint.
   5. Check both PH2.0 polarities with a multimeter (see above).
3. **Switch.**
   1. Put the switch in its pocket (lower right inside the back shell) with the lever through
      the slot.
   2. Fix it with a drop of hot glue on the body. Keep glue out of the lever.
4. **Charge module.**
   1. Slide the module into its pocket, USB-C first, into the top-edge opening.
   2. Its bottom edge rests against the stop wall.
   3. Fix it with double-sided foam tape on the two ledges. Plugging a cable pushes the board
      against the stop, not off the ledges.
5. **Battery.**
   1. Lay a 0.5–1 mm foam pad on the bay floor.
   2. Insert the cell with its leads at the right-hand end. Route the leads up the right-hand
      wire channel and plug them into the module's socket.
   3. Route the K10 lead the same way. It must reach the K10's BAT IN, which sits right of
      centre on the board's back (x 12.5–20.3, y −13…−5 mm in model coordinates). Its plug
      enters from the right edge.
6. **Retainer.** Place the retainer plate and drive the 4 M2 × 6 screws until snug. The plate
   must not press the cell.
7. **Button caps.** Drop both caps into their holes from the inside, head outward.
8. **Board.**
   1. Plug the K10 lead into BAT IN.
   2. Lower the K10, screen up, onto the support lips: buttons toward the caps, USB-C toward the
      top openings.
   3. Make sure no wire lies between the lips and the PCB.
9. **Close.** Put the front shell on and drive the 4 M2 × 8 countersunk screws from the front.
   Tighten gently.
10. **Test.**
    1. Switch on: the screen and LEDs should come up.
    2. Press A and B: each cap should click its switch.
    3. Plug a cable into **CHG**: the module's LED shows charging. The LED's visibility from
       outside is not designed for.
    4. The K10's own **USB** port is for programming and power only. It does not charge the
       cell.

**Not reachable from outside (by design):**

- **RST:** on battery, the power switch does the same job.
- **BOOT:** only needed to flash new firmware. Open the case to reach it. Uploading code from
  Thonny doesn't need BOOT.
- **Left-edge PH2.0 ports (I2C, P0/P1) and the edge connector:** covered for portability. Add
  cut-outs in the build script if you need them.

**microSD:** the card is reached through the right-side slot. Use a pen tip or toothpick to
push-eject it.

## Kickstand option

An alternative to the cradle: print `k10_kickstand_back_shell.stl` instead of
`k10_back_shell.stl`, plus `k10_kickstand_leaf.stl`. Everything else is the same as the
standard case: front shell, caps, retainer, electronics and assembly.

**How it works**

- **Leaf:** 44 × 73.7 mm, 2.6 mm thick (45.4 mm across the stub axles). When folded it lies
  flat on the back, adding 2.6 mm to the depth over that area (30.35 mm in total). It covers the
  camera port when folded; VibeOS doesn't use the camera.
- **Clip-in hinge, no pin and no glue:** the leaf's knuckle sits in a slot in the back wall,
  above the camera, on a hinge axis 2.1 mm inside the back face.
  - The two ends of the knuckle are separate lugs on spring arms. Slits about 17 mm long
    through the leaf free each arm, 3 mm wide.
  - Each lug carries a stub axle: Ø2.4 mm, a 0.7 mm cylinder and a 45° cone. The stubs turn in
    Ø2.6 mm blind holes in the slot's side walls.
  - The slot's side walls have a 0.8 mm 45° lead-in at the back face. Pushing the leaf in
    presses both stubs inward by about 1.1 mm until they snap into their holes.
  - The arms bend in the leaf's plane, along the layers, at about 2 % strain (estimated for
    PETG; not tested).
  - Nothing sticks out of the back face, so the shell still prints back-down without supports.
    The slot's roof is a 5.5 mm bridge.
- **Hard stop at 45°:** the leaf's top end is cut at 45°. When open, it lands flat on the slot's
  wall, so the device and leaf act as one rigid body. No friction is needed at the hinge or the
  foot.
- **Angle: the screen leans back 30°, not the cradle's 20°.**
  - On a kickstand the case rests on its bottom-back edge, and this case is 28 mm deep.
  - At 20° the centre of mass would sit almost directly above that edge. A push of about 4°
    would tip it onto the screen.
  - At 30° it takes about 14° to tip forward and about 49° to tip backward.
  - These figures come from an estimated centre of mass. It assumes 35 g of board, a 38 g cell
    and PETG parts at about 55 % effective density, 113 g in total. None of it was weighed.
- **Foot:** the end of the leaf is cut so its face sits flat on the desk. The foot carries about
  18 % of the weight; the case edge carries the rest.
- **Closed in a bag:** a 6 × 2 mm magnet in the leaf's foot pairs with one in the back shell.
  - The hinge turns freely, so without the magnets the leaf would flap open.
  - Both magnets press into Ø6.1 mm pockets.
  - Each pocket's 0.6 mm floor faces the other magnet, so their attraction pushes each magnet
    into its pocket rather than out. No glue is needed.
  - The shell magnet goes in from inside the case, into a boss below the battery bay. The leaf
    magnet goes in from the leaf's outer face.

**Printing**

- **Kickstand back shell:** same settings as the standard back shell. The new overhangs are the
  slot roof (a 5.5 mm bridge), the tops of the two Ø2.6 mm stub holes and the 45° lead-ins.
- **Leaf:** prints outer face down, with the knuckle on top and no supports.
  - The magnet pocket opens on the bed side, under a 0.6 mm (3-layer) roof.
  - The stub axles are short sideways pegs, 1.4 mm long, with nothing under them. Most
    printers manage that without supports.
  - Use PETG, 100 % infill or at least 5 perimeters. PLA's arms are more likely to crack.
- **Magnet pockets:** if your printer makes holes oversize and a magnet falls out, print with
  −0.05 mm horizontal expansion for holes. Or add a strip of tape around the magnet. Glue isn't
  needed.

**Assembly**

1. **Shell magnet, with the case open** (any time before the board goes in): press one magnet
   into the pocket inside the back shell, below the battery bay.
2. **Leaf magnet:** let a second magnet snap onto the shell magnet through the back wall. Mark
   its outer face, then press it into the leaf's pocket with that face out. They now attract.
3. **Clip the leaf on** (any time, also after the case is closed):
   1. Hold the leaf folded, knuckle toward the slot, and push it straight into the slot.
   2. Both stubs click into their holes.
4. **Check.** The leaf should swing freely from flat to its stop at 45° and snap shut on the
   magnets.
5. **Removing it:**
   1. Open the leaf.
   2. Pinch the two hinge arms toward each other: thumb on the leaf's left edge, a fingernail in
      the slit right of the right-hand arm.
   3. Lift the leaf out.

**Limits:**

- There is one fixed angle. To change it, edit `KS_LEAN` (desk angle) or `KS_OPEN` (stop) in
  the build script: the foot cut and the stop follow.
- The stop face is 28 mm wide and about 2.1 mm deep, in PETG layers loaded in compression.
  Leaning on the device hard while it stands could still break the slot wall.

## Carabiner variant (optional)

An alternative back shell, `stl/k10_carabiner_back_shell.stl`, with a D-shaped eye on the top
edge so the device clips onto a bag strap or belt loop with a small carabiner. Print it instead
of `k10_back_shell.stl`; every other part, the screws and the assembly are unchanged. Below the
top face it is identical to the normal back shell (checked vertex for vertex).

`build_carabiner_back()` in `build_enclosure.py` builds it as `Carabiner_Back_Shell`, in the same
place as `Back_Shell`. `render_previews.py` renders previews 11–12 and exports its STL. The
saved `k10_enclosure.blend` doesn't contain it: run the build script to get it.

**The eye**

- Centred on the device (x −0.48), so the device hangs level. The arch is round, so the
  carabiner slides to its top and stays there.
- Slot: 12 mm wide, 7.5 mm high at the centre, 6 mm deep. That fits a carabiner rod up to
  about 6 mm.
- Bar around the carabiner: 5 × 6 mm. The carabiner's gate must open at least 5 mm and its
  inside must be wider than 6 mm, which most mini carabiners (about 40–50 mm long) meet.
- It sticks out 13 mm above the top edge; the part is 101.4 mm long instead of 88.4.
- It sits in the bottom 6 mm of the back shell (the back face side), between the lanyard
  channel and the "CHG" label. It stays below the K10 USB-C opening, the "USB" label and the
  charge-port recess, so all three are unchanged. The charge port is free to use while the
  device hangs. The K10 USB-C port is directly below the carabiner: a plug may fit beside a thin
  carabiner (about 3 mm of space in the model), but you'll probably need to unclip to program
  the board.
- The lanyard channel stays. It's clear of the eye and gives a second option (wrist strap or
  backup tether), and keeping it means the shell is unchanged elsewhere.

**Printing**

- The same orientation and settings as the back shell: back down, no supports. The eye lies
  flat on the bed and adds about 140 mm² of bed contact.
- The slot runs straight up, so there is no bridge. Its walls are vertical. The edges have 45°
  chamfers (1.0 mm outside, 0.6 mm on the slot), which also blunt the edge the carabiner
  rubs on. The checker found no new faces steeper than 45°.
- Use at least 4 perimeters. The bar is 5 mm wide, so 4 perimeters per side make it almost
  solid PETG. 100% infill for the eye region (a modifier volume) is a cheap extra.

**Why it is strong enough**

- **Layer lines are not pulled apart.** The device hangs from the eye, so the load runs along
  +Y. In print orientation that is in the layer plane: each layer of the bar, the legs and the
  root is one continuous loop of extrusion, carrying load along the filament. FDM parts are
  weakest across layers, and no layer interface is in tension under a hanging load.
- **The load goes straight into the back plate.** The eye is in the same layers as the 2 mm
  back plate and the 2.4 mm top wall it joins, so the load flows within each layer into the
  plate and walls. An eye at mid-height, or one on the back face, would hang off layer bonds.
- **Wide root, no sharp corners.** The eye's base is 26 mm wide and is sunk 2.2 mm into the
  top wall. Each leg is 5 mm wide, with 2 mm concave fillets where the outside meets the top
  face and 1.5 mm fillets in the slot corners, where the legs would otherwise crack first.
- **Estimate (hand calculation, not tested):**
  - The device weighs about 150–170 g: printed parts about 45–65 g, 103450 cell about 40 g,
    and the K10 board, charge module and wiring assumed at about 60 g.
  - The weak point is bending at the crown of the arch, M ≈ 0.32·P·R with R = 8.5 mm.
    The section modulus is 25 mm³.
  - With PETG taken as 30 MPa in the layer plane (well below datasheet values, to allow for
    FDM), the crown yields at roughly 250–300 N. That is about 25–30 kgf, or roughly 150 times
    the device's weight.
  - The legs (2 × 30 mm²) and the root are stronger than the crown.
  - A sideways pull (the strap pulling the device away from the bag) bends the eye across its
    6 mm thickness. That stress still runs along the layers, with only shear between them.
- **What it is not for:** climbing or load-rated use. The weak case is a sharp snag or twist
  that pries the eye; PETG bends before it snaps, which is why PETG and not PLA.
- **How it hangs:** the eye is on the back side of the case, behind the centre of mass. The
  device hangs with its screen tipped up by a few degrees (about 8° estimated), and its back
  rests against the bag.

## Measurements: sourced vs assumed

All board geometry was measured from **DFRobot's official K10 3D model** (`DFR0992_STL.stl`).
It is linked from the
[K10 STEP/schematic page](https://www.unihiker.com/wiki/K10/HardwareReference/hardwarereference_stepschematic/).
The model is DFRobot's file and is **not included in this repo**. To see the board in the
`.blend`, import that STL into a collection named `K10_Reference`.

The published 2D drawing gives only 51.60 × 83.00 mm and one 14.1 mm callout. The model matches
the 14.1 mm callout: the round part on the back is 14.1 mm from the USB edge.

**Measured from the model:**

| Feature                    | Value (model frame: +Y = USB-C edge, +X = button side, +Z = screen)         |
| -------------------------- | --------------------------------------------------------------------------- |
| PCB outline                | 51.40 × 83.00 × 1.6 mm (x −26.18…25.22, y ±41.5, z 1.02…2.63)               |
| Overall envelope           | 52.42 × 83.00 × 10.90 mm (published: 51.6 × 83 × 11)                        |
| Front stack                | screen frame top z 6.35; top-strip parts ≤ z 3.68; edge pads z 2.65         |
| Back side                  | lowest part z −4.55 (side-entry PH2.0); camera lens z −3.97                 |
| Screen active area         | 43.2 × 57.6 mm, x −22.1…21.1, y −30.85…26.75                                |
| Buttons A / B (side)       | actuator centres y 28.49 / 15.49, z −0.83, face at x 26.21 (2.88 × 1.37 mm) |
| USB-C                      | x −4.95…3.99, z −2.18…2.02, flush with the top edge                         |
| MEMS mics                  | (−0.38, 39.43) and (23.03, 39.43), front                                    |
| Light / temp-hum sensors   | 2 × 2 mm at (9.54, 39.39), 3 × 3 mm at (15.98, 39.42)                       |
| RGB LEDs                   | 3 reverse-mount LEDs in a PCB slot x −8.9…8.2, y −34.2…−31.4                |
| Camera                     | lens centre (−0.48, 18.70), back                                            |
| Speaker                    | 15.5 × 19.5 mm, x −25.9…−10.4, y −31…−11.6, back, faces −Z                  |
| microSD                    | socket x 10.6…25.1, y −30.6…−15.9, card enters from +X                      |
| BAT IN (PH2.0, side entry) | x 12.5…20.3, y −13.1…−4.9, plug enters from +X                              |
| RST / BOOT (back)          | (23.52, 36.20) / (9.71, 13.69)                                              |
| Mounting holes             | **none** on the board (also none published). The case clamps the PCB edge.  |

**Not published and not measurable, so margins were added:**

- **PCB width:** the model is 51.40 mm, the drawing says 51.60 mm. With 0.3 mm modelled
  clearance, a 51.6 mm board still has 0.2 mm per side.
- **Board stack height:** the clamp gap is 0.1 mm nominal, front and back. If your board
  rattles, add a 0.5 mm foam strip under the bezel.

**Assumed (no datasheet used):**

- **Battery:** sized from its cell code.
- **TP4056 module:** 28 × 17 mm, USB-C centred, PCB 1.6 mm, USB-C top 3.3 mm.
- **SS12D00 switch:** body 8.6 × 3.6 × 3.5 mm, 4 mm lever, 2 mm travel.
- **M2 insert:** 3.2 mm OD.
- **Weight:** not published; one retailer listing says 90 g (unverified).
- **Measure these parts and change the parameters** at the top of `build_enclosure.py` if
  yours differ.

## Design notes and credits

Ideas were taken from these projects (no geometry was copied; everything was modelled from
scratch):

- **CosmicBee, "Unihiker K10 3D Printed Case" (DFRobot community, PETG):** printed button caps
  instead of open holes; snap fits wear.
- **Maker Brains, "AI Buddy" (MakerWorld / GitHub):** the closest precedent. It has a LiPo with
  a charge board, M2 screws and printed button plungers.
- **s199, "Unihiker K10 Cases + Dock" (MakerWorld):** the separate dock idea. A user's request
  for reset access led to the power switch doing double duty here.
- **CyB3rn0id, "Unihiker M10 enclosure for HMI Gauge" (MakerWorld):** its cradles at 6°, 20°
  and 30°. The 20° one was stable without magnets and the 30° one tipped, hence 20° here.
- **DFRobot FIT1020 protector case:** official back cover, a single M3 screw.

Other choices:

- **Cradle or kickstand:**
  - The cradle adds nothing to the handheld and holds 20°. It has a non-slip base.
  - The kickstand travels with the device and clips on and off. It costs 2.6 mm of depth and
    two magnets, and needs a steeper 30° to stay upright.
  - The kickstand's hinge sits inside the back wall, so neither option needs supports.
- **Camera port:** a 40° cone through the 15 mm-deep back. The camera's 80° field of view will
  vignette. VibeOS doesn't use the camera.
- **Speaker:** it faces into a 3.8 mm air gap above the retainer, venting through the left
  grille. This was not acoustically tested.

## Files and regeneration

- `k10_enclosure.blend`: the scene `K10_Enclosure`, with all parts (including the kickstand
  option) plus placeholder blocks for the battery, module and switch. It does not contain the
  board model. The two back shells occupy the same place; hide one to see the other. The
  carabiner back shell is not in the saved file; the build script adds it in the same place.
- `build_enclosure.py`: parametric build of every part, run inside Blender 5.3. It uses the
  Manifold boolean solver and writes to the `K10_Enclosure` scene only.
- `render_previews.py`: renders `previews/*.png` and exports `stl/*.stl`. Set `K10_DIR` to this
  folder first.
- `render_hero.py` and `k10_hero.blend`: the Cycles marketing renders in `docs/media/` (own scene
  `VibeOS_Hero`; a stand-in board, not DFRobot's model). See
  `docs/design/blender-render-notes.md`.

```python
K10_DIR = "<repo>/hardware/k10-enclosure"
exec(open(K10_DIR + "/build_enclosure.py").read())
exec(open(K10_DIR + "/render_previews.py").read())
```

## Verification

**Checked in Blender:**

- Every part is a single closed manifold shell: 0 non-manifold and 0 boundary edges after
  welding coincident vertices.
- The exported STLs were re-checked outside Blender: every edge is shared by exactly two
  triangles with opposite winding, and the volume is positive.
- No overlap between the parts and DFRobot's board model, or the battery, module and switch
  placeholders. Board vertices were tested against every part and part vertices/edges against
  every board component, using ray-parity inside tests.
- Print-orientation overhangs (see Printed parts).
- **Kickstand option:**
  - Both new parts are manifold, single shells.
  - The kickstand back shell has the same contact points with the board model and placeholders
    as the standard back shell. DFRobot's PCB mesh is not closed (1,788 open edges), so the
    inside test flags a few points at the PCB's underside plane. All of them sit at z ≤ 1.0,
    below the PCB, which starts at z 1.02.
  - Seated stubs clear their holes by 0.1 mm or more.
  - Swing: the leaf was rotated about the hinge axis from 0.5° to 44° in steps. There was no contact
    with the shell (triangle-overlap test plus vertex inside tests).
  - Stop: from 45° on, the only contact is at the stop wall (y 36.8–37.3, z −19.3…−15.9), so the
    stop works in the model.
  - The foot face lies flat on the desk at 30° (both foot edges at height 0).
- **Carabiner variant:**
  - Manifold, a single shell; the exported STL was re-checked outside Blender.
  - Below y 42 it is identical to the standard back shell, vertex for vertex.
  - No board-model or placeholder vertex is inside it (ray-parity, 3 directions, majority).
  - No new faces steeper than 45° in print orientation; the slot needs no bridge.

**Not verified:**

- Not test-printed.
- Not fitted on a real K10. The fit relies on DFRobot's model matching the board.
- Battery, charge-module and switch sizes are from listing titles and typical parts.
- No current measurements; runtimes are estimates.
- Not tested: LED visibility through the front window, speaker loudness through the side
  grille, button feel, and cradle stability with a real device.
- Kickstand: the stability margins use an estimated centre of mass. Not tested:
  - the clip-in force;
  - arm durability over repeated clipping;
  - magnet press fit;
  - hinge wear;
  - stop strength;
  - magnet hold;
  - whether the foot slides on a smooth desk.
- Carabiner: the eye has not been printed or load-tested, and was not tried with real
  carabiners. The strength figures are hand estimates. The fit in the desk cradle was not
  checked in Blender: the cradle holds only the lower half of the device, so the eye should
  not interfere.
