# Landing page and marketing renders of the K10 all-in-one enclosure (VOS-074). The root README
# images come from render_readme.py.
#
#     /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python-exit-code 1 \
#         --python hardware/k10-allinone/render_hero.py
#
# Writes docs/media/k10-{hero,modes,keys,back,screens}.jpg and k10-turntable.gif (needs ffmpeg).
# Environment: HERO_SHOTS=hero,modes renders a subset; HERO_SAMPLES=64 and HERO_RES=50 (percent)
# for quick drafts; HERO_OUT=<dir> writes elsewhere.
#
# It reuses the all-in-one build and studio from render_previews.py (imported, so no STLs are
# exported) and places copies of the device: several devices, colourways and screens per
# shot. The K10 board is the build's stand-in (no DFRobot model). Screens are the off-device
# previews in docs/media/k10-screens/ (the current K10 UI). Techniques: docs/design/blender-render-notes.md.
import math
import os
import shutil
import subprocess
import sys
import tempfile

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from render_previews import *  # the build, studio and helpers; its __main__ block does not run

OUT = os.environ.get("HERO_OUT") or os.path.join(REPO, "docs", "media")
AMBER = "#f2b53c"
COLORWAYS = {
    "vibo": {"front": CHARCOAL, "back": GRAPHITE, "leaf": ORANGE},
    "ember": {"front": ORANGE, "back": CHARCOAL, "leaf": CHARCOAL},
    "cream": {"front": CREAM, "back": CREAM, "leaf": ORANGE},
    "night": {"front": CHARCOAL, "back": CHARCOAL, "leaf": ORANGE},
}
PEACH = "#e9a07a"
DARK = "#2a2a2f"


def ffmpeg():
    ff = shutil.which("ffmpeg") or next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(p)), None)
    if not ff:
        raise RuntimeError("ffmpeg is needed for k10-modes.jpg and k10-turntable.gif")
    return ff


# ---------------------------------------------------------------- device copies
def dev_col():
    c = bpy.data.collections.get("Hero_Devices") or bpy.data.collections.new("Hero_Devices")
    if c.name not in SC.collection.children:
        SC.collection.children.link(c)
    return c


def clear_devices():
    for ob in list(dev_col().objects):
        me = ob.data
        bpy.data.objects.remove(ob, do_unlink=True)
        if isinstance(me, bpy.types.Mesh) and me.users == 0:
            bpy.data.meshes.remove(me)


_mats = {}


def mat(key, make):
    if key not in _mats:
        _mats[key] = make()
        _mats[key].name = "Hero_" + key
    return _mats[key]


def screen_mat(screen):
    return mat("screen_" + screen, lambda: screen_material(screen))


def device(tag, M, screen="home-needs-you", colorway="vibo", leaf_open=0.0, leaf_mesh=None):
    """A copy of the whole device (printed parts + hardware) placed with M. Returns its parts as
    (object, local matrix) so place() can move it again (turntable)."""
    cw = COLORWAYS[colorway]
    over = {
        "Front_Shell": mat(colorway + "_front", lambda: plastic("tmp", cw["front"])),
        "Back_Shell": mat(colorway + "_back", lambda: plastic("tmp", cw["back"])),
        "Leaf": mat(colorway + "_leaf", lambda: plastic("tmp", cw["leaf"])),
        "HW_K10_Display": screen_mat(screen),
    }
    parts = []
    recv = bpy.data.collections["AIO_Screen_Excl"]
    for n in DEVICE:
        ob = bpy.data.objects[n].copy()
        ob.name = f"{tag}_{n}"
        ob.parent = None
        ob.hide_render = False
        if n == "Leaf" and leaf_mesh is not None:
            ob.data = leaf_mesh
        dev_col().objects.link(ob)
        if n in over:
            for slot in ob.material_slots:
                slot.link = "OBJECT"
                slot.material = over[n]
        if n == "HW_K10_Display":  # no softbox reflections on the screen
            recv.objects.link(ob)
        local = (hinge(leaf_open) if n in LEAF_SET else Matrix.Identity(4)) @ BASE[n]
        parts.append((ob, local))
    for co in recv.collection_objects:
        co.light_linking.link_state = "EXCLUDE"
    place(parts, M)
    return parts


def place(parts, M):
    for ob, local in parts:
        ob.matrix_world = M @ local
    bpy.context.view_layer.update()


def T(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def Rz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def begin(backdrop, center, size, key=1.0):
    """Fresh shot: studio lights + backdrop, no device copies, original parts hidden."""
    clear_devices()
    studio(backdrop, key=key, center=center)
    for n in DEVICE:
        bpy.data.objects[n].hide_render = True
    SC.render.resolution_x, SC.render.resolution_y = size


def save(path, fmt="JPEG"):
    SC.render.image_settings.file_format = fmt
    if fmt == "JPEG":
        SC.render.image_settings.quality = 90
    SC.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def strap(M, strap_top, t):
    """25 mm webbing, t thick, its top edge at strap_top (device frame), under the clip tongue."""
    me = bpy.data.meshes.new("Hero_Strap")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    me.transform(Matrix.Translation((0, strap_top - 12.5, P["ZK"] - t / 2)) @ Matrix.Diagonal((420, 25, t, 1)))
    ob = bpy.data.objects.new("Hero_Strap", me)
    studio_col().objects.link(ob)
    ob.matrix_world = M
    me.materials.append(flat("AIO_Webbing", "#3d4a3a", 0.85))


def hanging(z=75.0):
    """Upright, hanging from the carabiner tunnel bar with the estimated centre of mass below it."""
    com, piv = Vector((0, -2.3, -7.4)), Vector((0, 41.85, -16.4))
    d = com - piv
    tilt = math.degrees(math.atan2(d.z, -d.y))
    return T(z=z) @ Matrix.Rotation(math.radians(90 + tilt), 4, "X")


# ---------------------------------------------------------------- shots
def shot_hero():
    """Two devices on their stands and one face down showing the leaf."""
    begin(DARK, (0, 20, 40), (1920, 1080))
    device("A", Rz(-16) @ standing(), "home-needs-you", "vibo", P["OPEN"])
    device("B", T(-125, 70, 0) @ Rz(24) @ standing(), "question", "cream", P["OPEN"])
    device("C", T(112, 15, 0) @ Rz(-35) @ lying(back=False), "home-working", "vibo")
    camera((85, -390, 175), (-22, 28, 30), lens=55, fstop=3.2, focus=(0, -8, 40))
    return save(os.path.join(OUT, "k10-hero.jpg"))


def _tile_stand(path):
    begin(CREAM, (0, 20, 40), (640, 1080))
    device("A", Rz(-28) @ standing(), "home-needs-you", "vibo", P["OPEN"])
    camera((95, -300, 105), (-4, 12, 36), lens=62, fstop=5.6, focus=(0, -5, 40))
    return save(path, "PNG")


def _tile_clip(path):
    begin(CREAM, (0, 0, 60), (640, 1080))
    top, t = P["STUB_Y"] - 0.5, 2.5
    M = Rz(200) @ upright(z0=60.0)
    device("A", M, "home-working", "vibo", 0.0, leaf_mesh=deformed_leaf(top, t - P["LEAF_GAP"] + 0.05))
    strap(M, top, t)
    camera((175, -250, 95), (0, 0, 56), lens=62, fstop=5.6)
    return save(path, "PNG")


def _tile_carabiner(path):
    begin(CREAM, (0, 0, 70), (640, 1080))
    M = Rz(22) @ hanging(80.0)
    device("A", M, "home-working", "night")
    h = carabiner(M)
    tube("Hero_Hook", [h + Vector((-60, 0, 0)), h + Vector((60, 0, 0))], 2.5, closed=False, mat=flat("AIO_Black", "#111113", 0.5))
    target = M @ Vector((0, 22, -8))
    camera(target + Vector((150, -330, 40)), target, lens=62, fstop=8)
    return save(path, "PNG")


def shot_modes():
    """One case, three ways: on its stand, clipped to a strap, on a carabiner. Three portrait
    tiles side by side."""
    tmp = tempfile.mkdtemp(prefix="vibeos_modes_")
    tiles = [_tile_stand(os.path.join(tmp, "a.png")), _tile_clip(os.path.join(tmp, "b.png")), _tile_carabiner(os.path.join(tmp, "c.png"))]
    path = os.path.join(OUT, "k10-modes.jpg")
    subprocess.run([ffmpeg(), "-loglevel", "error", "-y", *sum((["-i", t] for t in tiles), []), "-filter_complex", "hstack=3", "-q:v", "2", path], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return path


def shot_keys():
    begin(DARK, (30, 0, 30), (1600, 1200))
    device("A", lying(back=True), "home-needs-you", "vibo")
    target = Vector((31.5, 22.0, -3.0 - P["ZB"]))
    camera(target + Vector((95, -40, 30)), target, lens=85, fstop=4, focus=target)
    return save(os.path.join(OUT, "k10-keys.jpg"))


def shot_back():
    begin(DARK, (0, 0, 10), (1600, 1200))
    device("A", Rz(25) @ lying(back=False), "home-needs-you", "vibo")
    camera((115, -150, 165), (0, 4, 4), lens=70, fstop=8, focus=(0, 0, 14))
    return save(os.path.join(OUT, "k10-back.jpg"))


def shot_screens():
    """Flat lay from above: four colourways, four screens."""
    begin(PEACH, (0, 0, 0), (1920, 1080))
    for i, (cw, scr, x, y, r) in enumerate([("vibo", "home-needs-you", -105, 30, 8), ("cream", "question", -35, -20, -5), ("ember", "confirm", 35, 25, 6), ("night", "voice-reply", 105, -15, -9)]):
        device("S%d" % i, T(x, y, 0) @ Rz(r) @ lying(back=True), scr, cw)
    camera((0, -60, 520), (0, 5, 0), lens=50, fstop=11.0)
    return save(os.path.join(OUT, "k10-screens.jpg"))


def shot_turntable(frames=48, size=(640, 480)):
    """The device on its stand turning once; frames encoded to a GIF with ffmpeg."""
    begin(CREAM, (0, 20, 40), size)
    parts = device("A", standing(), "home-needs-you", "vibo", P["OPEN"])
    lo = [min((ob.matrix_world @ Vector(c))[i] for ob, _ in parts if ob.type == "MESH" for c in ob.bound_box) for i in range(2)]
    hi = [max((ob.matrix_world @ Vector(c))[i] for ob, _ in parts if ob.type == "MESH" for c in ob.bound_box) for i in range(2)]
    c = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0))
    camera((0, -330, 150), (0, c.y, 36), lens=70, fstop=8)
    tmp = tempfile.mkdtemp(prefix="vibeos_turn_")
    for i in range(frames):
        place(parts, T(*c) @ Rz(360.0 * i / frames - 25) @ T(*-c) @ standing())
        save(os.path.join(tmp, "f_%03d.png" % i), "PNG")
    gif = os.path.join(OUT, "k10-turntable.gif")
    subprocess.run([ffmpeg(), "-loglevel", "error", "-y", "-framerate", "16", "-i", os.path.join(tmp, "f_%03d.png"), "-vf", "scale=400:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", gif], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return gif


SHOTS = {"hero": shot_hero, "modes": shot_modes, "keys": shot_keys, "back": shot_back, "screens": shot_screens, "turntable": shot_turntable}

setup_render(int(os.environ.get("HERO_SAMPLES", "256")))
materials()
# Real magnets are nickel-plated; red/blue poles are only for the previews' x-ray view.
for _n in ("HW_Mags_N", "HW_Mags_S"):
    assign(_n, flat("Hero_Nickel", "#b9bdc3", 0.22, 1.0))
SC.render.resolution_percentage = int(os.environ.get("HERO_RES", "100"))
for name in [s for s in os.environ.get("HERO_SHOTS", ",".join(SHOTS)).split(",") if s]:
    if name == "turntable":
        SC.cycles.samples = min(SC.cycles.samples, 64)
    print("HERO_SHOT", name, SHOTS[name]())
