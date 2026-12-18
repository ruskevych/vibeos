"""Render the README images without exporting or modifying any printable part.

blender -b --factory-startup --python-exit-code 1 --python hardware/k10-allinone/render_readme.py

AIO_SCREENS overrides the checked-in Beacon PNG directory. For fresh textures, run
pnpm k10:preview and screenshot home-needs-you.svg and question.svg from apps/k10-alt/preview
at 480 x 640 CSS pixels (2x device scale). Use AIO_OUTPUT, AIO_RES (percent), AIO_SAMPLES
and AIO_SHOTS (comma-separated hero,back,question,keys) for drafts.
"""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_previews as rig

sc, p = rig.SC, rig.P
rig.SCREENS = os.getenv("AIO_SCREENS", rig.SCREENS)
output = Path(os.getenv("AIO_OUTPUT", Path(rig.REPO) / "docs/media"))
rig.setup_render(int(os.getenv("AIO_SAMPLES", "160")))
rig.materials()
sc.render.image_settings.file_format = "JPEG"
sc.render.image_settings.quality = 94
sc.render.image_settings.color_mode = "RGB"


def grain(mat, scale, depth):
    """Fine stipple on the bed-facing surfaces, over the sidewall layer lines."""
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    normal = bsdf.inputs["Normal"]
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = depth
    if normal.is_linked:
        nt.links.new(normal.links[0].from_socket, bump.inputs["Normal"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 2
    tex = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tex.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], normal)


def detail(ob, mat):
    """Render-only hardware, in the same coordinates as the K10 stand-in."""
    rig.finish(ob, 0.045)
    ob.data.materials.append(mat)
    rig.DEVICE.append(ob.name)
    rig.BASE[ob.name] = Matrix.Identity(4)


steel = rig.flat("Black oxide", "#22262b", 0.55, 0.98)
for i, (x, y) in enumerate(p["SCREWS"]):
    profile = [(7.2, 1), (8.08, 1.88), (8.21, 1.88), (8.27, 1.8)]
    head = p["loft"](f"M2_{i}", [(z, p["circ"](x, y, r)) for z, r in profile])
    socket = [
        (x + 0.87 * math.cos(a + i), y + 0.87 * math.sin(a + i))
        for a in (k * math.pi / 3 for k in range(6))
    ]
    p["diff"](head, p["prism"]("socket", socket, 7.54, 8.5, axis="Z"))
    detail(head, steel)

# The Home and Question fixtures share the same three indicators (ui.lights).
for x, color in zip((-6, -0.4, 5.2), ("#528dff", "#ffdc48", "#ff780c")):
    led = rig.flat("LED" + color, color, 0.25)
    shader = led.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Emission Color"].default_value = rig.srgb(color)
    shader.inputs["Emission Strength"].default_value = 4
    detail(p["box"]("indicator", x - 1, x + 1, -35.6, -33.9, 2.64, 3.25, r=0.25), led)
for x in (-0.38, 9.54, 15.98, 23.03):
    detail(p["box"]("sensor", x - 1.2, x + 1.2, 38.2, 40.6, 2.64, 3.6, r=0.18), steel)
    detail(p["cyl"]("port", x, 39.4, 0.45, 3.59, 3.63), bpy.data.materials["AIO_Black"])

for name in ("HW_Mags_N", "HW_Mags_S"):
    rig.assign(name, bpy.data.materials["AIO_Steel"])
for name in ("Front_Shell", "Back_Shell", "Leaf"):
    mat = bpy.data.objects[name].data.materials[0]
    mat.node_tree.nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value = 0.35
    grain(mat, 3.8, 0.075)


def studio():
    rig.clear_studio()
    floor = rig.cyclorama("#26343e")
    floor.location.y = 320
    surface = floor.data.materials[0]
    surface.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.82
    grain(surface, 1.7, 0.15)
    target = (0, 0, 32)
    rig.area("Window", (-265, -60, 170), target, 110, 1.55e6, "#fff1de", 200)
    rig.area("Bounce", (200, -65, 140), target, 230, 7e5, "#c7e1ff", 170)
    rig.area("Edge", (100, 210, 145), target, 230, 1.35e6, "#ffb773", 32)
    rig.area("Strip", (-200, 85, 95), target, 65, 4e5, "#bde6ff", 135)
    recv = bpy.data.collections.new("Glass")
    recv.objects.link(bpy.data.objects["HW_K10_Display"])
    for ob in rig.studio_col().objects:
        if ob.type == "LIGHT":
            ob.light_linking.receiver_collection = recv
    for member in recv.collection_objects:
        member.light_linking.link_state = "EXCLUDE"
    return recv


def render(name, width, height):
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.filepath = str(output / f"k10-aio-{name}.jpg")
    bpy.ops.render.render(write_still=True)


receivers = studio()
shots = os.getenv("AIO_SHOTS", "hero,back,question,keys").split(",")
if "hero" in shots:
    rig.pose(rig.standing(), p["OPEN"])
    rig.camera((178, -242, 141), (1, 16, 42), lens=59)
    render("hero", 1920, 1200)
if "back" in shots:
    rig.pose(rig.lying(back=False))
    rig.camera((-155, -122, 230), (0, 0, 12), lens=60)
    render("back", 1680, 1050)
if "keys" in shots:
    m = rig.lying()
    rig.pose(m)
    center = m @ Vector((30, 20, -2))
    fill = rig.area("Key wells", (200, 80, 46), center, 150, 4e5, "#fff4ea", 65)
    fill.light_linking.receiver_collection = receivers
    rig.camera(center + Vector((93, -23, 38)), center, lens=78)
    render("keys", 1280, 1152)
    fill.hide_render = True
if "question" in shots:
    rig.assign("HW_K10_Display", rig.screen_material("question", 1.85))
    m = Matrix.Rotation(math.radians(-3), 4, "Z") @ rig.lying()
    rig.pose(m)
    center = m @ Vector((-0.5, -2.05, 6.34))
    direction = Vector((48, -26, 184)).normalized()
    rig.camera(center + 192 * direction, center, lens=94)
    right = Vector((0, 1, 0)).cross(direction).normalized()
    sc.camera.rotation_euler = Matrix((right, direction.cross(right), direction)).transposed().to_euler()
    render("question", 1280, 1152)
