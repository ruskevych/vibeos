# Parametric build script for the VibeOS K10 "all-in-one" enclosure (VOS-071).
#
# One case that does everything: a full-back leaf that is the desk kickstand, has a spring
# belt/bag clip cut into it and carries a MagSafe-pattern magnet ring; a carabiner/lanyard tunnel
# through the top edge; flexure keys for A and B; a slide-in cradle for a coin vibration motor.
# Design notes and sources: RESEARCH.md. Print and assembly: README.md.
#
# Headless (no GUI needed):
#     /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
#         --python hardware/k10-allinone/build_allinone.py
# or inside a running Blender (e.g. the Blender MCP):
#     exec(open("<repo>/hardware/k10-allinone/build_allinone.py").read())
# It (re)builds the scene "K10_AllInOne" and never touches other scenes. Optional: set the
# environment variable K10_REF_STL to DFRobot's DFR0992 board model (STL, not in this repo) to
# run the board clearance check as well.
#
# Coordinate frame = DFRobot's official K10 3D model, the same frame as hardware/k10-enclosure:
#   X = board width (+X = side with keys A/B), Y = board length (+Y = USB-C edge), Z = thickness
#   (+Z = screen side). 1 unit = 1 mm. Values marked [M] were measured from that model (see
#   ../k10-enclosure/README.md), [A] are assumed parts. Everything else is design choice.

import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SCENE = "K10_AllInOne"
PARTS = "AIO_Parts"
TMP = "AIO_Cutters"
HW = "AIO_Hardware"

# ---------------------------------------------------------------- envelope
XL, XR = -32.48, 31.52  # case outer X; PCB centre x -0.48 [M]
X0 = (XL + XR) / 2  # -0.48, case centre line
YB, YT = -44.2, 44.2  # 88.4 mm tall
ZF = 8.45  # front face (screen recessed 2.1 mm)
ZS = 1.0  # split plane = PCB underside z 1.02 [M]
FLOOR = -17.3  # inner floor of the battery bay
SHELL_T = 1.6  # back plate of the back shell (the leaf covers it)
ZK = FLOOR - SHELL_T  # -18.9 back face of the back shell
LEAF_GAP, LEAF_T = 0.25, 2.6
LEAF_IN = ZK - LEAF_GAP  # -19.15 leaf inner face
ZB = LEAF_IN - LEAF_T  # -21.75 overall back: 30.2 mm thick in total
R_OUT = 6.0  # plan corner radius
C_FRONT, C_SPLIT, C_REV = 1.5, 0.4, 0.6  # 45-degree chamfers: front edge, split line, back edge
C_LEAF_OUT, C_LEAF_IN = 1.2, 0.4

# ---------------------------------------------------------------- board [M] (same as ../k10-enclosure)
TRAY = (-26.48, 25.52, -41.8, 41.8)  # PCB outline + 0.3 clearance
SCREEN_WIN = (-22.5, 21.5, -31.25, 27.15)
SENSOR_SLOT = (-19.5, 24.8, 37.3, 40.9)  # 2 mics, light sensor, AHT20
LED_WIN = (-10.0, 9.0, -36.3, -33.2)
SCREWS = [(-29.48, 39.5), (28.52, 39.5), (-29.48, -39.5), (28.52, -39.5)]
BTN = {"A": 28.49, "B": 15.49}  # side-switch actuator centres y; face x 26.21, z -1.51..-0.14
BTN_Z = -0.825
BTN_FACE_X = 26.21
USB_K10 = (-0.48, -0.08)  # K10 USB-C centre (x, z)
CAM = (-0.48, 18.70)  # camera lens centre; lens bottom z -3.97
CAM_HALF = math.radians(20)
PH_PORTS_Y = (-9.0, 13.01)  # the two left-edge PH2.0 sockets, x -26.21..-18.42, z -4.31..1.02

# ---------------------------------------------------------------- inside parts [A]
BAY_X, BAY_Y, BAY_TOP = (-26.48, 25.5), (-26.7, 8.3), -6.2  # 103450 LiPo bay + retainer plate
MOD = (9.0, 26.6, 13.2, 41.8)  # TP4056 USB-C module pocket (x0, x1, y0, y1)
MOD_Z = -12.5  # module PCB underside
SW = (-34.5, -10.0)  # SS12D00 slide switch lever centre (y, z), right side
RET_BOSSES = [(-14, 10.7), (14, 10.7), (-14, -29.1), (14, -29.1)]

# ---------------------------------------------------------------- flexure keys (right side)
KEY_T = 0.8  # tongue thickness (X)
KEY_XI = 28.0  # tongue inner face; outer face KEY_XI + KEY_T
KEY_XO = KEY_XI + KEY_T
KEY_ZT = ZS - 0.3  # tongue top, 0.3 under the front shell
KEY_ZB = -7.0  # tongue outer-bottom edge; the bottom face is a 45-degree (printable) slope
KEY_SLIT = 0.5
KEY_GAP = 0.15  # nose to actuator face
KEY_PAD_Z = -3.15  # pad centre height (tongue centroid, so a press does not twist it)
KEY_PAD_H = 1.0
# Tongues point at each other; A's root stops short of the top-right screw insert (y >= 37.9).
# Pads sit a little toward each tip so more of each tongue can flex (README: key force).
KEYS = {"A": {"root": 36.5, "tip": 22.5, "pad": 26.3}, "B": {"root": 2.0, "tip": 19.0, "pad": 14.0}}

# ---------------------------------------------------------------- leaf: kickstand + clip + magnets
PIN_D = 2.0  # 2 mm steel rod (or drill blank), 56 mm long
PIN_Y, PIN_Z = 31.0, ZK + 2.2  # hinge axis inside the back shell
HOLE_SHELL_R, HOLE_LEAF_R = 1.025, 1.2  # shell: snug (ream 2.0); leaf knuckles: free
KR = 2.1  # knuckle radius
A_H = PIN_Z - LEAF_IN  # 2.45 pin height above the leaf's inner face
NECK = -2.5  # leaf plate ends 2.5 mm below the pin (it swings clear of the shell)
LEAF_TOP = PIN_Y + NECK  # 28.5
KNUCKLES = [(X0 - 22.5, X0 - 10.8), (X0 + 10.3, X0 + 22.0)]
PIN_END = X0 + 24.5  # blind end of the pin hole
HB_TOP = -13.25  # hinge block top: 0.75 mm under the charge module
LEAN = math.radians(30)  # screen leans back 30 degrees on the stand
CAM_NOTCH_R = 9.8  # camera keyhole in the leaf (20-degree half-angle cone at the outer face)
TONGUE_ROOT = 2.0  # clip tongue root (y); it hangs down to the foot
SLIT_X, SLIT_W = 18.5, 1.0  # slits at x0 +- 18.5 -> 36 mm wide tongue
STUB_Y = -6.0  # below this only the tongue remains: a belt or strap passes under it sideways
TONGUE_THIN_Y, TONGUE_THIN = -15.5, 1.0  # root zone thinned on the inner face (2.6 -> 1.6 mm)
RING_Y = 0.0  # MagSafe-pattern ring centre (= case centre, Apple: within 0.3 mm of centre)
RING_IN, RING_OUT = 22.5, 27.5  # disc centres under Apple's inner / outer pole zones
MAG_R, MAG_H = 2.1, 2.0  # pockets for 4 x 2 mm discs (+0.2 on the diameter)
WASHER_R, WASHER_D = 4.7, 0.85  # back-face pockets for M4 DIN 125 steel washers (9 x 0.8 mm)

# ---------------------------------------------------------------- carabiner / lanyard tunnel
TUN_W, TUN_D = 7.0, 5.0  # 7 wide (X), 5 mm channel -> carabiner wire up to ~4.5 mm
TUN_YV = 37.0  # vertical leg centre (y), opens on the back face
TUN_ZH = ZK + 5.0 + TUN_D / 2  # horizontal leg centre (z), opens on the top face
TUN_FILLET = 2.0

# ---------------------------------------------------------------- haptics
MOT = (X0 - 12.0, -34.85)  # coin motor centre, in the free strip below the battery bay
MOT_R, MOT_BOSS_R = 5.3, 6.5  # 10 mm coin (1027 / 1030 ERM or 8 mm LRA)
MOT_H, MOT_BRIDGE = 3.6, 1.2  # motor 3.0 + 0.6 foam pad, then a retaining bridge
DRV = (X0 + 2.5, X0 + 16.0, -40.8, -29.0)  # tray for the discrete MOSFET driver (perfboard)
PH_POCKET = (XL + 1.6, -26.0, -10.5, 14.5, -5.5, ZS + 1)  # room for the PH2.0 plug + wire bend
GROOVE = (XL + 4.0, -26.4, -30.5, -10.0, -12.5, -7.5)  # wire groove past the battery bay

SEG = 8


# ---------------------------------------------------------------- helpers (as in ../k10-enclosure)
def rrect(x0, x1, y0, y1, r, seg=SEG):
    return rrect4(x0, x1, y0, y1, r, r, seg)


def rrect4(x0, x1, y0, y1, rb, rt, seg=SEG):
    """Rounded rectangle, CCW; rb = bottom corners, rt = top corners."""
    lim = min((x1 - x0) / 2, (y1 - y0) / 2) - 1e-3
    rb, rt = max(0.01, min(rb, lim)), max(0.01, min(rt, lim))
    pts = []
    for cx, cy, a0, r in ((x1 - rb, y0 + rb, -90, rb), (x1 - rt, y1 - rt, 0, rt), (x0 + rt, y1 - rt, 90, rt), (x0 + rb, y0 + rb, 180, rb)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def circ(cx, cy, r, n=48):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _map(u, v, w, axis):
    if axis == "Z":
        return (u, v, w)
    if axis == "X":
        return (w, u, v)  # u -> y, v -> z
    return (u, w, v)  # "Y": u -> x, v -> z


def col(name):
    sc = bpy.data.scenes[SCENE]
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    return c


def mesh_obj(name, bm, collection):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col(collection).objects.link(ob)
    return ob


def loft(name, sections, axis="Z", collection=TMP):
    """Closed solid through equal-length outlines [(w, [(u, v), ...]), ...], w ascending."""
    bm = bmesh.new()
    rings = [[bm.verts.new(_map(u, v, w, axis)) for (u, v) in pts] for w, pts in sections]
    n = len(rings[0])
    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(name, bm, collection)


def prism(name, pts, w0, w1, axis="X", collection=TMP):
    return loft(name, [(w0, pts), (w1, pts)], axis, collection)


def box(name, x0, x1, y0, y1, z0, z1, r=0.01, axis="Z", collection=TMP):
    """Rounded-corner prism; for axis X/Y the (u, v) rectangle is (y, z) / (x, z)."""
    p = rrect(x0, x1, y0, y1, r)
    return loft(name, [(z0, p), (z1, p)], axis, collection)


def cyl(name, cu, cv, r, w0, w1, axis="Z", n=48, collection=TMP):
    p = circ(cu, cv, r, n)
    return loft(name, [(w0, p), (w1, p)], axis, collection)


def cone(name, cu, cv, r0, r1, w0, w1, axis="Z", n=64):
    return loft(name, [(w0, circ(cu, cv, r0, n)), (w1, circ(cu, cv, r1, n))], axis)


def chamfer_hole(name, rect, r, w0, w_straight, w1, grow, axis="Z"):
    x0, x1, y0, y1 = rect
    a = rrect(x0, x1, y0, y1, r)
    b = rrect(x0 - grow, x1 + grow, y0 - grow, y1 + grow, r + grow)
    return loft(name, [(w0, a), (w_straight, a), (w1, b)], axis)


def apply_bools(target, ops):
    """ops: [(cutter, 'DIFFERENCE'|'UNION'|'INTERSECT')], applied in order with the Manifold solver."""
    for i, (cutter, op) in enumerate(ops):
        m = target.modifiers.new(f"b{i}", "BOOLEAN")
        m.operation = op
        m.object = cutter
        m.solver = "MANIFOLD"
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(target.evaluated_get(dg))
    old = target.data
    target.modifiers.clear()
    target.data = me
    me.name = target.name
    bpy.data.meshes.remove(old)
    for cutter, _ in ops:
        bpy.data.objects.remove(cutter, do_unlink=True)


def diff(target, *cutters):
    apply_bools(target, [(c, "DIFFERENCE") for c in cutters])


def union(target, *parts):
    apply_bools(target, [(c, "UNION") for c in parts])


def move_to(ob, name):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col(name).objects.link(ob)


def text_cutter(name, body, x, y, z, size, depth, rot):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = depth
    cu.align_x = "CENTER"
    cu.align_y = "CENTER"
    tob = bpy.data.objects.new(name + "_t", cu)
    col(TMP).objects.link(tob)
    tob.location = (x, y, z)
    tob.rotation_euler = rot
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(tob.evaluated_get(dg))
    me.transform(tob.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    bpy.data.objects.remove(tob, do_unlink=True)
    bpy.data.curves.remove(cu)
    ob = bpy.data.objects.new(name, me)
    col(TMP).objects.link(ob)
    return ob


def envelope(name, secs):
    """Case body between z sections [(z, inset)]: the plan outline shrinks by `inset` (chamfers)."""
    return loft(name, [(z, rrect(XL + i, XR - i, YB + i, YT - i, R_OUT - i)) for z, i in secs])


# ---------------------------------------------------------------- derived geometry
def rot_yz(p, a):
    """Rotate (y, z) about the hinge axis by a (positive = leaf opens, foot moves away from the back)."""
    dy, dz = p[0] - PIN_Y, p[1] - PIN_Z
    return (PIN_Y + dy * math.cos(a) - dz * math.sin(a), PIN_Z + dy * math.sin(a) + dz * math.cos(a))


def desk():
    """Standing on the stand: the case rests on its bottom-back edge Q and the leaf foot.
    Returns Q and the desk 'up' / 'forward' directions in the device (y, z) frame."""
    Q = (YB, ZK + C_REV)
    up = (math.cos(LEAN), math.sin(LEAN))
    fwd = (-math.sin(LEAN), math.cos(LEAN))  # toward the screen side
    return Q, up, fwd


def height(p):
    Q, up, _ = desk()
    return (p[0] - Q[0]) * up[0] + (p[1] - Q[1]) * up[1]


def _root(p):
    """Leaf opening angle at which the closed-leaf point p reaches the desk (the larger root)."""
    lo, hi, prev = None, None, None
    for k in range(1, 900):
        a = math.radians(k * 0.1)
        h = height(rot_yz(p, a))
        if prev is not None and prev < 0 <= h:
            lo, hi = math.radians((k - 1) * 0.1), a
            break
        prev = h
    for _ in range(60):
        mid = (lo + hi) / 2
        if height(rot_yz(p, mid)) < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def stand_open():
    """Opening angle of the leaf: its outer foot corner on the desk; the foot face is then cut
    along the desk plane, so the whole foot sits flat."""
    fo, fi = (YB, ZB), (YB, LEAF_IN)
    a = _root(fo)
    if height(rot_yz(fi, a)) > 0:
        a = _root(fi)
    return a


OPEN = stand_open()
KS_STOP = A_H * (math.cos(OPEN) + math.sin(OPEN))  # the knuckle's end face lands on the slot wall here


def magnet_layout():
    """Disc pairs on the MagSafe ring that clear the slits, camera keyhole, edges and thin tongue zone.
    Inner disc (r 22.5) shows N outward, outer disc (r 27.5) S outward: the poles an iPhone shows
    to an accessory (Apple ADG fig. 41-8: accessory outer pole N, inner pole S)."""

    def ok(x, y, r):
        xr, m = x - X0, r + 0.6
        if abs(xr) + r > 32.0 - 0.6 - 0.8 or y + m > LEAF_TOP or y - m < -40.0:
            return False
        if y - m < TONGUE_ROOT + 0.9 and SLIT_X - SLIT_W / 2 - m < abs(xr) < SLIT_X + SLIT_W / 2 + m:
            return False
        if math.hypot(abs(xr) - SLIT_X, y - TONGUE_ROOT) < 0.9 + m:
            return False
        if abs(xr) - m < SLIT_X and y - m < TONGUE_ROOT and y + m > TONGUE_THIN_Y - 1.0:
            return False  # the thinned tongue root (1.6 mm) has no room for a 2 mm pocket
        if y - m < STUB_Y and abs(xr) + m > SLIT_X - SLIT_W / 2:
            return False  # below the stubs only the tongue is left
        d = (abs(xr) if y >= CAM[1] else math.hypot(xr, y - CAM[1])) - CAM_NOTCH_R
        return d >= m

    best = []
    for off in (0.0, 7.5):
        pairs = []
        for k in range(24):
            th = math.radians(off + 15 * k)
            pi = (X0 + RING_IN * math.cos(th), RING_Y + RING_IN * math.sin(th))
            po = (X0 + RING_OUT * math.cos(th), RING_Y + RING_OUT * math.sin(th))
            if ok(*pi, MAG_R) and ok(*po, MAG_R):
                pairs.append((round(math.degrees(th), 2), pi, po))
        if len(pairs) > len(best):
            best = pairs
    return best


def washer_layout():
    """One steel washer in the shell's back face under each disc pair of the leaf body (not the
    tongue): with the discs they hold the leaf shut against the clip's opening moment."""
    rm = (RING_IN + RING_OUT) / 2
    return [(X0 + rm * math.cos(math.radians(a)), RING_Y + rm * math.sin(math.radians(a))) for a, pi, po in magnet_layout() if min(pi[1], po[1]) > STUB_Y]


# ---------------------------------------------------------------- shared cutters
def usb_cutters(tag):
    ux, uz = USB_K10
    return [
        box(f"{tag}_usbk10", ux - 4.9, ux + 4.9, uz - 2.6, uz + 2.53, 40.0, 46.0, r=1.0, axis="Y"),
        box(f"{tag}_usbk10_rec", ux - 6.32, ux + 6.32, uz - 3.52, uz + 3.53, 43.4, 46.0, r=1.8, axis="Y"),
    ]


def key_range(k):
    t, r = KEYS[k]["tip"], KEYS[k]["root"]
    return (t - KEY_SLIT, r) if t < r else (r, t + KEY_SLIT)


# ---------------------------------------------------------------- front shell
def build_front():
    shell = envelope("Front_Shell", [(ZS, C_SPLIT), (ZS + C_SPLIT, 0), (ZF - C_FRONT, 0), (ZF, C_FRONT)])
    x0, x1, y0, y1 = TRAY
    cutters = [
        box("f_cavA", x0, x1, y0, y1, ZS - 1, 2.75, r=0.5),  # bottom strip pads z 2.65
        box("f_cavB", x0, x1, -34.65, y1, 2.7, 3.9, r=0.5),  # top strip parts z <= 3.68
        box("f_cavC", x0, x1, -34.65, 36.85, 3.85, 6.45, r=0.5),  # screen frame z 6.35
        box("f_btn_relief", 25.0, 27.0, 10.5, 34.0, ZS - 1, 1.4),
        chamfer_hole("f_screen", SCREEN_WIN, 1.0, 6.0, 7.25, ZF + 0.01, 1.21),
        chamfer_hole("f_sensors", SENSOR_SLOT, 1.6, 3.0, 7.6, ZF + 0.01, 0.86),
        chamfer_hole("f_led", LED_WIN, 1.0, 2.0, 7.6, ZF + 0.01, 0.86),
    ]
    for i, (sx, sy) in enumerate(SCREWS):
        cutters.append(cyl(f"f_screw{i}", sx, sy, 1.15, ZS - 1, ZF + 1))
        cutters.append(loft(f"f_csink{i}", [(ZF - 1.15, circ(sx, sy, 1.15)), (ZF - 0.3, circ(sx, sy, 2.0)), (ZF + 1, circ(sx, sy, 2.0))]))
    cutters += usb_cutters("f")
    # key wells: the front shell's lower edge opens 45 degrees above each key
    for k in KEYS:
        lo, hi = key_range(k)
        xm = KEY_XO + KEY_PAD_H + 0.5
        cutters.append(prism(f"f_keywell{k}", [(xm, ZS - 1), (XR + 1, ZS - 1), (XR + 1, ZS + XR + 1 - xm)], lo, hi, axis="Y"))
        # tactile-free label above each key for sighted users (reads with the device upright)
        cutters.append(text_cutter(f"f_txt{k}", k, XR + 0.5, KEYS[k]["pad"], 4.15, 2.6, 0.9, (math.radians(90), 0, math.radians(90))))  # reads upright, screen up
    diff(shell, *cutters)
    move_to(shell, PARTS)
    return shell


# ---------------------------------------------------------------- back shell
def key_cutters(k):
    lo, hi = key_range(k)
    tip = KEYS[k]["tip"]
    z_low = KEY_ZB - KEY_T - 0.71 - 0.4
    out = [
        # well in front of the tongue: 45-degree floor opening outward
        prism(f"b_well{k}", [(KEY_XO, KEY_ZB), (XR + 1, KEY_ZB - (XR + 1 - KEY_XO)), (XR + 1, ZS + 1), (KEY_XO, ZS + 1)], lo, hi, axis="Y"),
        # 0.5 mm slit under the tongue, parallel to its 45-degree bottom face
        prism(f"b_slit{k}", [(27.9, KEY_ZB - 1.0), (29.0, KEY_ZB + 0.1), (29.0, KEY_ZB + 0.1 - 0.71), (27.9, KEY_ZB - 1.0 - 0.71)], lo, hi, axis="Y"),
        # room behind the tongue so it can flex inward
        box(f"b_behind{k}", 26.3, KEY_XI, lo, hi, z_low, ZS + 1),
    ]
    t0, t1 = (tip - KEY_SLIT, tip) if tip < KEYS[k]["root"] else (tip, tip + KEY_SLIT)
    out.append(box(f"b_tipslit{k}", 26.3, XR + 1, t0, t1, z_low, ZS + 1))
    return out


def key_additions(k):
    """Nose (presses the side switch) and the textured pad, unioned after the key cutters."""
    act, pc = BTN[k], KEYS[k]["pad"]
    za = BTN_Z
    xn = BTN_FACE_X + KEY_GAP
    nose = prism(f"b_nose{k}", [(xn, za - 0.45), (KEY_XI + 0.05, za - 0.45 - (KEY_XI + 0.05 - xn)), (KEY_XI + 0.05, za + 0.65), (xn, za + 0.65)], act - 1.0, act + 1.0, axis="Y")
    # prism with axis Y maps (u, v) = (x, z): the nose runs along X, extruded across y act +- 1
    xt = KEY_XO + KEY_PAD_H
    if k == "A":  # round dish: find it by the hollow
        pad = loft("b_padA", [(KEY_XO - 0.05, circ(pc, KEY_PAD_Z, 3.3)), (xt - 0.3, circ(pc, KEY_PAD_Z, 3.3)), (xt, circ(pc, KEY_PAD_Z, 3.0))], "X")
        dish = loft("b_dishA", [(xt - 0.45, circ(pc, KEY_PAD_Z, 1.1)), (xt - 0.3, circ(pc, KEY_PAD_Z, 1.8)), (xt, circ(pc, KEY_PAD_Z, 2.5)), (xt + 1, circ(pc, KEY_PAD_Z, 2.5))], "X")
        return nose, pad, [dish], []
    # B: long bar with three ridges ("hold B to send")
    pr = rrect(pc - 4.5, pc + 4.5, KEY_PAD_Z - 3.2, KEY_PAD_Z + 3.2, 2.9)
    pr2 = rrect(pc - 4.2, pc + 4.2, KEY_PAD_Z - 2.9, KEY_PAD_Z + 2.9, 2.6)
    pad = loft("b_padB", [(KEY_XO - 0.05, pr), (xt - 0.3, pr), (xt, pr2)], "X")
    ridges = [box(f"b_ridgeB{i}", pc + dy - 0.45, pc + dy + 0.45, KEY_PAD_Z - 2.3, KEY_PAD_Z + 2.3, xt - 0.05, xt + 0.5, r=0.4, axis="X") for i, dy in enumerate((-2.6, 0.0, 2.6))]
    return nose, pad, [], ridges


def tunnel_cutter():
    hx, hd = TUN_W / 2, TUN_D / 2
    leg = loft(
        "t_leg",
        [
            (ZK - 1.0, rrect(X0 - hx - 1.6, X0 + hx + 1.6, TUN_YV - hd - 1.6, TUN_YV + hd + 1.6, 2.8)),
            (ZK + 0.6, rrect(X0 - hx, X0 + hx, TUN_YV - hd, TUN_YV + hd, 1.2)),
            (TUN_ZH + hd, rrect(X0 - hx, X0 + hx, TUN_YV - hd, TUN_YV + hd, 1.2)),
        ],
    )
    hleg = loft(
        "t_hleg",
        [
            (TUN_YV - hd, rrect(X0 - hx, X0 + hx, TUN_ZH - hd, TUN_ZH + hd, 1.2)),
            (YT - 0.6, rrect(X0 - hx, X0 + hx, TUN_ZH - hd, TUN_ZH + hd, 1.2)),
            (YT + 1.0, rrect(X0 - hx - 1.6, X0 + hx + 1.6, TUN_ZH - hd - 1.6, TUN_ZH + hd + 1.6, 2.8)),
        ],
        "Y",
    )
    # round the bar's inner edge, where the carabiner bears
    yc, zc, r = TUN_YV + hd, TUN_ZH - hd, TUN_FILLET
    piece = box("t_fillet", yc - 0.01, yc + r, zc - r, zc + 0.01, X0 - hx, X0 + hx, axis="X")
    diff(piece, cyl("t_fillet_c", yc + r, zc - r, r, X0 - hx - 1, X0 + hx + 1, axis="X", n=64))
    union(leg, hleg, piece)
    return leg


def build_back():
    shell = envelope("Back_Shell", [(ZK, C_REV), (ZK + C_REV, 0), (ZS - C_SPLIT, 0), (ZS, C_SPLIT)])
    x0, x1, y0, y1 = TRAY
    diff(
        shell,
        box("b_cav", x0, x1, y0, y1, FLOOR, ZS + 1, r=0.5),
        box("b_cav_wires", 25.0, 27.3, -28.0, 34.0, FLOOR, ZS + 1, r=0.3),  # wire channel, right side
        box("b_cav_modc", 25.0, 26.95, 33.5, 41.8, FLOOR, -5.0, r=0.3),
        box("b_cav_sw", 25.0, 27.3, -39.5, -29.5, FLOOR, -7.5, r=0.3),
    )
    feats = [
        box("b_rib_top", -26.7, 25.7, BAY_Y[1], BAY_Y[1] + 1.2, FLOOR - 0.5, BAY_TOP),
        box("b_rib_bot", -26.7, 25.7, BAY_Y[0] - 1.2, BAY_Y[0], FLOOR - 0.5, BAY_TOP),
        box("b_post1", 25.5, 26.3, -24.0, -21.0, FLOOR - 0.5, -9.0),
        box("b_post2", 25.5, 26.3, 1.0, 4.0, FLOOR - 0.5, -9.0),
        cone("b_cam_tube", CAM[0], CAM[1], 3.2 + 1.2 + 15.0 * math.tan(CAM_HALF), 4.4, ZK + 0.2, -4.3),
        box("b_mod_ledge1", 9.6, MOD[1], MOD[2], MOD[2] + 1.8, FLOOR - 0.5, MOD_Z),
        box("b_mod_ledge2", 9.6, MOD[1], 38.6, MOD[3] + 0.05, FLOOR - 0.5, MOD_Z),
        box("b_mod_stop", 9.6, 26.0, MOD[2] - 1.2, MOD[2] + 0.05, FLOOR - 0.5, -10.6),
        box("b_mod_wall", 7.8, MOD[0], 30.0, MOD[3] + 0.05, FLOOR - 0.5, -10.0),
        box("b_mod_rib", MOD[1] + 0.3, 27.35, MOD[2], 33.4, FLOOR - 0.5, -10.0),
        box("b_sw_shelf", 23.4, 27.35, -39.2, -29.8, FLOOR - 0.5, SW[1] - 1.75),
        box("b_sw_stop1", 23.4, 27.35, -40.2, -39.0, FLOOR - 0.5, SW[1] + 2.0),
        box("b_sw_stop2", 23.4, 27.35, -30.0, -28.8, FLOOR - 0.5, SW[1] + 2.0),
        # hinge block (pin, knuckle slots, stop walls) and the tunnel block above it
        box("b_hinge", XL + 5.9, 25.3, PIN_Y - 4.5, PIN_Y + KS_STOP + 1.5, FLOOR - 0.5, HB_TOP, r=0.5),
        box("b_tunnel_blk", X0 - TUN_W / 2 - 1.7, X0 + TUN_W / 2 + 1.7, 33.0, 41.9, FLOOR - 0.5, TUN_ZH + TUN_D / 2 + 1.2, r=0.8),
        # haptics: motor cradle boss, driver tray frame
        cyl("b_mot_boss", MOT[0], MOT[1], MOT_BOSS_R, FLOOR - 0.5, FLOOR + MOT_H + MOT_BRIDGE),
        box("b_drv_frame", DRV[0] - 1.0, DRV[1] + 1.0, DRV[2] - 1.0, DRV[3] + 1.0, FLOOR - 0.5, FLOOR + 1.5, r=0.8),
    ]
    feats += [cyl(f"b_ret_boss{i}", bx, by, 2.4, FLOOR - 0.5, BAY_TOP) for i, (bx, by) in enumerate(RET_BOSSES)]
    for i, (lx0, lx1, ly0, ly1, side) in enumerate(
        [(-25.5, 24.5, -41.85, -40.6, "y-"), (5.0, 21.0, 40.6, 41.85, "y+"), (-26.55, -25.4, 14.0, 40.0, "x-"), (-26.55, -25.4, -41.5, -32.0, "x-"), (24.4, 25.6, -41.5, -37.6, "x+"), (24.4, 25.6, 38.6, 41.5, "x+")]
    ):
        w = (ly1 - ly0) if side[0] == "y" else (lx1 - lx0)
        top = rrect(lx0, lx1, ly0, ly1, 0.1)
        bot = {"y-": rrect(lx0, lx1, ly0, ly0 + 0.3, 0.1), "y+": rrect(lx0, lx1, ly1 - 0.3, ly1, 0.1), "x-": rrect(lx0, lx0 + 0.3, ly0, ly1, 0.1), "x+": rrect(lx1 - 0.3, lx1, ly0, ly1, 0.1)}[side]
        feats.append(loft(f"b_lip{i}", [(ZS - w + 0.3, bot), (ZS, top)]))
    union(shell, *feats)

    hx = TUN_W / 2
    cutters = [
        cone("b_cam_hole", CAM[0], CAM[1], 3.2 + 16.7 * math.tan(CAM_HALF), 3.2 - 0.3 * math.tan(CAM_HALF), ZK - 1.7, -4.0),
        box("b_bay_clear", BAY_X[0], BAY_X[1], BAY_Y[0], BAY_Y[1], FLOOR, BAY_TOP + 0.01, r=0.5),
        chamfer_hole("b_sd", (-29.0, -17.4, -1.6, 0.2), 0.5, 25.0, 30.0, XR + 0.01, 1.52, axis="X"),
        *[box(f"b_spk{i}", y - 0.8, y + 0.8, -4.6, -1.6, -34.0, -26.0, r=0.7, axis="X") for i, y in enumerate([-28.0, -25.4, -22.8, -20.2, -17.6, -15.0])],
        box("b_usbchg", 13.1, 22.5, -11.05, -7.45, 40.0, 46.0, r=1.2, axis="Y"),
        box("b_usbchg_rec", 11.5, 24.1, -12.75, -5.75, 43.4, 46.0, r=2.0, axis="Y"),
        box("b_sw_slot", SW[0] - 1.75, SW[0] + 1.75, SW[1] - 1.0, SW[1] + 1.0, 26.0, 30.5, r=0.5, axis="X"),
        box("b_sw_rec", SW[0] - 4.0, SW[0] + 4.0, SW[1] - 3.0, SW[1] + 3.0, 29.0, 34.0, r=2.5, axis="X"),
        text_cutter("b_txt_chg", "CHG", 17.8, YT - 0.5, -15.6, 3.2, 1.0, (math.radians(90), 0, math.radians(180))),
        text_cutter("b_txt_usb", "USB", USB_K10[0], YT - 0.5, -6.3, 3.2, 1.0, (math.radians(90), 0, math.radians(180))),
        # hinge: knuckle slots (open to the back face), pin hole from the left side with entry chamfer
        *[box(f"b_slot{i}", k0 - 0.3, k1 + 0.3, PIN_Y - KR - 0.5, PIN_Y + KS_STOP, ZK - 1, PIN_Z + KR + 0.35, r=0.3) for i, (k0, k1) in enumerate(KNUCKLES)],
        cyl("b_pin", PIN_Y, PIN_Z, HOLE_SHELL_R, XL - 1, PIN_END, axis="X", n=32),
        cone("b_pin_ch", PIN_Y, PIN_Z, HOLE_SHELL_R + 0.5, HOLE_SHELL_R, XL - 0.01, XL + 0.5, axis="X"),
        tunnel_cutter(),
        # haptics: motor cavity (slides in from +x under the bridge), window, driver tray
        cyl("b_mot_cav", MOT[0], MOT[1], MOT_R, FLOOR, FLOOR + MOT_H),
        box("b_mot_slot", MOT[0], MOT[0] + MOT_BOSS_R + 1.0, MOT[1] - MOT_R, MOT[1] + MOT_R, FLOOR, FLOOR + MOT_H, r=0.3),
        cyl("b_mot_win", MOT[0], MOT[1], 3.0, FLOOR, FLOOR + MOT_H + MOT_BRIDGE + 1),
        box("b_drv_tray", DRV[0], DRV[1], DRV[2], DRV[3], FLOOR, FLOOR + 3.0, r=0.5),
        box("b_ph_pocket", *PH_POCKET, r=0.8),
        box("b_groove", *GROOVE, r=0.5),
        box("b_groove_up", GROOVE[0], GROOVE[1], -11.0, -8.5, GROOVE[4], PH_POCKET[4] + 0.5, r=0.5),
        # thumb notch / strap lead-in at the bottom-back edge, under the clip tongue
        prism("b_thumb", [(YB - 1, ZK - 1), (YB + 2.0 + 1.0, ZK - 1), (YB - 1, ZK + 2.0 + 1.0)], X0 - 11.0, X0 + 11.0, axis="X"),
    ]
    cutters += [cyl(f"b_washer{i}", wx, wy, WASHER_R, ZK - 1, ZK + WASHER_D, n=48) for i, (wx, wy) in enumerate(washer_layout())]
    for i, (sx, sy) in enumerate(SCREWS):
        cutters.append(cyl(f"b_insert{i}", sx, sy, 1.6, -3.5, ZS + 1))  # M2 x 3 x 3.2 heat-set insert
        cutters.append(cone(f"b_insert_ch{i}", sx, sy, 1.6, 2.0, ZS - 0.4, ZS + 0.01))
    for i, (bx, by) in enumerate(RET_BOSSES):
        cutters.append(cyl(f"b_ret_pilot{i}", bx, by, 0.85, BAY_TOP - 7.0, BAY_TOP + 1))
    cutters += usb_cutters("b")
    for k in KEYS:
        cutters += key_cutters(k)
    diff(shell, *cutters)
    adds, cuts = [], []
    for k in KEYS:
        nose, pad, kcuts, ridges = key_additions(k)
        adds += [nose, pad] + ridges
        cuts += kcuts
    union(shell, *adds)
    if cuts:
        diff(shell, *cuts)
    move_to(shell, PARTS)
    return shell


# ---------------------------------------------------------------- leaf
def leaf_outline(i):
    return rrect4(XL + i, XR - i, YB + i, LEAF_TOP - i, R_OUT - i, 1.0 - min(i, 0.8))


def knuckle_profile():
    """Leaf knuckle in (y, z), as absolute points. Its end face lands flat on the slot wall at the
    opening angle. The face stops at its point nearest the pin, F: any point of the face beyond F
    would swing past the wall before the stop is reached, so the knuckle rounds off inside the
    stop radius there. Overhangs in print orientation are 45 degrees or less (except a 0.3 mm step)."""
    A, T, r = A_H, LEAF_T, KR
    F = (KS_STOP * math.cos(OPEN), -KS_STOP * math.sin(OPEN))
    rs = KS_STOP - 0.35
    a0 = -math.degrees(OPEN)
    inner = [(rs * math.cos(math.radians(a)), rs * math.sin(math.radians(a))) for a in [a0 + (-45 - a0) * k / 4 for k in range(5)]]
    arc = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(-45, 226, 10)]
    pts = [(-3.0, -A - T), (A - T * math.tan(OPEN), -A - T), F] + inner + arc + [(-A, -A), (-3.0, -A)]
    return [(PIN_Y + y, PIN_Z + z) for y, z in pts]


def desk_cutter():
    """Everything of the closed leaf that would be below the desk at the opening angle."""
    Q, up, _ = desk()
    pin = (PIN_Y, PIN_Z)
    ca, sa = math.cos(OPEN), math.sin(OPEN)
    n = (up[0] * ca + up[1] * sa, -up[0] * sa + up[1] * ca)  # R(open)^T . up
    c0 = (pin[0] - Q[0]) * up[0] + (pin[1] - Q[1]) * up[1]
    p = (pin[0] - c0 * n[0], pin[1] - c0 * n[1])  # on the cut line
    t = (-n[1], n[0])
    quad = [(p[0] + 200 * t[0], p[1] + 200 * t[1]), (p[0] - 200 * t[0], p[1] - 200 * t[1])]
    quad += [(quad[1][0] - 100 * n[0], quad[1][1] - 100 * n[1]), (quad[0][0] - 100 * n[0], quad[0][1] - 100 * n[1])]
    return prism("l_desk", quad, XL - 1, XR + 1, axis="X")


def notch_outline(g):
    """Camera keyhole: half circle round the lens, straight up through the top edge."""
    cx, cy, r = X0, CAM[1], CAM_NOTCH_R + g
    pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in range(180, 361, 6)]
    return pts + [(cx + r, LEAF_TOP + 5), (cx - r, LEAF_TOP + 5)]


def rail_cut(s, rc=2.0):
    """(x, y) outline of what is cut away beside the tongue on side s, with a rc corner on the stub."""
    xe = XR if s > 0 else XL
    cx, cy = xe - s * rc, STUB_Y + rc
    arc = [(cx + s * rc * math.cos(math.radians(a)), cy + rc * math.sin(math.radians(a))) for a in range(0, -91, -10)]
    pts = [(X0 + s * SLIT_X, YB - 5), (xe + s * 1, YB - 5), (xe + s * 1, cy)] + arc + [(X0 + s * SLIT_X, STUB_Y)]
    return pts if s > 0 else list(reversed(pts))


def build_leaf():
    leaf = loft("Leaf", [(ZB, leaf_outline(C_LEAF_OUT)), (ZB + C_LEAF_OUT, leaf_outline(0)), (LEAF_IN - C_LEAF_IN, leaf_outline(0)), (LEAF_IN, leaf_outline(C_LEAF_IN))])
    union(leaf, *[prism(f"l_knuckle{i}", knuckle_profile(), k0, k1, axis="X") for i, (k0, k1) in enumerate(KNUCKLES)])
    cutters = [
        desk_cutter(),
        loft("l_notch", [(ZB - 1, notch_outline(1.6)), (ZB + 0.6, notch_outline(0)), (LEAF_IN + 5, notch_outline(0))]),
        *[cyl(f"l_hole{i}", PIN_Y, PIN_Z, HOLE_LEAF_R, k0 - 1, k1 + 1, axis="X", n=32) for i, (k0, k1) in enumerate(KNUCKLES)],
        # clip tongue: two slits open at the foot, with stress-relief holes at the root
        *[box(f"l_slit{i}", X0 + s * SLIT_X - SLIT_W / 2, X0 + s * SLIT_X + SLIT_W / 2, YB - 5, TONGUE_ROOT, ZB - 1, LEAF_IN + 1, r=SLIT_W / 2 - 0.01) for i, s in enumerate((-1, 1))],
        *[cyl(f"l_relief{i}", X0 + s * SLIT_X, TONGUE_ROOT, 0.9, ZB - 1, LEAF_IN + 1, n=24) for i, s in enumerate((-1, 1))],
        # below the stubs only the tongue is left (rounded stub corners); nail chamfer on the stubs
        *[prism(f"l_rail{i}", rail_cut(s), ZB - 1, LEAF_IN + 1, axis="Z") for i, s in enumerate((-1, 1))],
        *[prism(f"l_nail{i}", [(STUB_Y - 1, LEAF_IN - 2.0), (STUB_Y + 2.0, LEAF_IN + 1), (STUB_Y - 1, LEAF_IN + 1)], *sorted((X0 + s * SLIT_X, X0 + s * 40.0)), axis="X") for i, s in enumerate((-1, 1))],
        # tongue root thinned on the inner face (softer clip), 45-degree ramps at both ends
        prism("l_thin", [(TONGUE_THIN_Y - TONGUE_THIN - 0.5, LEAF_IN + 0.5), (TONGUE_THIN_Y, LEAF_IN - TONGUE_THIN), (TONGUE_ROOT - TONGUE_THIN, LEAF_IN - TONGUE_THIN), (TONGUE_ROOT + 0.5, LEAF_IN + 0.5), (TONGUE_ROOT + 0.5, LEAF_IN + 1), (TONGUE_THIN_Y - TONGUE_THIN - 0.5, LEAF_IN + 1)], X0 - SLIT_X + SLIT_W / 2 - 0.3, X0 + SLIT_X - SLIT_W / 2 + 0.3, axis="X"),
        # tongue tip: lead-in on the inner edge, three grip grooves on the outer face
        prism("l_leadin", [(YB - 1.0, LEAF_IN - 2.2), (YB - 1.0, LEAF_IN + 1.0), (YB + 2.2, LEAF_IN + 1.0)], X0 - SLIT_X + SLIT_W / 2, X0 + SLIT_X - SLIT_W / 2, axis="X"),
        *[box(f"l_grip{i}", X0 - 12.0, X0 + 12.0, y - 0.4, y + 0.4, ZB - 1, ZB + 0.4, r=0.39) for i, y in enumerate((-40.5, -38.5, -36.5))],
    ]
    for i, (_, pi, po) in enumerate(magnet_layout()):
        cutters.append(cyl(f"l_magi{i}", pi[0], pi[1], MAG_R, LEAF_IN - MAG_H, LEAF_IN + 1, n=32))
        cutters.append(cyl(f"l_mago{i}", po[0], po[1], MAG_R, LEAF_IN - MAG_H, LEAF_IN + 1, n=32))
    diff(leaf, *cutters)
    move_to(leaf, PARTS)
    return leaf


def build_retainer():
    z0, z1 = BAY_TOP, BAY_TOP + 1.2
    plate = box("Battery_Retainer", -26.2, 25.3, -31.3, 12.9, z0, z1, r=2.0)
    cutters = [box(f"r_vent{i}", x - 1.5, x + 1.5, -22.0, 4.0, z0 - 1, z1 + 1, r=1.5) for i, x in enumerate([-19.0, -9.5, 0.0, 9.5, 19.0])]
    cutters.append(box("r_wires", 22.8, 26.0, -14.0, -3.0, z0 - 1, z1 + 1, r=1.0))
    cutters += [cyl(f"r_hole{i}", bx, by, 1.2, z0 - 1, z1 + 1) for i, (bx, by) in enumerate(RET_BOSSES)]
    diff(plate, *cutters)
    move_to(plate, PARTS)
    return plate


# ---------------------------------------------------------------- non-printed hardware (renders, checks)
def hw(name, ob):
    move_to(ob, HW)
    ob.name = name
    return ob


def join_cyls(name, centres, r, z0, z1):
    bm = bmesh.new()
    for cx, cy in centres:
        t = bmesh.new()
        ring0 = [t.verts.new((x, y, z0)) for x, y in circ(cx, cy, r, 32)]
        ring1 = [t.verts.new((x, y, z1)) for x, y in circ(cx, cy, r, 32)]
        for i in range(32):
            j = (i + 1) % 32
            t.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        t.faces.new(list(reversed(ring0)))
        t.faces.new(ring1)
        me = bpy.data.meshes.new("tmp")
        t.to_mesh(me)
        t.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(name, bm, HW)


def build_hardware():
    obs = []
    layout = magnet_layout()
    z_mag = (LEAF_IN - MAG_H + 0.02, LEAF_IN - 0.03)
    obs.append(join_cyls("HW_Mags_N", [p[1] for p in layout], 2.0, *z_mag))  # inner ring, N out
    obs.append(join_cyls("HW_Mags_S", [p[2] for p in layout], 2.0, *z_mag))  # outer ring, S out
    obs.append(join_cyls("HW_Washers", washer_layout(), 4.5, ZK + 0.07, ZK + WASHER_D - 0.03))
    obs.append(hw("HW_Pin", cyl("hw_pin", PIN_Y, PIN_Z, PIN_D / 2 - 0.01, XL + 0.4, PIN_END - 0.4, axis="X", n=24)))
    obs.append(hw("HW_Motor", cyl("hw_mot", MOT[0], MOT[1], 5.0, FLOOR + 0.6, FLOOR + 3.55, n=48)))
    obs.append(hw("HW_Motor_Foam", cyl("hw_foam", MOT[0], MOT[1], 4.8, FLOOR + 0.02, FLOOR + 0.58, n=48)))
    obs.append(hw("HW_Driver", box("hw_drv", DRV[0] + 0.5, DRV[0] + 12.5, DRV[2] + 1.0, DRV[2] + 10.0, FLOOR + 0.1, FLOOR + 1.7, r=0.3)))
    obs.append(hw("HW_Battery", box("hw_bat", X0 - 25.0, X0 + 25.0, -26.2, 7.8, FLOOR + 0.5, FLOOR + 10.8, r=1.5)))
    obs.append(hw("HW_Module", box("hw_mod", MOD[0] + 0.3, MOD[1] - 0.3, MOD[2] + 0.3, MOD[3] - 0.2, MOD_Z + 0.02, MOD_Z + 1.6, r=0.5)))
    obs.append(hw("HW_Module_USBC", box("hw_modusb", 13.4, 22.2, 34.5, 41.75, MOD_Z + 1.6, MOD_Z + 4.9, r=1.2)))
    obs.append(hw("HW_Switch", box("hw_sw", 23.6, 27.2, SW[0] - 4.3, SW[0] + 4.3, SW[1] - 1.73, SW[1] + 1.75, r=0.2)))
    # K10 stand-in for renders only (DFRobot's model is not redistributed)
    obs.append(hw("HW_K10_PCB", box("hw_pcb", -26.18, 25.22, -41.5, 41.5, 1.02, 2.63, r=0.8)))
    obs.append(hw("HW_K10_Screen", box("hw_scr", -26.0, 25.0, -34.3, 36.5, 2.74, 6.33, r=0.6)))
    obs.append(hw("HW_K10_USB", box("hw_usb", -4.95, 3.99, 34.2, 41.5, -2.18, 2.02, r=1.0, axis="Z")))
    obs.append(hw("HW_K10_Camera", cyl("hw_cam", CAM[0], CAM[1], 3.0, -3.97, 0.9)))
    obs.append(hw("HW_K10_Speaker", box("hw_spk", -25.9, -10.4, -31.0, -11.6, -1.18, 1.0, r=1.0)))
    for k, y in BTN.items():
        obs.append(hw(f"HW_K10_Switch{k}", box(f"hw_btn{k}", 22.8, BTN_FACE_X, y - 2.0, y + 2.0, -1.6, -0.05, r=0.2)))
    me = bpy.data.meshes.new("HW_K10_Display")
    x0, x1, y0, y1 = -22.1, 21.1, -30.85, 26.75
    me.from_pydata([(x0, y0, 6.34), (x1, y0, 6.34), (x1, y1, 6.34), (x0, y1, 6.34)], [], [(0, 1, 2, 3)])
    me.uv_layers.new(name="UVMap")
    for i, uv in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        me.uv_layers[0].data[i].uv = uv
    disp = bpy.data.objects.new("HW_K10_Display", me)
    col(HW).objects.link(disp)
    obs.append(disp)
    return obs


# ---------------------------------------------------------------- checks
def clear_scene():
    for name in (PARTS, TMP, HW):
        c = bpy.data.collections.get(name)
        if c:
            for ob in list(c.objects):
                me = ob.data if ob.type == "MESH" else None
                bpy.data.objects.remove(ob, do_unlink=True)
                if me and me.users == 0:
                    bpy.data.meshes.remove(me)


def check_manifold(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    vol = bm.calc_volume(signed=True)
    seen, shells = set(), 0
    for f in bm.faces:
        if f.index in seen:
            continue
        shells += 1
        stack = [f]
        seen.add(f.index)
        while stack:
            g = stack.pop()
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
    bm.free()
    return {"non_manifold_edges": non_manifold, "boundary_edges": boundary, "volume_mm3": round(vol, 1), "shells": shells, "faces": len(ob.data.polygons), "dims": [round(d, 2) for d in ob.dimensions]}


def bvh(ob, M=None):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world if M is None else M @ ob.matrix_world)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


def leaf_swing_check(leaf, shell):
    """Rotate the leaf about the pin: no contact with the shell from closed to just before the stop,
    contact one degree past the stop."""
    t_shell = bvh(shell)
    res = {}
    for deg in [0.0, 5.0, 15.0, 25.0, 35.0, 45.0, math.degrees(OPEN) - 0.5, math.degrees(OPEN) + 1.0]:
        M = Matrix.Translation((0, PIN_Y, PIN_Z)) @ Matrix.Rotation(math.radians(deg), 4, "X") @ Matrix.Translation((0, -PIN_Y, -PIN_Z))
        res[f"{deg:.1f}"] = len(t_shell.overlap(bvh(leaf, M)))
    return res


def pair_overlaps(names_a, names_b):
    out = {}
    for a in names_a:
        ta = bvh(bpy.data.objects[a])
        for b in names_b:
            n = len(ta.overlap(bvh(bpy.data.objects[b])))
            if n:
                out[f"{a}~{b}"] = n
    return out


def board_check(parts):
    """Optional: DFRobot's board model (STL path in K10_REF_STL) against every printed part."""
    path = os.environ.get("K10_REF_STL")
    if not path or not os.path.exists(path):
        return "skipped (set K10_REF_STL)"
    bpy.ops.wm.stl_import(filepath=path)
    ref = bpy.context.selected_objects[0]
    tr = bvh(ref)
    out = {p.name: len(tr.overlap(bvh(p))) for p in parts}
    me = ref.data
    bpy.data.objects.remove(ref, do_unlink=True)
    bpy.data.meshes.remove(me)
    return out


def stability():
    """Tip margins on the stand from an estimated centre of mass (see README)."""
    Q, up, fwd = desk()
    com = (-2.3, -7.4)  # estimate: board 35 g, cell 40 g, printed parts ~70 g, magnets ~12 g
    foot = rot_yz((YB, ZB), OPEN)
    h = (com[0] - Q[0]) * up[0] + (com[1] - Q[1]) * up[1]
    xc = (com[0] - Q[0]) * fwd[0] + (com[1] - Q[1]) * fwd[1]
    xf = (foot[0] - Q[0]) * fwd[0] + (foot[1] - Q[1]) * fwd[1]
    return {"forward_tip_deg": round(math.degrees(math.atan2(-xc, h)), 1), "backward_tip_deg": round(math.degrees(math.atan2(xc - xf, h)), 1), "footprint_mm": round(-xf, 1)}


def build_all():
    if SCENE not in bpy.data.scenes:
        bpy.data.scenes.new(SCENE)
    sc = bpy.data.scenes[SCENE]
    sc.unit_settings.system, sc.unit_settings.scale_length, sc.unit_settings.length_unit = "METRIC", 0.001, "MILLIMETERS"
    if bpy.context.window:
        bpy.context.window.scene = sc
    clear_scene()
    for c in (PARTS, TMP, HW):
        col(c)
    parts = [build_front(), build_back(), build_leaf(), build_retainer()]
    hardware = build_hardware()
    tmp = bpy.data.collections.get(TMP)
    leftovers = [o.name for o in tmp.objects] if tmp else []
    phys = [o.name for o in hardware if not o.name.startswith("HW_K10")]
    report = {
        "parts": {p.name: check_manifold(p) for p in parts},
        "leftover_cutters": leftovers,
        "stand": {"open_deg": round(math.degrees(OPEN), 2), "lean_deg": math.degrees(LEAN), "stop_wall_y": round(PIN_Y + KS_STOP, 2), **stability()},
        "magnets": {"pairs": len(magnet_layout()), "angles": [p[0] for p in magnet_layout()]},
        "leaf_swing_overlaps": leaf_swing_check(bpy.data.objects["Leaf"], bpy.data.objects["Back_Shell"]),
        "hardware_vs_parts": pair_overlaps(phys, [p.name for p in parts]),
        "board_ref": board_check(parts),
        "thickness_mm": round(ZF - ZB, 2),
    }
    return report


result = {}
result = build_all()
if bpy.app.background:  # headless: print the report for the caller
    import json

    print("AIO_REPORT " + json.dumps(result))
