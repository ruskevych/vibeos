# Parametric build script for the VibeOS K10 portable enclosure.
#
# Run inside Blender (tested with 5.3.1), e.g. via the Blender MCP `execute_blender_code` tool:
#     exec(open("<repo>/hardware/k10-enclosure/build_enclosure.py").read())
# It (re)builds every printable part in the collection "K10_Enclosure" of the scene
# "K10_Enclosure". It never touches other scenes.
#
# Coordinate frame = DFRobot's official K10 3D model (DFR0992_STL.stl) as imported:
#   X = board width (+X = side with buttons A/B), Y = board length (+Y = USB-C edge,
#   -Y = gold-finger edge), Z = thickness (+Z = screen side). 1 Blender unit = 1 mm.
#   PCB: x -26.18..25.22, y -41.5..41.5, z 1.02..2.63. Screen frame top z 6.35.
# Every dimension below that comes from the board model is marked [M]; assumed parts
# (battery, charge module, slide switch, inserts) are marked [A]. See README.md.

import math

import bmesh
import bpy

SCENE = "K10_Enclosure"
PARTS = "K10_Enclosure"
TMP = "K10_Enclosure_Cutters"

# ---------------------------------------------------------------- parameters
CL = 0.3  # board-to-wall clearance
XL, XR = -32.48, 31.52  # case outer X (PCB centre x = -0.48 [M]); 64.0 mm wide
YB, YT = -44.2, 44.2  # case outer Y; 88.4 mm tall
ZF, ZK = 8.45, -19.3  # front face / back face; 27.75 mm thick
ZS = 1.0  # split plane = PCB underside (z 1.02 [M])
R_OUT, R_EDGE = 6.0, 1.5  # plan-view corner radius, front/back edge 45-degree chamfer

TRAY = (-26.48, 25.52, -41.8, 41.8)  # board pocket: PCB outline [M] + CL
SCREEN_WIN = (-22.5, 21.5, -31.25, 27.15)  # active area x -22.1..21.1, y -30.85..26.75 [M] + 0.4
SENSOR_SLOT = (-19.5, 24.8, 37.3, 40.9)  # mics (x -0.4, 23.0), light (9.5), AHT20 (16.0), y 39.4 [M]
LED_WIN = (-10.0, 9.0, -36.3, -33.2)  # PCB slot over the 3 RGB LEDs, x -8.9..8.2, y -34.2.. [M]
SCREWS = [(-29.48, 39.5), (28.52, 39.5), (-29.48, -39.5), (28.52, -39.5)]
BTN_Y = {"A": 28.49, "B": 15.49}  # side-switch actuator centres [M] (face x 26.21, z -1.51..-0.14)
BTN_Z = -0.825
USB_K10 = (-0.48, -0.08)  # K10 USB-C centre x, z [M] (x -4.95..3.99, z -2.18..2.02)
CAM = (-0.48, 18.70)  # camera lens centre [M], lens bottom z -3.97
CAM_HALF_ANGLE = math.radians(20)

BAT = (50.0, 34.0, 10.3)  # [A] 103450 LiPo L x W x H
BAY_X = (-26.48, 25.5)  # 51.98 for 50 mm cell + protection board
BAY_Y = (-26.7, 8.3)  # 35 = 34 + 1
BAY_TOP = -6.2  # retainer plate sits z -6.2..-5.0; lowest board part above is z -4.55 [M]
FLOOR = -17.3  # inner floor (back wall 2.0)

MOD = (9.0, 26.6, 13.2, 41.8)  # [A] TP4056 USB-C board 28 x 17 pocket (x0, x1, y0, y1)
MOD_Z = -12.5  # module PCB underside; USB-C on top, z -10.9..-7.6
SW = (-34.5, -10.0)  # [A] SS12D00 slide switch lever centre (y, z), right side
RET_BOSSES = [(-14, 10.7), (14, 10.7), (-14, -29.1), (14, -29.1)]

# ---------------------------------------------------------------- helpers
SEG = 8


def rrect(x0, x1, y0, y1, r, seg=SEG):
    r = max(0.01, min(r, (x1 - x0) / 2 - 1e-3, (y1 - y0) / 2 - 1e-3))
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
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
        return (w, u, v)
    return (u, w, v)  # "Y": u -> x, v -> z


def col(name):
    sc = bpy.data.scenes[SCENE]
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    return c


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
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col(collection).objects.link(ob)
    return ob


def box(name, x0, x1, y0, y1, z0, z1, r=0.01, axis="Z", collection=TMP):
    """Rounded-corner prism; for axis X/Y the (u, v) rectangle is (y, z) / (x, z)."""
    p = rrect(x0, x1, y0, y1, r)
    return loft(name, [(z0, p), (z1, p)], axis, collection)


def cyl(name, cu, cv, r, w0, w1, axis="Z", n=48):
    p = circ(cu, cv, r, n)
    return loft(name, [(w0, p), (w1, p)], axis)


def cone(name, cu, cv, r0, r1, w0, w1, axis="Z", n=64):
    return loft(name, [(w0, circ(cu, cv, r0, n)), (w1, circ(cu, cv, r1, n))], axis)


def chamfer_hole(name, rect, r, w0, w_straight, w1, grow, axis="Z"):
    """Straight hole from w0 to w_straight, then 45 deg chamfer growing by `grow` up to w1."""
    x0, x1, y0, y1 = rect
    a = rrect(x0, x1, y0, y1, r)
    b = rrect(x0 - grow, x1 + grow, y0 - grow, y1 + grow, r + grow)
    return loft(name, [(w0, a), (w_straight, a), (w1, b)], axis)


def chamfered_box(name, x0, x1, y0, y1, z0, z1, R, c, collection=TMP):
    """Rounded-corner plan outline with 45-degree chamfers on the bottom and top edges
    (both are bed-side edges of a printed part, where a fillet would overhang)."""
    secs = [
        (z0, rrect(x0 + c, x1 - c, y0 + c, y1 - c, R - c)),
        (z0 + c, rrect(x0, x1, y0, y1, R)),
        (z1 - c, rrect(x0, x1, y0, y1, R)),
        (z1, rrect(x0 + c, x1 - c, y0 + c, y1 - c, R - c)),
    ]
    return loft(name, secs, "Z", collection)


def apply_bools(target, ops):
    """ops: [(cutter_obj, 'DIFFERENCE'|'UNION'|'INTERSECT')], applied in order with the Manifold solver."""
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


def move_to_parts(ob):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    col(PARTS).objects.link(ob)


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


# ---------------------------------------------------------------- shared cutters
def usb_cutters(tag):
    ux, uz = USB_K10
    return [
        # K10 USB-C: opening + recess for the plug overmould (leaves 0.8 mm wall)
        box(f"{tag}_usbk10", ux - 4.9, ux + 4.9, uz - 2.6, uz + 2.53, 40.0, 46.0, r=1.0, axis="Y"),
        box(f"{tag}_usbk10_rec", ux - 6.32, ux + 6.32, uz - 3.52, uz + 3.53, 43.4, 46.0, r=1.8, axis="Y"),
    ]


def scoop_cutters(tag):
    out = []
    for k, yc in BTN_Y.items():
        out.append(box(f"{tag}_scoop{k}", yc - 5.5, yc + 5.5, BTN_Z - 3.4, BTN_Z + 3.4, 29.72, 34.0, r=3.0, axis="X"))
    return out


# ---------------------------------------------------------------- parts
def build_front():
    shell = chamfered_box("Front_Shell", XL, XR, YB, YT, ZK, ZF, R_OUT, R_EDGE)
    x0, x1, y0, y1 = TRAY
    cutters = [
        box("f_split", XL - 5, XR + 5, YB - 5, YT + 5, ZK - 5, ZS),
        # board pocket, stepped to the board's front profile [M]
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
        # M2 x 8 countersunk (ISO 10642, head 3.8 mm): 0.3 mm recess + 90-degree seat
        cutters.append(loft(f"f_csink{i}", [(ZF - 1.15, circ(sx, sy, 1.15)), (ZF - 0.3, circ(sx, sy, 2.0)), (ZF + 1, circ(sx, sy, 2.0))]))
    cutters += usb_cutters("f") + scoop_cutters("f")
    diff(shell, *cutters)
    move_to_parts(shell)
    return shell


def build_back(name="Back_Shell", kickstand=False):
    shell = chamfered_box(name, XL, XR, YB, YT, ZK, ZF, R_OUT, R_EDGE)
    x0, x1, y0, y1 = TRAY
    diff(
        shell,
        box("b_split", XL - 5, XR + 5, YB - 5, YT + 5, ZS, ZF + 5),
        box("b_cav", x0, x1, y0, y1, FLOOR, ZS + 1, r=0.5),
        box("b_cav_wires", 25.0, 27.3, -28.0, 34.0, FLOOR, ZS + 1, r=0.3),  # wire channel / plug bend
        box("b_cav_btn", 25.0, 27.6, 9.5, 34.0, -3.0, ZS + 1, r=0.3),  # button-cap flanges
        box("b_cav_modc", 25.0, 26.95, 33.5, 41.8, FLOOR, -5.0, r=0.3),  # module corner (below inserts)
        box("b_cav_sw", 25.0, 27.3, -39.5, -29.5, FLOOR, -7.5, r=0.3),  # switch body
    )
    # internal features
    feats = [
        box("b_rib_top", -26.7, 25.7, BAY_Y[1], BAY_Y[1] + 1.2, FLOOR - 0.5, BAY_TOP),
        box("b_rib_bot", -26.7, 25.7, BAY_Y[0] - 1.2, BAY_Y[0], FLOOR - 0.5, BAY_TOP),
        box("b_post1", 25.5, 26.3, -24.0, -21.0, FLOOR - 0.5, -9.0),
        box("b_post2", 25.5, 26.3, 1.0, 4.0, FLOOR - 0.5, -9.0),
        cone("b_cam_tube", CAM[0], CAM[1], 3.2 + 1.2 + 15.0 * math.tan(CAM_HALF_ANGLE), 4.4, ZK + 0.2, -4.3),
        box("b_mod_ledge1", 9.6, MOD[1], MOD[2], MOD[2] + 1.8, FLOOR - 0.5, MOD_Z),
        box("b_mod_ledge2", 9.6, MOD[1], 38.6, MOD[3] + 0.05, FLOOR - 0.5, MOD_Z),
        box("b_mod_stop", 9.6, 26.0, MOD[2] - 1.2, MOD[2], FLOOR - 0.5, -10.6),
        box("b_mod_wall", 7.8, MOD[0], 30.0, MOD[3] + 0.05, FLOOR - 0.5, -10.0),
        box("b_mod_rib", MOD[1] + 0.3, 27.35, MOD[2], 33.4, FLOOR - 0.5, -10.0),
        box("b_sw_shelf", 23.4, 27.35, -39.2, -29.8, FLOOR - 0.5, SW[1] - 1.75),
        box("b_sw_stop1", 23.4, 27.35, -40.2, -39.0, FLOOR - 0.5, SW[1] + 2.0),
        box("b_sw_stop2", 23.4, 27.35, -30.0, -28.8, FLOOR - 0.5, SW[1] + 2.0),
    ]
    for i, (bx, by) in enumerate(RET_BOSSES):
        feats.append(cyl(f"b_ret_boss{i}", bx, by, 2.4, FLOOR - 0.5, BAY_TOP))
    # PCB support lips under free stretches of the board edge [M], 45-degree underside
    for i, (lx0, lx1, ly0, ly1, side) in enumerate(
        [
            (-25.5, 24.5, -41.85, -40.6, "y-"),
            (5.0, 21.0, 40.6, 41.85, "y+"),
            (-26.55, -25.4, 14.0, 40.0, "x-"),
            (-26.55, -25.4, -41.5, -32.0, "x-"),
            (24.4, 25.6, -41.5, -37.6, "x+"),
            (24.4, 25.6, 38.6, 41.5, "x+"),
        ]
    ):
        w = (ly1 - ly0) if side[0] == "y" else (lx1 - lx0)
        top = rrect(lx0, lx1, ly0, ly1, 0.1)
        if side == "y-":
            bot = rrect(lx0, lx1, ly0, ly0 + 0.3, 0.1)
        elif side == "y+":
            bot = rrect(lx0, lx1, ly1 - 0.3, ly1, 0.1)
        elif side == "x-":
            bot = rrect(lx0, lx0 + 0.3, ly0, ly1, 0.1)
        else:
            bot = rrect(lx1 - 0.3, lx1, ly0, ly1, 0.1)
        feats.append(loft(f"b_lip{i}", [(ZS - w + 0.3, bot), (ZS, top)]))
    if kickstand:
        feats += kickstand_shell_features()
    union(shell, *feats)

    cutters = [
        cone("b_cam_hole", CAM[0], CAM[1], 3.2 + 16.7 * math.tan(CAM_HALF_ANGLE), 3.2 - 0.3 * math.tan(CAM_HALF_ANGLE), ZK - 1.7, -4.0),
        box("b_bay_clear", BAY_X[0], BAY_X[1], BAY_Y[0], BAY_Y[1], FLOOR, BAY_TOP + 0.01, r=0.5),
        # side buttons: shaft holes 5.0 x 2.2 through the 2.1 mm wall behind each scoop
        *[box(f"b_btn{k}", yc - 2.5, yc + 2.5, BTN_Z - 1.1, BTN_Z + 1.1, 27.0, 33.0, r=0.8, axis="X") for k, yc in BTN_Y.items()],
        # microSD (socket x 10.6..25.1, y -30.6..-15.9 [M]); push the card with a pen tip
        chamfer_hole("b_sd", (-29.0, -17.4, -1.6, 0.2), 0.5, 25.0, 30.0, XR + 0.01, 1.52, axis="X"),
        # speaker grille in the left wall (speaker x -25.9..-10.4, y -31..-11.6, faces -Z [M])
        *[box(f"b_spk{i}", y - 0.8, y + 0.8, -4.6, -1.6, -34.0, -26.0, r=0.7, axis="X") for i, y in enumerate([-28.0, -25.4, -22.8, -20.2, -17.6, -15.0])],
        # charge-module USB-C on the top edge (+ plug recess)
        box("b_usbchg", 13.1, 22.5, -11.05, -7.45, 40.0, 46.0, r=1.2, axis="Y"),
        box("b_usbchg_rec", 11.5, 24.1, -12.75, -5.75, 43.4, 46.0, r=2.0, axis="Y"),
        # slide switch lever slot + finger recess (lever sits below the surface)
        box("b_sw_slot", SW[0] - 1.75, SW[0] + 1.75, SW[1] - 1.0, SW[1] + 1.0, 26.0, 30.5, r=0.5, axis="X"),
        box("b_sw_rec", SW[0] - 4.0, SW[0] + 4.0, SW[1] - 3.0, SW[1] + 3.0, 29.0, 34.0, r=2.5, axis="X"),
        # lanyard: L-shaped 2.6 mm channel in the top-left corner
        cyl("b_lan_y", -29.48, -15.5, 1.3, 36.0, 47.0, axis="Y"),
        cyl("b_lan_z", -29.48, 37.2, 1.3, ZK - 1.0, -14.2),
        text_cutter("b_txt_chg", "CHG", 17.8, YT - 0.5, -15.6, 3.2, 1.0, (math.radians(90), 0, math.radians(180))),
        text_cutter("b_txt_usb", "USB", USB_K10[0], YT - 0.5, -6.6, 3.2, 1.0, (math.radians(90), 0, math.radians(180))),
    ]
    for i, (sx, sy) in enumerate(SCREWS):
        cutters.append(cyl(f"b_insert{i}", sx, sy, 1.6, -3.5, ZS + 1))  # [A] M2 x 3 x 3.2 heat-set insert
        cutters.append(cone(f"b_insert_ch{i}", sx, sy, 1.6, 2.0, ZS - 0.4, ZS + 0.01))
    for i, (bx, by) in enumerate(RET_BOSSES):
        cutters.append(cyl(f"b_ret_pilot{i}", bx, by, 0.85, BAY_TOP - 7.0, BAY_TOP + 1))  # M2 self-tapping
    cutters += usb_cutters("b") + scoop_cutters("b")
    if kickstand:
        cutters += kickstand_shell_cutters()
    diff(shell, *cutters)
    move_to_parts(shell)
    return shell


def build_cap(key):
    yc, zc = BTN_Y[key], BTN_Z
    # nose (touches actuator, 0.19 mm gap), flat flange, 45-degree flange, shaft, head
    secs = [
        (26.40, rrect(yc - 1.2, yc + 1.2, zc - 0.6, zc + 0.6, 0.4)),
        (26.80, rrect(yc - 1.2, yc + 1.2, zc - 0.6, zc + 0.6, 0.4)),
    ]
    nose = loft(f"cap{key}_nose", secs, "X")
    fl = loft(
        f"Button_Cap_{key}",
        [
            (26.78, rrect(yc - 3.1, yc + 3.1, zc - 1.7, zc + 1.7, 0.8)),
            (27.00, rrect(yc - 3.1, yc + 3.1, zc - 1.7, zc + 1.7, 0.8)),
            (27.80, rrect(yc - 2.3, yc + 2.3, zc - 0.9, zc + 0.9, 0.6)),
            (30.95, rrect(yc - 2.3, yc + 2.3, zc - 0.9, zc + 0.9, 0.6)),
            (31.30, rrect(yc - 1.95, yc + 1.95, zc - 0.55, zc + 0.55, 0.3)),
        ],
        "X",
    )
    union(fl, nose)
    move_to_parts(fl)
    return fl


def build_retainer():
    z0, z1 = BAY_TOP, BAY_TOP + 1.2
    plate = box("Battery_Retainer", -26.2, 25.3, -31.3, 12.9, z0, z1, r=2.0)
    cutters = [box(f"r_vent{i}", x - 1.5, x + 1.5, -22.0, 4.0, z0 - 1, z1 + 1, r=1.5) for i, x in enumerate([-19.0, -9.5, 0.0, 9.5, 19.0])]
    cutters.append(box("r_wires", 22.8, 26.0, -14.0, -3.0, z0 - 1, z1 + 1, r=1.0))
    cutters += [cyl(f"r_hole{i}", bx, by, 1.2, z0 - 1, z1 + 1) for i, (bx, by) in enumerate(RET_BOSSES)]
    diff(plate, *cutters)
    move_to_parts(plate)
    return plate


# ---------------------------------------------------------------- desk cradle
CRADLE_X = 110.0  # placed beside the case in the scene
TILT = math.radians(20)


def cradle_profile():
    """Side profile in (y, z): device leans back 20 deg, bottom-front edge at P0."""
    T = (ZF - ZK) + 0.8  # device thickness + 0.4 clearance per side
    u = (math.sin(TILT), math.cos(TILT))  # device up
    n = (-math.cos(TILT), math.sin(TILT))  # device front normal
    m = (-n[0], -n[1])  # toward device back
    P0 = (-14.0, 13.5)
    P1 = (P0[0] + T * m[0], P0[1] + T * m[1])
    L1 = (P0[0] + 7 * u[0], P0[1] + 7 * u[1])
    L1f = (L1[0] + 4 * n[0], L1[1] + 4 * n[1])
    B1 = (P1[0] + 45 * u[0], P1[1] + 45 * u[1])
    B1b = (B1[0] + 5 * m[0], B1[1] + 5 * m[1])
    main = [(-32.0, 0.0), (46.0, 0.0), (46.0, 7.0), B1b, B1, P1, P0, L1, L1f, (-32.0, 8.0)]
    # end stops beside the device (lower than the switch recess on the right side)
    A = (P0[0] + 4 * n[0], P0[1] + 4 * n[1])
    B = (A[0] + 5 * u[0], A[1] + 5 * u[1])
    D = (P1[0] + 5 * m[0], P1[1] + 5 * m[1])
    C = (D[0] + 5 * u[0], D[1] + 5 * u[1])
    stop = [(A[0], 0.0), (D[0], 0.0), D, C, B, A]
    return main, stop, P0, u, m


def _prism_from_profile(name, pts, x0, x1):
    """Extrude a CCW (y, z) polygon along X between x0 and x1."""
    bm = bmesh.new()
    a = [bm.verts.new((x0, y, z)) for y, z in pts]
    b = [bm.verts.new((x1, y, z)) for y, z in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(a)))
    bm.faces.new(b)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    col(TMP).objects.link(ob)
    return ob


def _bevel(ob, width):
    m = ob.modifiers.new("bev", "BEVEL")
    m.width = width
    m.segments = 3
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(30)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    bpy.data.meshes.remove(old)


def build_cradle():
    main, stop, P0, u, m = cradle_profile()
    hw = (XR - XL) / 2 + 0.4  # 32.4
    base = _prism_from_profile("Desk_Cradle", main, -hw - 4.0, hw + 4.0)
    s1 = _prism_from_profile("c_stop1", stop, hw, hw + 4.0 + 0.5)
    s2 = _prism_from_profile("c_stop2", stop, -hw - 4.0 - 0.5, -hw)
    union(base, s1, s2)
    diff(base, box("c_trim", -hw - 4.0 - 1, -hw - 4.0, -60, 80, -1, 80), box("c_trim2", hw + 4.0, hw + 5.0, -60, 80, -1, 80))
    _bevel(base, 1.2)  # one bevel pass on the merged body: no touching edges between parts
    # flat underside: stick 4 self-adhesive 10 mm silicone bumpers at (+-28, -24) and (+-28, 38)
    base.location.x = CRADLE_X
    move_to_parts(base)
    return base


# ---------------------------------------------------------------- carabiner back-shell variant
# Optional back shell with a D-shaped carabiner eye on the top edge (+Y). The eye is a flat
# plate in the bottom (bed-side) layers of the back shell; the slot runs along Z, so it prints
# with vertical walls and no bridge, and the hanging load (+Y) stays in the layer plane.
# Placement on the top face: centred on the device (x -0.48), between the lanyard channel
# (x -29.48) and the "CHG" label (x >= 14.5); the band ends at z -13.3, below the K10 USB-C
# recess (z >= -3.6), the "USB" label (z >= -7.6) and the charge-port recess (z >= -12.75).
CB_XC = USB_K10[0]  # eye centred on the device's centre of mass line: it hangs level
CB_Z = (ZK, -13.3)  # eye thickness 6.0 mm, bed side
CB_RI, CB_RO = 6.0, 11.0  # slot / outer arch radius -> 5 mm bar around the carabiner
CB_FLOOR, CB_RFI = 0.5, 1.5  # slot floor pad above the top face, fillets inside the slot
CB_RF = CB_FLOOR + CB_RFI  # concave root fillets outside (centres level with the arch centre)
CB_C, CB_CS = 1.0, 0.6  # 45-degree chamfers: outer edges / slot edges
CB_YIN = YT - 2.2  # eye base sunk into the 2.4 mm top wall (inner face y 41.8)


def _arc(cx, cy, r, a0, a1, n):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]


def carabiner_outline(g):
    """Outer eye outline (x, y), CCW, inset by g; arc centres stay fixed so every g has the same points."""
    yc = YT + CB_RF
    xl, xr = CB_XC - CB_RO - CB_RF, CB_XC + CB_RO + CB_RF  # root fillet centres
    pts = [(xl, CB_YIN), (xr, CB_YIN)]
    pts += _arc(xr, yc, CB_RF + g, 270, 180, 6)
    pts += _arc(CB_XC, yc, CB_RO - g, 0, 180, 32)[1:-1]
    pts += _arc(xl, yc, CB_RF + g, 360, 270, 6)
    return pts


def carabiner_slot(g):
    """D-shaped slot (x, y), CCW, grown by g: flat floor CB_FLOOR above the top face, round arch."""
    yc = YT + CB_RF
    pts = _arc(CB_XC + CB_RI - CB_RFI, yc, CB_RFI + g, 270, 360, 6)
    pts += _arc(CB_XC, yc, CB_RI + g, 0, 180, 32)[1:-1]
    pts += _arc(CB_XC - CB_RI + CB_RFI, yc, CB_RFI + g, 180, 270, 6)
    return pts


def build_carabiner_back():
    """Back shell + carabiner eye. Same geometry as build_back() below the top face."""
    shell = build_back("Carabiner_Back_Shell")
    z0, z1 = CB_Z
    eye = loft("cb_eye", [(z0, carabiner_outline(CB_C)), (z0 + CB_C, carabiner_outline(0)), (z1 - CB_C, carabiner_outline(0)), (z1, carabiner_outline(CB_C))])
    slot = loft("cb_slot", [(z0 - 1, carabiner_slot(CB_CS + 1)), (z0 + CB_CS, carabiner_slot(0)), (z1 - CB_CS, carabiner_slot(0)), (z1 + 1, carabiner_slot(CB_CS + 1))])
    diff(eye, slot)
    union(shell, eye)
    return shell


# ---------------------------------------------------------------- fold-out kickstand (option)
# Alternative to the desk cradle: back shell "Kickstand_Back_Shell" with a hinge slot, and a leaf
# "Kickstand_Leaf" that folds out to a hard stop. The leaf clips in: two stub axles on spring arms
# snap into holes in the slot walls; no pin, no glue. Everything on the shell stays inside the back
# face, so it still prints back-down without supports.
KS_LEAN = math.radians(30)  # screen leans back 30 deg; at 20 deg this 28 mm deep case tips forward (README)
KS_OPEN = math.radians(45)  # leaf-to-back angle at the stop
KS_PIN = (33.8, -17.2)  # hinge axis (y, z): 2.1 mm inside the back face, above the camera tube
KS_A = KS_PIN[1] - ZK  # 2.1: pin height above the back face
KS_T = 2.6  # leaf thickness
KS_KR = 2.2  # knuckle radius
KS_X = (-22.48, 21.52)  # leaf width 44, centred on the case
KS_KX = (-22.48, 5.5)  # knuckle width, kept left of the charge-module wall (x 7.8)
KS_NECK = -1.5  # leaf narrows to the knuckle width above this (rel. pin); parts above may swing into the slot
KS_LUG_W = 3.0  # width of each spring arm / knuckle lug carrying a stub axle
KS_SLIT = 2.0  # slit beside each arm (arm deflects ~1.1 mm inward to clip in)
KS_SLIT_END = -17.0  # slits run from the knuckle down to here (rel. pin): ~17 mm spring arms
KS_STUB_R = 1.2  # stub axle: 0.7 mm cylinder then 45-deg cone (0.5 mm tip radius)
KS_STUB_CYL, KS_STUB_CONE = 0.7, 0.7
KS_STUB_HOLE_R, KS_STUB_HOLE_D = 1.3, 1.5  # blind holes in the slot walls
KS_RIM = 0.8  # 45-deg lead-in on the slot side walls: cams the stubs in when the leaf is pushed home
KS_MAG = (-0.48, -32.5)  # [A] pair of 6 x 2 mm disc magnets (x, y) holding the leaf closed
KS_MAG_R = 3.05  # 6.1 mm press-fit pockets; each pocket's 0.6 mm floor faces the other magnet
KS_MAG_FLOOR = 0.6
# the leaf's 45-deg end face lands flat on the slot's +y wall at KS_OPEN:
KS_STOP = KS_A * (math.cos(KS_OPEN) + math.sin(KS_OPEN))


def ks_desk():
    """Standing on the kickstand: the case rests on its bottom-back edge Q and the leaf foot.
    Returns Q, the desk 'up' direction in the device (y, z) frame, and the pin height above the desk."""
    Q = (YB, ZK + R_EDGE)
    up = (math.cos(KS_LEAN), math.sin(KS_LEAN))
    vP = (KS_PIN[0] - Q[0]) * up[0] + (KS_PIN[1] - Q[1]) * up[1]
    return Q, up, vP


def ks_foot_y(z_rel):
    """y (rel. pin) of the leaf's foot face at height z_rel: the desk line seen from the folded leaf."""
    _, _, vP = ks_desk()
    a = KS_LEAN - KS_OPEN
    return (-vP - z_rel * math.sin(a)) / math.cos(a)


def _ks_abs(pts):
    return [(KS_PIN[0] + y, KS_PIN[1] + z) for y, z in pts]


def kickstand_shell_features():
    yp, zp = KS_PIN
    return [
        # hinge block between the left wall and the module wall (clear of the camera tube, y < 28.6)
        box("ks_block", XL + 5.9, 8.9, yp - 4.5, yp + KS_STOP + 2.0, FLOOR - 0.5, zp + KS_KR + 2.4, r=0.5),
        cyl("ks_mag_boss", KS_MAG[0], KS_MAG[1], 4.6, FLOOR - 0.5, ZK + KS_MAG_FLOOR + 2.1),
    ]


def kickstand_shell_cutters():
    yp, zp = KS_PIN
    x0, x1 = KS_KX[0] - 0.3, KS_KX[1] + 0.3
    y0, y1 = yp - 2.5, yp + KS_STOP
    rim_out = [(x0 - KS_RIM, y0), (x1 + KS_RIM, y0), (x1 + KS_RIM, y1), (x0 - KS_RIM, y1)]
    rim_in = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [
        # slot for the knuckle; open to the bed, 5.5 mm bridge on top
        box("ks_slot", x0, x1, y0, y1, ZK - 1, zp + KS_KR + 0.4, r=0.3),
        loft("ks_rim", [(ZK - 1, rim_out), (ZK, rim_out), (ZK + KS_RIM, rim_in)]),  # lead-in chamfers
        cyl("ks_stub_l", yp, zp, KS_STUB_HOLE_R, x0 - KS_STUB_HOLE_D, x0 + 0.5, axis="X"),
        cyl("ks_stub_r", yp, zp, KS_STUB_HOLE_R, x1 - 0.5, x1 + KS_STUB_HOLE_D, axis="X"),
        # magnet goes in from inside the case: its pull toward the leaf seats it on the 0.6 mm floor
        cyl("ks_mag", KS_MAG[0], KS_MAG[1], KS_MAG_R, ZK + KS_MAG_FLOOR, ZK + KS_MAG_FLOOR + 4.0),
    ]


def build_kickstand():
    A, T, r = KS_A, KS_T, KS_KR
    yfo, yfi = ks_foot_y(-A - T), ks_foot_y(-A)
    plate = _prism_from_profile("Kickstand_Leaf", _ks_abs([(yfo, -A - T), (KS_NECK, -A - T), (KS_NECK, -A), (yfi, -A)]), *KS_X)
    c45 = r * math.cos(math.radians(45))
    arc = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in range(-45, 226, 10)]
    knuckle = [(-3.0, -A - T), (A - T * math.tan(KS_OPEN), -A - T), (A, -A)] + arc + [(-c45, -c45), (-A, -A), (-3.0, -A)]
    kn = _prism_from_profile("ks_knuckle", _ks_abs(knuckle), *KS_KX)
    union(plate, kn)
    yp, zp = KS_PIN
    z_out = zp - A - T
    apply_bools(plate, [(box("ks_plan", KS_X[0], KS_X[1], yp + min(yfo, yfi) - 1.0, yp + 10.0, z_out - 1, zp + 5, r=6.0), "INTERSECT")])
    # stub axles on the outer faces of the two end lugs
    k0, k1 = KS_KX
    c, e = KS_STUB_CYL, KS_STUB_CYL + KS_STUB_CONE
    tip = KS_STUB_R - KS_STUB_CONE
    union(
        plate,
        loft("ks_stub_l", [(k0 - e, circ(yp, zp, tip)), (k0 - c, circ(yp, zp, KS_STUB_R)), (k0 + 0.5, circ(yp, zp, KS_STUB_R))], "X"),
        loft("ks_stub_r", [(k1 - 0.5, circ(yp, zp, KS_STUB_R)), (k1 + c, circ(yp, zp, KS_STUB_R)), (k1 + e, circ(yp, zp, tip))], "X"),
    )
    ys0, ys1 = yp + KS_SLIT_END, yp + 6.0
    diff(
        plate,
        # slits free the two end lugs as spring arms (rounded slit ends against cracking)
        box("ks_slit_l", k0 + KS_LUG_W, k0 + KS_LUG_W + KS_SLIT, ys0, ys1, z_out - 1, zp + 5, r=0.99),
        box("ks_slit_r", k1 - KS_LUG_W - KS_SLIT, k1 - KS_LUG_W, ys0, ys1, z_out - 1, zp + 5, r=0.99),
        box("ks_slit_ro", k1, k1 + KS_SLIT, ys0, yp + KS_NECK + 1.0, z_out - 1, zp + 5, r=0.99),
        # magnet pocket opens on the outer face; the 0.6 mm floor faces the shell magnet
        cyl("ks_mag_l", KS_MAG[0], KS_MAG[1], KS_MAG_R, z_out - 1, z_out + T - KS_MAG_FLOOR),
    )
    move_to_parts(plate)
    return plate


# ---------------------------------------------------------------- run
OWN_PARTS = {"Front_Shell", "Back_Shell", "Button_Cap_A", "Button_Cap_B", "Battery_Retainer", "Desk_Cradle", "Kickstand_Back_Shell", "Kickstand_Leaf", "Carabiner_Back_Shell"}


def clear_parts():
    """Remove the parts this script builds (other objects in the collection are left alone)."""
    for name in (PARTS, TMP):
        c = bpy.data.collections.get(name)
        if c:
            for ob in list(c.objects):
                if name == PARTS and ob.name not in OWN_PARTS:
                    continue
                me = ob.data if ob.type == "MESH" else None
                bpy.data.objects.remove(ob, do_unlink=True)
                if me and me.users == 0:
                    bpy.data.meshes.remove(me)


def check_manifold(ob):
    """Topology check after welding coincident vertices (as an STL reader would)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    vol = bm.calc_volume(signed=True)
    shells = 0
    seen = set()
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
    dims = [round(d, 2) for d in ob.dimensions]
    bm.free()
    return {"non_manifold_edges": non_manifold, "boundary_edges": boundary, "volume_mm3": round(vol, 1), "shells": shells, "faces": len(ob.data.polygons), "dims": dims}


def build_all():
    bpy.context.window.scene = bpy.data.scenes[SCENE]
    clear_parts()
    col(PARTS)
    col(TMP)
    parts = [build_front(), build_back(), build_cap("A"), build_cap("B"), build_retainer(), build_cradle()]
    parts += [build_back("Kickstand_Back_Shell", kickstand=True), build_kickstand()]
    parts.append(build_carabiner_back())  # optional variant, same place as Back_Shell
    tmp = bpy.data.collections.get(TMP)
    leftovers = [o.name for o in tmp.objects] if tmp else []
    return {p.name: check_manifold(p) for p in parts}, leftovers


result = {}
report, leftovers = build_all()
result = {"parts": report, "leftover_cutters": leftovers}
