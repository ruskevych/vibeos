# K10 all-in-one enclosure: research notes (VOS-071)

What was looked up before modelling, what it decided, and what was rejected. The design itself
is in [README.md](README.md). Board dimensions come from DFRobot's STEP model and the
`k10-enclosure` measurements; they are not repeated here.

## 1. Stand and clip in one case

**Comparables:**

- **OtterBox Defender holster.** The clip is a separate holster. Reviews report the plastic pivot
  pin as the part that fails.
- **Spigen kickstand cases:** a thin leaf on a small hinge that is weak in portrait.
- **Rokform:** a magnet plus a twist-lock mount, a separate accessory.
- **Peak Design SlimLink:** magnets snap it into place (soft lock), then a mechanical latch holds
  it (hard lock). Magnets alone are not trusted to carry load.
- **Flipper Zero silicone case:** a carabiner through a moulded loop.
- **M5StickC watch kit:** a strap through slots.
- **Playdate cover:** a magnetic folio.
- **Nite Ize DoohicKey / S-Biner SlideLock:** small wire or stamped carabiners with a gate lock.

**Print-in-place and pinned hinges:**

- Print-in-place joints need 0.3–0.6 mm clearance, and they come out loose or fused depending on
  the printer.
- A separate pin is more repeatable. A filament pin is common (~2.1 mm holes). A steel rod is
  stiffer and does not wear.

**PETG flexures:**

- Prusament PETG: yield elongation 3.5–3.7 %, E 1.7–1.8 GPa.
- Cantilever snap strain is ε = 1.5·t·δ/L².
- Use about 60 % of yield strain for repeated flexing, and halve that when the bend crosses
  layer lines.

**Decisions:**

- **One part does stand, clip and magnet carrier:** a back leaf on a 2 mm steel pin, which is
  stiffer and more repeatable than print-in-place.
- **The stand has a hard stop.** The knuckle end face lands flat on a wall of the hinge block at
  55.15°, which gives a 30° screen lean. The foot is cut on the desk plane.
- **The clip is a tongue cut into the leaf**, bending in the layer plane, so the strain is not
  across layers.
- **The leaf is T-shaped.** A first version had full-length side rails next to the tongue. The
  strap preview showed the flaw: a belt or strap could not pass, because the rails lie flush on
  the shell. The rails now stop 8 mm below the tongue root.
- **The leaf is locked by magnets, not by the hinge.** The clip's force on the tongue tries to
  swing the hinged leaf open, so the leaf needs a lock. As with SlimLink, the leaf's ring discs
  sit on steel washers in the shell (the soft lock).
  - There is no mechanical hard lock. The back wall is 1.6 mm with the battery right behind it,
    so there is no room for one. This is the main open risk.
  - README §Clip and leaf lock has the force estimates.
- **Printed carabiners are not load-bearing**, so there is a tunnel for a real metal carabiner
  instead of a printed hook.

## 2. Keys

- **K10 facts.** Keys A and B are side-actuated tact switches on the right edge, on XL9535
  expander pins P14 and P02. The case only has to press them.
- **Decisions:**
  - **Flexures, not loose caps.** The tongues are cut into the wall, with 45° bottom slits so
    they print without support.
  - **Different by touch:** A has a round dish, B has a long pill with ridges.
  - **Hard to press by accident:** both sit in 45° wells below the wall surface, with a divider
    between them. The leaf is on the back, so clipping or standing never loads the right wall.
  - **Force and stops.** The pads sit off-centre toward the tips to keep the force around
    2.3–3.5 N (estimate). There is no overtravel stop, so the switch takes the end force.
    Untested risk.

## 3. Vibration motor

**K10 pins, from the schematic and wiki:**

- The PH2.0 ports are **J4 = P0 (GPIO1), 3V3, GND** and **J5 = P1 (GPIO2), 3V3, GND**.
- **J2** is I2C: SDA, SCL, GND, 3V3, with 10 k pull-ups.
- Everything is 3.3 V; there is no 5 V on the ports.
- P0 and P1 are the only free native GPIOs, so the only PWM-capable ones. The other P pins go
  through the XL9535 expander.

**I2C addresses in use:**

- XL9535: 0x20
- AHT20: 0x38
- LTR-303: 0x29
- SC7A20H: 0x19
- ES7243E: 0x15 (unconfirmed)
- The DRV2605L's 0x5A is free.

**MicroPython:** DFRobot's `unihiker_k10` module has `pin(n).write_digital()` and
`write_analog(value, freq)` (wiki examples). `machine.PWM` on these pins is unverified.

**Power:**

- A JW3651 buck-boost regulator supplies 3V3.
- The board draws about 200 mA.
- A coin ERM adds 80–100 mA.

**Motors:**

| Motor           | Size         | Drive           | Current   | Fit                  |
| --------------- | ------------ | --------------- | --------- | -------------------- |
| 1027 coin ERM   | Ø10 × 2.7 mm | 3 V DC          | 80–100 mA | **chosen**           |
| 1030 coin ERM   | Ø10 × 3.0 mm | 3 V DC          | ≤ 100 mA  | fits the same cradle |
| PMD C08-005 LRA | Ø8 × 3.3 mm  | 1.8 V AC 235 Hz | 75 mA     | needs an LRA driver  |

The 1027 starts at ≤ 2.3 V.

**Drivers:**

- **Discrete low-side N-MOSFET** (AO3400A, logic-level at 3.3 V), with a gate pull-down and a
  flyback diode across the motor. This is Precision Microdrives' recommended discrete ERM
  circuit.
- **DRV2605L** (TI): ERM and LRA, a waveform library, I2C at 0x5A, 3–5 V. The Adafruit #2305
  breakout is 25.8 × 17.8 × 4.6 mm. The only free strip in the case (below the battery bay) is
  ~14 mm tall, so it **does not fit**.

**Decisions:**

- An ERM on a MOSFET, driven from P0.
- The motor is mounted to the shell floor on foam, not to the PCB:
  - the case vibrates as one piece;
  - the K10's connectors do not get hammered;
  - the foam stops the motor buzzing against the plastic.
- **Firmware is a separate task, VOS-072.**

## 4. Magnets

**Is anything on the K10 magnet-sensitive?**

- **No magnetometer.** The motion sensor is an SC7A20H accelerometer. Static magnetic fields do
  not affect MEMS accelerometers (ST community; ADI on ADXL345).
- **Speaker:** about 20 mm from the ring (speaker at z ≈ −1, ring discs at z ≈ −20.7), and on
  the other side of the PCB.
- **microSD and LiPo:** neither is affected by small neodymium magnets (supermagnete safe
  distances, DIYPhotography test).

**Apple Accessory Design Guidelines §41 (MagSafe):**

- **Ring size:** the accessory ring is OD 54.10 mm and ID 46.00 mm, in 8 segments.
- **Poles:** each segment has two radial poles, 1.175 mm wide each. Toward the device the
  accessory shows an outer N and an inner S, so an iPhone shows the opposite (fig. 41-8).
- **Depth and force:**
  - magnets 1.1 mm thick;
  - magnet face 0.85 ± 0.05 mm below the surface;
  - pull-off force 650–1510 gf.
- **Orientation:** a separate 6 mm wide orientation magnet sits 31–50 mm below the ring centre.

**Off-the-shelf rings:**

- aftermarket MagSafe magnet rings: 54 × 46 × 1.5/2.5 mm and 56 × 46 × 1.5 mm;
- steel "MagSafe sticker" rings: about 55 × 45 × 0.55 mm.

**Disc pull to a steel plate (supermagnete, first4magnets):**

| Disc      | Grade | Pull    |
| --------- | ----- | ------- |
| 6 × 2 mm  | N45   | 0.74 kg |
| 6 × 3 mm  | N45   | 0.99 kg |
| 8 × 2 mm  | N45   | 1.1 kg  |
| 10 × 2 mm | N42   | 1.3 kg  |
| 10 × 3 mm | N52   | 2.3 kg  |

- 4 × 2 mm N52 discs are roughly 0.4–0.6 kg each.
- Pull falls off steeply with the air gap.
- Pockets need +0.1–0.3 mm clearance and glue.

**Decisions:**

- **A pattern, not a ring.** A full aftermarket ring can't be used: the leaf's slits and the
  camera keyhole cut through the ring band. Instead there are 13 radial pairs of 4 × 2 mm N52
  discs on the Apple ring diameter: inner discs at r 22.5 with N out, outer at r 27.5 with S out.
  - This copies the pole pattern an iPhone presents, so the case acts like a phone back.
  - It holds well on steel: fridge, whiteboard, a steel plate.
  - Mating with real MagSafe accessories is likely weaker than with an iPhone, and unverified.
    There is no orientation magnet.
- **Disc size:** 4 × 2 mm fits a 2.6 mm leaf and leaves a 0.6 mm skin on the outer face (Apple
  uses 0.85 mm).
- **Washers in the shell lock the leaf.** Eight M4 steel washers in the back shell, under the
  leaf body's discs.
  - They also act as back iron for those discs.
  - The two 6 × 2 foot magnets of the first version were dropped.

## 5. Extras: kept and rejected

**Kept:**

- **Carabiner and lanyard tunnel.** People ask for "clip it to my bag" more than anything else.
  An L-channel round a bar keeps the load in the layer plane. It replaces the plain lanyard hole
  of `k10-enclosure`.
- **MagSafe-pattern ring.** It mounts the device on any steel surface or MagSafe stand without
  tools, and the same discs lock the leaf.
- **Camera keyhole in the leaf**, so the camera works in every leaf position.
- **Thumb notch** in the bottom-back edge, to lift the tongue tip when clipping on.

**Rejected:**

- **TPU bumper band.** It would cover the side features: keys, switch, speaker, microSD. It also
  means a second material and a print change.
- **Hidden SIM/reset pick.** The K10 has no SIM, and its RST/BOOT buttons are under the charge
  module.
- **RST/BOOT pinholes:** blocked by the charge module and battery; the power switch already
  resets.
- **Charge-LED light pipe.** The LED position on the generic TP4056 module varies between
  sellers, so a pipe could miss it.
- **Cable wrap / cord hooks:** bulk for little gain on a 64 mm device.
- **1/4"-20 tripod insert.** It needs ~6 mm of solid depth, which the back wall does not have
  over the battery, and the magnet ring covers phone mounts.
- **Print-in-place hinge:** less repeatable than a steel pin (see §1).

## Sources

**K10:**

- UNIHIKER K10 wiki: https://www.unihiker.com/wiki/K10/
- Hardware specs: https://www.unihiker.com/wiki/K10/HardwareReference/hardwarereference_specs/
- Step model and schematic page: https://www.unihiker.com/wiki/K10/HardwareReference/hardwarereference_stepschematic/
- DFRobot product page: https://www.dfrobot.com/product-2904.html
- DFRobot wiki: https://wiki.dfrobot.com/dfr0992-en/
- Schematic PDF: https://dfimg.dfrobot.com/wiki/24709/DFR0992-EN_unihiker-k10_schematics_V1.0.pdf
- STEP model (not redistributed here): https://dfimg.dfrobot.com/wiki/24709/DFR0992-EN_unihiker-k10_stpfile_V1.0.zip
- MicroPython examples: https://www.unihiker.com/wiki/K10/Examples/examples_mpy/
- ESP32-S3 datasheet: https://documentation.espressif.com/esp32-s3_datasheet_en.pdf
- JW3651 regulator datasheet: https://uploadcdn.oneyac.com/attachments/files/brand_pdf/joulwatt/78/A2/Joulwatt-JW3651.pdf
- DFRobot community case: https://community.dfrobot.com/makelog-318849.html

**Haptics:**

- Discrete ERM driver circuits: https://www.precisionmicrodrives.com/discrete-driver-circuits-for-vibration-motors
- Precision Microdrives AB-014: https://www.precisionmicrodrives.com/ab-014
- TI DRV2605L: https://www.ti.com/product/DRV2605L
- Adafruit DRV2605L breakout: https://www.adafruit.com/product/2305
- Adafruit DRV2605L guide: https://learn.adafruit.com/adafruit-drv2605-haptic-controller-breakout.md?view=all
- 1027 motor datasheet: https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/5564/JYC1027.pdf
- 1030 motor datasheet: https://lcsc.com/datasheet/lcsc_datasheet_2411121101_KOTL-C1030B517F_C2894727.pdf
- Pelonis coin motors: https://catalog.pelonistechnologies.com/item/coin-vibration-dc-micro-motors/pt1034-03-15-coin-vibration--dc--micro-motors/pt1027-00-10
- Farnell datasheet: https://www.farnell.com/datasheets/4020640.pdf

**Magnets:**

- Apple Accessory Design Guidelines (§41 MagSafe): https://developer.apple.com/accessories/Accessory-Design-Guidelines.pdf
- supermagnete 6 × 2 disc: https://www.supermagnete.de/eng/disc-magnets-neodymium/disc-magnet-6mm-2mm_S-06-02-N
- supermagnete safe distances: https://www.supermagnete.de/eng/faq/What-is-the-safe-distance-that-I-need-to-keep-to-my-devices
- first4magnets N52 disc: https://www.first4magnets.com/product/n52-neodymium-disc-magnet-3-8-in-dia-x-1-16-in-thick-287lbs-pull-19344
- first4magnets safety: https://first4magnets.com/tech-centre/health-and-safety-information
- ST community, magnets and MEMS accelerometers: https://community.st.com/mems-sensors-48/influence-of-magnetic-fields-in-mems-accelerometers-6157
- ADI on ADXL345 magnetic interference: https://ez.analog.com/mems/w/documents/4215/adxl345-magnetic-interferance
- DIYPhotography, magnets and SD cards: https://www.diyphotography.net/no-magnets-wont-kill-your-sd-cards-even-really-powerful-ones/
- Total Element 54 × 46 ring: https://totalelement.com/products/54-x-46-x-2-5mm-magsafe-neodymium-rare-earth-magnet-phone-attachment-ring-assembly-with-alignment-magnet-5-pack
- Total Element 56 × 46 ring: https://totalelement.com/products/56-x-46-x-1-5mm-magsafe-neodymium-rare-earth-magnet-phone-attachment-ring-assembly-4-pack
- Steel ring sticker: https://kraftgeek.com/products/universal-metal-ring-sticker
- Prusa forum, inserting magnets: https://forum.prusa3d.com/forum/how-do-i-print-this-printing-help/how-to-safely-insert-magnets-into-a-print
- Bambu forum, magnet sockets: https://forum.bambulab.com/t/ways-to-optimise-a-magnet-socket/205493

**Printing, hinges, snaps:**

- Prusament PETG data sheet: https://cdn.shopify.com/s/files/1/1745/6181/files/prusament-petg-v0-technical-data-sheet.pdf
- Fictiv snap-fit guide: https://www.fictiv.com/articles/how-to-design-snap-fit-components
- UL Prospector snap fits: https://ulprospector.ul.com/1248/snapfit-3/
- Snapmaker on printed hinges: https://www.snapmaker.com/blog/3d-printed-hinges/
- Snapmaker print strength test: https://www.snapmaker.com/blog/3d-print-strength-test/
- JLC3DP print-in-place hinges: https://jlc3dp.com/blog/print-in-place-hinge
- QIDI on loose hinge pivots: https://qidi3d.com/en-br/blogs/print-lab/fix-loose-3d-printed-hinge-pivot-points
- UAL clearance and tolerance: https://wiki.cci.arts.ac.uk/books/digital-fabrication-lab/page/design-the-clearance-and-tolerance
- Printables filament hinge: https://www.printables.com/model/1206419-am4-case-filament-hinge
- MatterHackers filament strength testing: https://matterhackers.com/news/filament-strength-testing

**Comparables:**

- OtterBox holster: https://www.cdw.com/product/otterbox-iphone-16-holster-defender-series-xt/8515316
- Rokform case: https://www.rokform.com/products/rugged-case-iphone-12-12-pro
- Rokform review: https://the-gadgeteer.com/2021/12/20/rokform-rugged-iphone-13-pro-case-review-making-a-strong-case-for-magnets
- Peak Design review: https://shotkit.com/mobile-peak-design-review/
- Flipper Zero case with carabiner: https://www.tindie.com/products/circuit_circus/flipper-zero-silicone-case-grey-with-carabiner/
- M5Stack watch kit: https://docs.m5stack.com/en/accessory/Stick_Watch_Accessory_Kit
- Playdate cover: https://play.date/cover
- Nite Ize S-Biner SlideLock: https://www.rei.com/product/168333/nite-ize-s-biner-slidelock-dual-carabiner?sku=1683330001
- Kickstand case roundup: https://techyorker.com/17-best-kickstand-cases-for-samsung-galaxy-s26-ultra-in-2026/
