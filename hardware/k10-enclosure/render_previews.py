# Preview renders + STL export for the K10 enclosure. Run in Blender after build_enclosure.py:
#     K10_DIR = "<repo>/hardware/k10-enclosure"; exec(open(K10_DIR + "/render_previews.py").read())
# Optional reference: import DFRobot's DFR0992_STL.stl into collection "K10_Reference" and run
# "Separate by loose parts" so the board shows in the renders (not shipped in this repo).
import math
import os

import bpy
from mathutils import Matrix, Vector

HERE = globals().get("K10_DIR") or (os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.getcwd())
SC = bpy.data.scenes["K10_Enclosure"]
bpy.context.window.scene = SC

DEVICE_PARTS = ["Front_Shell", "Back_Shell", "Button_Cap_A", "Button_Cap_B", "Battery_Retainer"]
KS_PARTS = ["Front_Shell", "Kickstand_Back_Shell", "Button_Cap_A", "Button_Cap_B", "Battery_Retainer"]
KS_SCENE_X = -110.0  # where the kickstand renders stand the device (the cradle is at +110)
COLORS = {
    "Front_Shell": (0.10, 0.11, 0.13, 1),
    "Back_Shell": (0.20, 0.22, 0.25, 1),
    "Button_Cap_A": (0.95, 0.45, 0.10, 1),
    "Button_Cap_B": (0.95, 0.45, 0.10, 1),
    "Battery_Retainer": (0.30, 0.55, 0.85, 1),
    "Desk_Cradle": (0.16, 0.17, 0.19, 1),
    "Kickstand_Back_Shell": (0.20, 0.22, 0.25, 1),
    "Kickstand_Leaf": (0.95, 0.45, 0.10, 1),
    "PH_Battery_103450": (0.15, 0.45, 0.85, 1),
    "PH_Module_PCB": (0.75, 0.15, 0.15, 1),
    "PH_Module_USBC": (0.80, 0.80, 0.82, 1),
    "PH_Switch_Body": (0.10, 0.10, 0.10, 1),
    "PH_Switch_Lever": (0.85, 0.85, 0.85, 1),
}


def setup():
    SC.render.engine = "BLENDER_WORKBENCH"
    sh = SC.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_shadows = True
    sh.shadow_intensity = 0.35
    sh.show_specular_highlight = True
    SC.render.film_transparent = False
    if SC.world is None:
        SC.world = bpy.data.worlds.new("K10_World")
    SC.world.color = (0.86, 0.87, 0.89)
    SC.render.resolution_x, SC.render.resolution_y = 1600, 1200
    for name, c in COLORS.items():
        ob = bpy.data.objects.get(name)
        if ob:
            ob.color = c
    ref = bpy.data.collections.get("K10_Reference")
    if ref:
        for ob in ref.objects:
            ob.color = (0.30, 0.31, 0.30, 1)
        for name, c in (("K10_Board_Ref.100", (0.05, 0.18, 0.12, 1)), ("K10_Board_Ref.222", (0.02, 0.02, 0.02, 1)), ("K10_Board_Ref.422", (0.05, 0.12, 0.30, 1))):
            ob = bpy.data.objects.get(name)
            if ob:
                ob.color = c


def camera():
    cd = bpy.data.cameras.get("K10_Cam") or bpy.data.cameras.new("K10_Cam")
    cam = bpy.data.objects.get("K10_Cam") or bpy.data.objects.new("K10_Cam", cd)
    if cam.name not in SC.collection.objects:
        SC.collection.objects.link(cam)
    cd.clip_start, cd.clip_end = 1, 5000
    SC.camera = cam
    return cam


def look(cam, loc, target, lens=70, ortho=None):
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type, cam.data.ortho_scale = "ORTHO", ortho
    else:
        cam.data.type, cam.data.lens = "PERSP", lens


def show(prefixes):
    for ob in SC.objects:
        if ob.type in {"MESH", "EMPTY"}:
            ob.hide_render = not any(ob.name.startswith(p) for p in prefixes)


def shot(cam, name):
    SC.render.filepath = os.path.join(HERE, "previews", name)
    bpy.ops.render.render(write_still=True)


def transformed(names, M):
    """Temporarily place the assembled device with matrix M; returns a restore callback."""
    obs = [ob for ob in SC.objects if any(ob.name == n or ob.name.startswith(n + ".") for n in names)]
    saved = [(ob, ob.matrix_world.copy()) for ob in obs]
    for ob, mw in saved:
        ob.matrix_world = M @ mw

    def restore():
        for ob, mw in saved:
            ob.matrix_world = mw

    return restore


def build_params():
    ns = {}
    src = open(os.path.join(HERE, "build_enclosure.py")).read().split("# ---------------------------------------------------------------- run")[0]
    exec(src, ns)
    return ns


def kickstand_matrices():
    """Device standing on the open kickstand (bottom-back edge at x = KS_SCENE_X, y = z = 0) and the leaf."""
    ns = build_params()
    Q, _, _ = ns["ks_desk"]()
    s, c = math.sin(ns["KS_LEAN"]), math.cos(ns["KS_LEAN"])
    R = Matrix(((1, 0, 0), (0, s, -c), (0, c, s)))
    M = R.to_4x4()
    M.translation = Vector((KS_SCENE_X, 0, 0)) - R @ Vector((0, Q[0], Q[1]))
    yp, zp = ns["KS_PIN"]
    hinge = Matrix.Translation((0, yp, zp)) @ Matrix.Rotation(ns["KS_OPEN"], 4, "X") @ Matrix.Translation((0, -yp, -zp))
    return M, M @ hinge


def desk_plane():
    me = bpy.data.meshes.new("K10_Desk_tmp")
    x0, x1, y0, y1 = KS_SCENE_X - 90, KS_SCENE_X + 90, -70, 130
    me.from_pydata([(x0, y0, -0.05), (x1, y0, -0.05), (x1, y1, -0.05), (x0, y1, -0.05)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("K10_Desk_tmp", me)
    SC.collection.objects.link(ob)
    ob.color = (0.70, 0.71, 0.72, 1)
    return ob


def cradle_device_matrix():
    ns = build_params()
    _, _, P0, u, m = ns["cradle_profile"]()
    t = ns["TILT"]
    s, c = math.sin(t), math.cos(t)
    R = Matrix(((1, 0, 0), (0, s, -c), (0, c, s)))
    edge = Vector((0, ns["YB"], ns["ZF"]))
    target = Vector((ns["CRADLE_X"], P0[0] + 0.4 * m[0], P0[1] + 0.4 * m[1]))
    T = target - R @ edge
    M = R.to_4x4()
    M.translation = T
    return M


def offset(names, dz=0.0, dx=0.0):
    for n in names:
        for ob in SC.objects:
            if ob.name == n or (n == "K10_Board_Ref" and ob.name.startswith("K10_Board_Ref")):
                ob.location.z += dz
                ob.location.x += dx
    bpy.context.view_layer.update()


def reset_positions():
    for ob in SC.objects:
        if ob.name in DEVICE_PARTS + KS_PARTS + ["Kickstand_Leaf"] or ob.name.startswith("K10_Board_Ref") or ob.name.startswith("PH_"):
            ob.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()


def render_all():
    reset_positions()
    setup()
    cam = camera()
    os.makedirs(os.path.join(HERE, "previews"), exist_ok=True)
    board = ["K10_Board_Ref"]
    # 1. assembled, front three-quarter
    show(DEVICE_PARTS + board)
    look(cam, (150, -210, 260), (0, -4, -4), lens=85)
    shot(cam, "01_front_three_quarter.png")
    # 2. back three-quarter (camera port, CHG / USB labels, switch)
    show(DEVICE_PARTS + board)
    look(cam, (190, 230, -200), (0, 4, -6), lens=85)
    shot(cam, "02_back_three_quarter.png")
    # 3. right side (button caps, microSD, switch)
    show(DEVICE_PARTS + board)
    look(cam, (320, 0, 0), (0, 0, -5), ortho=110)
    shot(cam, "03_right_side.png")
    # 4. back shell interior with placeholders for battery, charge module and switch
    show(["Back_Shell", "Button_Cap", "PH_"])
    look(cam, (60, -150, 260), (0, -2, -10), lens=75)
    shot(cam, "04_back_shell_interior.png")
    # 5. exploded
    show(DEVICE_PARTS + board + ["PH_"])
    offset(["Front_Shell"], dz=60)
    offset(board, dz=35)
    offset(["Battery_Retainer"], dz=12)
    offset(["Button_Cap_A", "Button_Cap_B"], dx=18)
    look(cam, (240, -300, 200), (0, 0, 10), lens=60)
    shot(cam, "05_exploded.png")
    offset(["Front_Shell"], dz=-60)
    offset(board, dz=-35)
    offset(["Battery_Retainer"], dz=-12)
    offset(["Button_Cap_A", "Button_Cap_B"], dx=-18)
    # 6. on the desk cradle (20 degrees)
    restore = transformed(DEVICE_PARTS + board, cradle_device_matrix())
    show(["Desk_Cradle"] + DEVICE_PARTS + board)
    look(cam, (110 + 230, -300, 190), (110, 12, 38), lens=70)
    shot(cam, "06_on_desk_cradle.png")
    look(cam, (110 + 330, 10, 40), (110, 10, 40), ortho=150)
    shot(cam, "07_cradle_side.png")
    restore()
    # 8. kickstand option, folded (back three-quarter)
    show(KS_PARTS + ["Kickstand_Leaf"] + board)
    look(cam, (190, 230, -200), (0, 4, -6), lens=85)
    shot(cam, "08_kickstand_folded.png")
    # 9./10. standing on the open kickstand (30 degrees)
    M, M_leaf = kickstand_matrices()
    restore = transformed(KS_PARTS + board, M)
    restore_leaf = transformed(["Kickstand_Leaf"], M_leaf)
    desk = desk_plane()
    show(KS_PARTS + ["Kickstand_Leaf", "K10_Desk_tmp"] + board)
    look(cam, (KS_SCENE_X + 190, -260, 170), (KS_SCENE_X, 25, 35), lens=70)
    shot(cam, "09_on_kickstand.png")
    look(cam, (KS_SCENE_X + 330, 25, 40), (KS_SCENE_X, 25, 40), ortho=150)
    shot(cam, "10_kickstand_side.png")
    me = desk.data
    bpy.data.objects.remove(desk, do_unlink=True)
    bpy.data.meshes.remove(me)
    restore_leaf()
    restore()


def export_stls():
    """One STL per printable part, in print orientation, millimetres."""
    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    rot = {
        "Front_Shell": Matrix.Rotation(math.pi, 4, "X"),  # face down
        "Back_Shell": Matrix.Identity(4),  # back down
        "Button_Cap_A": Matrix.Rotation(math.pi / 2, 4, "Y"),  # head down
        "Button_Cap_B": Matrix.Rotation(math.pi / 2, 4, "Y"),
        "Battery_Retainer": Matrix.Identity(4),
        "Desk_Cradle": Matrix.Identity(4),
        "Kickstand_Back_Shell": Matrix.Identity(4),  # back down
        "Kickstand_Leaf": Matrix.Identity(4),  # outer face down, knuckle up
    }
    files = {}
    for name, R in rot.items():
        ob = bpy.data.objects[name]
        me = ob.data.copy()
        me.transform(R)
        lo = [min(v.co[i] for v in me.vertices) for i in range(3)]
        hi = [max(v.co[i] for v in me.vertices) for i in range(3)]
        me.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
        tmp = bpy.data.objects.new(name + "_export", me)
        SC.collection.objects.link(tmp)
        bpy.ops.object.select_all(action="DESELECT")
        tmp.select_set(True)
        bpy.context.view_layer.objects.active = tmp
        path = os.path.join(HERE, "stl", f"k10_{name.lower()}.stl")
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, ascii_format=False, apply_modifiers=True, global_scale=1.0, use_scene_unit=False)
        files[os.path.basename(path)] = [round(h - l, 2) for l, h in zip(lo, hi)]
        bpy.data.objects.remove(tmp, do_unlink=True)
        bpy.data.meshes.remove(me)
    return files


render_all()
result = {"stl": export_stls()}
