# Builds the VibeOS robot head in Blender and renders its expression states.
#
#   /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
#     --python assets/robot/build_robot.py -- assets/robot [--save-blend]
#
# Reads faces.json (the pixel faces, shared with the dashboard and the K10) and writes, into the
# output folder: <mood>.webp for every mood, head.webp (the head with a blank screen and an unlit
# antenna lamp, used by the dashboard under a live SVG face) and head.json (where the screen and
# the lamp sit in head.webp, as fractions of the image, origin top-left). Original design for
# VibeOS: rounded orange shell, dark screen face, headphone cups on a band, tilted antenna lamp.
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0]) if ARGS and not ARGS[0].startswith("--") else HERE
SIZE = 256

with open(os.path.join(HERE, "faces.json")) as f:
    FACES = json.load(f)
COLS, ROWS = FACES["cols"], FACES["rows"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# --- materials ----------------------------------------------------------------------------------


def lin(hexcolor):
    """sRGB hex -> linear RGB (Blender colors are linear)."""
    h = hexcolor.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def material(name, color, rough=0.5, metal=0.0, coat=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True  # always on (and deprecated) in newer Blender versions
    except Exception:
        pass
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(color), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Emission Color"].default_value = (*lin(color), 1)
    b.inputs["Emission Strength"].default_value = emit
    return m


def set_emission(m, color, strength):
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(color), 1)
    b.inputs["Emission Color"].default_value = (*lin(color), 1)
    b.inputs["Emission Strength"].default_value = strength


SHELL = material("shell", "#e2794a", rough=0.42, coat=0.35)
SHELL_DARK = material("shell_dark", "#b35a35", rough=0.5)
CHARCOAL = material("charcoal", "#242120", rough=0.55)
GLASS = material("glass", "#0a0a0b", rough=0.18, coat=0.6)
FACE = material("face", "#ffc79e", rough=0.4, emit=6.0)
ACCENT = material("accent", "#d97757", rough=0.4, emit=6.0)
LAMP = material("lamp", "#d97757", rough=0.3, emit=0.0)


# --- geometry helpers ---------------------------------------------------------------------------


def finish(obj, mat, bevel=0.0, segments=6, smooth_angle=0.6):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        mod = obj.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        mod.limit_method = "NONE"
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.shade_smooth_by_angle(angle=smooth_angle)
    obj.data.materials.append(mat)
    return obj


def box(name, size, loc, mat, bevel=0.0, rot=(0, 0, 0), segments=6):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    return finish(obj, mat, bevel, segments)


def cylinder(name, radius, depth, loc, mat, rot=(0, 0, 0), bevel=0.0, verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    return finish(obj, mat, bevel)


# --- the head (camera looks along +Y, so the face is the -Y side) ------------------------------

HEAD_W, HEAD_D, HEAD_H = 2.2, 1.5, 1.7
FRONT = -HEAD_D / 2
SCREEN_W, SCREEN_H, SCREEN_Z = 1.7, 1.7 * ROWS / COLS, -0.06

box("head", (HEAD_W, HEAD_D, HEAD_H), (0, 0, 0), SHELL, bevel=0.34, segments=10)
box("bezel", (SCREEN_W + 0.2, 0.12, SCREEN_H + 0.2), (0, FRONT - 0.01, SCREEN_Z), CHARCOAL, bevel=0.09)
box("glass", (SCREEN_W + 0.04, 0.06, SCREEN_H + 0.04), (0, FRONT - 0.06, SCREEN_Z), GLASS, bevel=0.05)

# Forehead vents and chin dimples.
for i in (-1, 0, 1):
    box("vent%d" % i, (0.2, 0.06, 0.055), (i * 0.27, FRONT - 0.005, 0.7), CHARCOAL, bevel=0.02)
for i in range(4):
    cylinder("dimple%d" % i, 0.035, 0.05, (-0.21 + i * 0.14, FRONT - 0.005, -0.73), CHARCOAL, rot=(math.pi / 2, 0, 0))

# Headphone cups on a band.
for side in (-1, 1):
    x = side * (HEAD_W / 2 + 0.06)
    cylinder("cup%d" % side, 0.44, 0.24, (x, 0.05, -0.02), SHELL_DARK, rot=(0, math.pi / 2, 0), bevel=0.06)
    cylinder("cap%d" % side, 0.29, 0.08, (x + side * 0.13, 0.05, -0.02), CHARCOAL, rot=(0, math.pi / 2, 0), bevel=0.025)
    for j in (-1, 0, 1):  # grille lines on the cap
        box(
            "grille%d%d" % (side, j),
            (0.03, 0.34, 0.035),
            (x + side * 0.175, 0.05, -0.02 + j * 0.1),
            SHELL_DARK,
            bevel=0.01,
        )

curve = bpy.data.curves.new("band", "CURVE")
curve.dimensions = "3D"
curve.bevel_depth = 0.065
curve.bevel_resolution = 6
spline = curve.splines.new("POLY")
pts = 40
spline.points.add(pts - 1)
for i in range(pts):
    a = math.pi * i / (pts - 1)
    spline.points[i].co = (-math.cos(a) * 1.3, 0.12, 0.12 + math.sin(a) * 1.0, 1)
band = bpy.data.objects.new("band", curve)
band.data.materials.append(CHARCOAL)
scene.collection.objects.link(band)

# Antenna: a short base, a tilted stalk, and a rounded square lamp.
TILT = math.radians(14)
base = (0.52, -0.05, HEAD_H / 2 - 0.02)
cylinder("antenna_base", 0.13, 0.1, base, SHELL_DARK, bevel=0.03)
stalk_len = 0.62
stalk_dir = Vector((math.sin(TILT), 0, math.cos(TILT)))
stalk_mid = Vector(base) + stalk_dir * (stalk_len / 2)
cylinder("antenna", 0.035, stalk_len, stalk_mid, CHARCOAL, rot=(0, TILT, 0), verts=24)
lamp_pos = Vector(base) + stalk_dir * (stalk_len + 0.07)
box("lamp", (0.17, 0.17, 0.17), lamp_pos, LAMP, bevel=0.05, rot=(0, TILT, 0))

cylinder("neck", 0.32, 0.3, (0, 0.05, -HEAD_H / 2 - 0.1), CHARCOAL, bevel=0.03)

# Pixel face: one small emissive tile per cell; each mood shows a subset.
CELL = SCREEN_W / COLS
pixels = {}
for r in range(ROWS):
    for c in range(COLS):
        x = -SCREEN_W / 2 + CELL * (c + 0.5)
        z = SCREEN_Z + SCREEN_H / 2 - CELL * (r + 0.5)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, FRONT - 0.1, z))
        p = bpy.context.active_object
        p.name = "px_%d_%d" % (r, c)
        p.scale = (CELL * 0.82, 0.02, CELL * 0.82)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        p.data.materials.append(FACE)
        pixels[(r, c)] = p

# --- camera, light, render settings -------------------------------------------------------------

CAM_TILT = math.radians(10)
target = Vector((0, 0, 0.3))
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 3.25
cam = bpy.data.objects.new("cam", cam_data)
cam.location = target + Vector((0, -10 * math.cos(CAM_TILT), 10 * math.sin(CAM_TILT)))
cam.rotation_euler = (math.pi / 2 - CAM_TILT, 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam


def light(name, kind, loc, energy, size=3.0, color="#ffffff"):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    data.color = lin(color)
    if kind == "AREA":
        data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    direction = target - Vector(loc)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(obj)


light("key", "AREA", (-4, -5, 2.5), 520, size=5, color="#fff1e6")
light("fill", "AREA", (4, -3.5, 0.5), 220, size=4, color="#dfe6ff")
light("rim", "AREA", (0.5, 4, 3.5), 450, size=3)

world = bpy.data.worlds.new("world")
try:
    world.use_nodes = True
except Exception:
    pass
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.03, 0.03, 0.035, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
scene.world = world

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = SIZE
scene.render.resolution_y = SIZE
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "WEBP"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.quality = 88


# --- render every mood, then the blank head -----------------------------------------------------


def show_face(mood):
    face = FACES["moods"][mood] if mood else None
    if face:
        set_emission(FACE, face["color"], 1.8)
        set_emission(ACCENT, face["accent"], 1.8)
        set_emission(LAMP, face["accent"], 2.5)
    else:
        set_emission(LAMP, "#7a7470", 0.0)
    for (r, c), p in pixels.items():
        ch = face["pixels"][r][c] if face else "."
        p.hide_render = ch == "."
        p.data.materials[0] = ACCENT if ch == "o" else FACE


def render(path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


for mood in FACES["moods"]:
    show_face(mood)
    render(os.path.join(OUT, mood + ".webp"))
show_face(None)
render(os.path.join(OUT, "head.webp"))


def frac(co):
    v = world_to_camera_view(scene, cam, Vector(co))
    return round(v.x, 4), round(1 - v.y, 4)


x0, y0 = frac((-SCREEN_W / 2, FRONT - 0.1, SCREEN_Z + SCREEN_H / 2))
x1, y1 = frac((SCREEN_W / 2, FRONT - 0.1, SCREEN_Z - SCREEN_H / 2))
lx, ly = frac(lamp_pos)
meta = {
    "comment": "Generated by build_robot.py: where the face grid and the antenna lamp sit in head.webp (fractions, origin top-left).",
    "size": SIZE,
    "screen": {"x": x0, "y": y0, "w": round(x1 - x0, 4), "h": round(y1 - y0, 4)},
    "lamp": {"x": lx, "y": ly},
}
with open(os.path.join(OUT, "head.json"), "w") as f:
    json.dump(meta, f, indent=2)
    f.write("\n")

if "--save-blend" in ARGS:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "robot.blend"), compress=True)
print("VIBEOS_ROBOT_DONE", json.dumps(meta))
