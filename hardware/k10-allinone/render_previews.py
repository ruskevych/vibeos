# STL export + preview renders for the K10 all-in-one enclosure (VOS-071).
#
#     /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \
#         --python hardware/k10-allinone/render_previews.py
# Environment: AIO_SKIP_RENDER=1 exports the STLs only; AIO_SHOTS=hero,keys renders a subset;
# AIO_SAMPLES=64 for quick drafts. It rebuilds the parts first (build_allinone.py), so the files
# always match the parameters. Lighting and materials follow docs/design/blender-render-notes.md.
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = globals().get("AIO_DIR") or os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SCREENS = os.path.join(REPO, "docs", "media", "k10-screens")

P = {"__file__": os.path.join(HERE, "build_allinone.py")}
exec(open(os.path.join(HERE, "build_allinone.py")).read(), P)
SC = bpy.data.scenes[P["SCENE"]]
if bpy.context.window:
    bpy.context.window.scene = SC

PRINTED = ["Front_Shell", "Back_Shell", "Leaf", "Battery_Retainer"]
STL_ROT = {
    "Front_Shell": Matrix.Rotation(math.pi, 4, "X"),  # face down
    "Back_Shell": Matrix.Identity(4),  # back down
    "Leaf": Matrix.Identity(4),  # outer face down, knuckles up
    "Battery_Retainer": Matrix.Identity(4),
}


# ---------------------------------------------------------------- STL export + overhang report
def export_stls():
    os.makedirs(os.path.join(HERE, "stl"), exist_ok=True)
    out = {}
    for name, R in STL_ROT.items():
        me = bpy.data.objects[name].data.copy()
        me.transform(R)
        # boolean slivers: merge vertices closer than 1 um so slicers see no zero-area faces
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.001)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        lo = [min(v.co[i] for v in me.vertices) for i in range(3)]
        hi = [max(v.co[i] for v in me.vertices) for i in range(3)]
        me.transform(Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))
        # faces that point down more steeply than 45 degrees and are not on the bed
        over = [(p.area, tuple(round(c, 1) for c in p.center)) for p in me.polygons if p.normal.z < -0.7072 and p.center.z > 0.05]
        tmp = bpy.data.objects.new(name + "_export", me)
        SC.collection.objects.link(tmp)
        bpy.ops.object.select_all(action="DESELECT")
        tmp.select_set(True)
        bpy.context.view_layer.objects.active = tmp
        path = os.path.join(HERE, "stl", f"k10_aio_{name.lower()}.stl")
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, ascii_format=False, apply_modifiers=True, global_scale=1.0, use_scene_unit=False)
        bpy.data.objects.remove(tmp, do_unlink=True)
        bpy.data.meshes.remove(me)
        over.sort(reverse=True)
        out[os.path.basename(path)] = {"size_mm": [round(h - l, 2) for l, h in zip(lo, hi)], "overhang_mm2": round(sum(a for a, _ in over), 1), "largest_overhangs": over[:6]}
    return out


# ---------------------------------------------------------------- materials
def srgb(h):
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


ORANGE, CHARCOAL, GRAPHITE, CREAM = "#e2703f", "#26272b", "#34363c", "#efe4d3"


def _nodes(m):
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return nt, bsdf


def plastic(name, hexcol, axis="Z", rough=0.38, layer=0.2, bump=0.03, alpha=1.0):
    """FDM PETG: slight subsurface glow, rounded layer beads along the print axis, roughness noise."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, b = _nodes(m)
    c = srgb(hexcol)
    b.inputs["Base Color"].default_value = c
    b.inputs["Subsurface Weight"].default_value = 0.15
    b.inputs["Subsurface Radius"].default_value = (c[0] + 0.2, c[1] + 0.2, c[2] + 0.2)
    b.inputs["Subsurface Scale"].default_value = 0.8
    b.inputs["Specular IOR Level"].default_value = 0.55
    b.inputs["Alpha"].default_value = alpha
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def op(kind, a, bv=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = kind
        for i, v in enumerate((a, bv)):
            if v is None:
                continue
            if isinstance(v, float):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    t = op("FRACT", op("DIVIDE", sep.outputs[axis], layer))
    s = op("SUBTRACT", op("MULTIPLY", t, 2.0), 1.0)
    bead = op("SQRT", op("MAXIMUM", op("SUBTRACT", 1.0, op("MULTIPLY", s, s)), 0.0))
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Distance"].default_value = bump
    nt.links.new(bead, bp.inputs["Height"])
    nt.links.new(bp.outputs[0], b.inputs["Normal"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.08
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough - 0.08
    mr.inputs["To Max"].default_value = rough + 0.08
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs[0], b.inputs["Roughness"])
    return m


def flat(name, hexcol, rough=0.5, metal=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    _, b = _nodes(m)
    b.inputs["Base Color"].default_value = srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


def screen_material(screen="home-needs-you", strength=2.2):
    m = bpy.data.materials.get("AIO_Screen") or bpy.data.materials.new("AIO_Screen")
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = (0.004, 0.004, 0.005, 1)
    b.inputs["Roughness"].default_value = 0.04
    b.inputs["Emission Strength"].default_value = strength
    img = bpy.data.images.load(os.path.join(SCREENS, screen + ".png"), check_existing=True)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    return m


def assign(name, mat):
    ob = bpy.data.objects[name]
    ob.data.materials.clear()
    ob.data.materials.append(mat)


def finish(ob, bevel=0.3):
    """Smooth shading with sharp edges above 35 degrees and a small render-only bevel, so the
    chamfers catch a highlight. Not applied to the mesh (the STLs stay exact)."""
    if ob.type != "MESH":
        return
    ob.data.shade_smooth()
    ob.data.set_sharp_from_angle(angle=math.radians(35))
    if bevel and "bev" not in ob.modifiers:
        m = ob.modifiers.new("bev", "BEVEL")
        m.width, m.segments, m.limit_method, m.angle_limit, m.harden_normals = bevel, 2, "ANGLE", math.radians(35), True


def materials():
    assign("Front_Shell", plastic("AIO_Front", CHARCOAL))
    assign("Back_Shell", plastic("AIO_Back", GRAPHITE))
    assign("Leaf", plastic("AIO_Leaf", ORANGE))
    assign("Battery_Retainer", plastic("AIO_Retainer", "#8a8f98"))
    hwm = {
        "HW_Mags_N": flat("AIO_MagN", "#c8372d", 0.25, 0.6),
        "HW_Mags_S": flat("AIO_MagS", "#2d5fc8", 0.25, 0.6),
        "HW_Washers": flat("AIO_Steel", "#c9ccd1", 0.2, 1.0),
        "HW_Pin": flat("AIO_Steel", "#c9ccd1", 0.2, 1.0),
        "HW_Motor": flat("AIO_Steel", "#c9ccd1", 0.2, 1.0),
        "HW_Motor_Foam": flat("AIO_Foam", "#1b1b1d", 0.9),
        "HW_Driver": flat("AIO_PCBg", "#1f5f3a", 0.45),
        "HW_Battery": flat("AIO_Pouch", "#b9c1cc", 0.35, 0.8),
        "HW_Module": flat("AIO_PCBb", "#1d3f8a", 0.45),
        "HW_Module_USBC": flat("AIO_Steel", "#c9ccd1", 0.2, 1.0),
        "HW_Switch": flat("AIO_Black", "#111113", 0.5),
        "HW_K10_PCB": flat("AIO_K10PCB", "#0f3d2a", 0.45),
        "HW_K10_Screen": flat("AIO_Black", "#111113", 0.5),
        "HW_K10_USB": flat("AIO_Steel", "#c9ccd1", 0.2, 1.0),
        "HW_K10_Camera": flat("AIO_Lens", "#050507", 0.05),
        "HW_K10_Speaker": flat("AIO_Black", "#111113", 0.5),
        "HW_K10_SwitchA": flat("AIO_Black", "#111113", 0.5),
        "HW_K10_SwitchB": flat("AIO_Black", "#111113", 0.5),
        "HW_K10_Display": screen_material(),
    }
    for n, m in hwm.items():
        assign(n, m)
    for n in PRINTED:
        finish(bpy.data.objects[n])


# ---------------------------------------------------------------- scene, rig and studio
def setup_render(samples):
    SC.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        SC.cycles.device = "GPU"
    except Exception:
        SC.cycles.device = "CPU"
    SC.cycles.samples = samples
    SC.cycles.use_denoising = True
    SC.cycles.denoiser = "OPENIMAGEDENOISE"
    SC.cycles.max_bounces, SC.cycles.transmission_bounces = 8, 8
    SC.cycles.sample_clamp_indirect = 8.0
    SC.view_settings.view_transform = "AgX"
    SC.view_settings.look = "AgX - Medium High Contrast"
    SC.render.resolution_x, SC.render.resolution_y = 1000, 750  # as ../k10-enclosure/previews
    SC.render.resolution_percentage = int(os.environ.get("AIO_RES", "100"))
    SC.render.image_settings.file_format = "PNG"
    SC.render.filepath = "//"
    w = bpy.data.worlds.get("AIO_World") or bpy.data.worlds.new("AIO_World")
    SC.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = srgb("#3a3330")
    bg.inputs["Strength"].default_value = 0.35


def studio_col():
    c = bpy.data.collections.get("AIO_Studio") or bpy.data.collections.new("AIO_Studio")
    if c.name not in SC.collection.children:
        SC.collection.children.link(c)
    return c


def clear_studio():
    c = bpy.data.collections.get("AIO_Studio")
    if c:
        for ob in list(c.objects):
            d = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if d is not None and d.users == 0:
                (bpy.data.meshes if isinstance(d, bpy.types.Mesh) else bpy.data.lights if isinstance(d, bpy.types.Light) else bpy.data.cameras).remove(d)


def cyclorama(hexcol, radius=260.0, depth=900.0, height=700.0, width=3000.0):
    prof = [(-depth, 0.0)] + [(radius * math.sin(math.pi / 2 * k / 24), radius - radius * math.cos(math.pi / 2 * k / 24)) for k in range(25)] + [(radius, height)]
    bm = bmesh.new()
    left = [bm.verts.new((-width / 2, y, z)) for y, z in prof]
    right = [bm.verts.new((width / 2, y, z)) for y, z in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    me = bpy.data.meshes.new("AIO_Backdrop")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new("AIO_Backdrop", me)
    studio_col().objects.link(ob)
    ob.data.materials.append(flat("AIO_Backdrop_" + hexcol, hexcol, 0.6))
    return ob


def area(name, loc, target, size, power, color="#fff4ea", size_y=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size = size
    ld.size_y = size_y or size
    ld.energy = power
    ld.color = srgb(color)[:3]
    ob = bpy.data.objects.new(name, ld)
    studio_col().objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def studio(backdrop, key=1.0, center=(0, 0, 40)):
    clear_studio()
    cyclorama(backdrop)
    cx, cy, cz = center
    area("Key", (cx - 400, cy - 170, cz + 260), center, 380, 5.0e6 * key, "#fff1e4", size_y=260)
    area("Fill", (cx + 360, cy - 200, cz + 80), center, 600, 1.2e6 * key, "#ffe9dc")
    area("Rim_L", (cx - 230, cy + 220, cz + 120), center, 500, 3.0e6 * key, "#ffd2b0", size_y=60)
    area("Rim_R", (cx + 260, cy + 200, cz + 160), center, 500, 2.4e6 * key, "#ffffff", size_y=60)
    area("Top", (cx, cy + 220, cz + 480), (cx, cy + 40, 0), 400, 1.2e6 * key, "#ffffff")
    # light linking: no softbox reflections on the screen (render notes)
    recv = bpy.data.collections.get("AIO_Screen_Excl") or bpy.data.collections.new("AIO_Screen_Excl")
    disp = bpy.data.objects["HW_K10_Display"]
    if disp.name not in recv.objects:
        recv.objects.link(disp)
    for ob in studio_col().objects:
        if ob.type == "LIGHT":
            ob.light_linking.receiver_collection = recv
    for co in recv.collection_objects:
        co.light_linking.link_state = "EXCLUDE"


def camera(loc, target, lens=70, fstop=None, focus=None, ortho=None):
    cd = bpy.data.cameras.get("AIO_Cam") or bpy.data.cameras.new("AIO_Cam")
    cam = bpy.data.objects.get("AIO_Cam") or bpy.data.objects.new("AIO_Cam", cd)
    if cam.name not in SC.collection.objects:
        SC.collection.objects.link(cam)
    cd.clip_start, cd.clip_end = 5, 20000
    cd.sensor_width = 36
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cd.type, cd.ortho_scale = "ORTHO", ortho
    else:
        cd.type, cd.lens = "PERSP", lens
    cd.dof.use_dof = fstop is not None
    if fstop:
        cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = (Vector(focus or target) - Vector(loc)).length
    SC.camera = cam


DEVICE = PRINTED + [o.name for o in bpy.data.collections[P["HW"]].objects]
LEAF_SET = ["Leaf", "HW_Mags_N", "HW_Mags_S"]
BASE = {n: bpy.data.objects[n].matrix_world.copy() for n in DEVICE}


def hinge(a):
    return Matrix.Translation((0, P["PIN_Y"], P["PIN_Z"])) @ Matrix.Rotation(a, 4, "X") @ Matrix.Translation((0, -P["PIN_Y"], -P["PIN_Z"]))


def pose(M, leaf_open=0.0, offsets=None, hide=()):
    """Place the device with matrix M; open the leaf; per-part extra offsets (exploded views)."""
    offsets = offsets or {}
    for n in DEVICE:
        ob = bpy.data.objects[n]
        L = hinge(leaf_open) if n in LEAF_SET else Matrix.Identity(4)
        ob.matrix_world = M @ Matrix.Translation(offsets.get(n, (0, 0, 0))) @ L @ BASE[n]
        ob.hide_render = n in hide
    bpy.context.view_layer.update()


def standing():
    """On the stand: case bottom-back edge Q on the desk (z = 0), screen facing -Y."""
    Q, _, _ = P["desk"]()
    s, c = math.sin(P["LEAN"]), math.cos(P["LEAN"])
    R = Matrix(((1, 0, 0), (0, s, -c), (0, c, s))).to_4x4()
    R.translation = -(R @ Vector((0, Q[0], Q[1])))
    return R


def upright(z0=0.0, tilt=0.0):
    """Top edge up, screen facing -Y, optional tilt about X (hanging)."""
    return Matrix.Translation((0, 0, z0)) @ Matrix.Rotation(math.radians(90 + tilt), 4, "X")


def lying(back=True):
    """Lying on its back (screen up) or on its screen (back up), resting on z = 0."""
    if back:
        return Matrix.Translation((0, 0, -P["ZB"]))
    return Matrix.Translation((0, 0, P["ZF"])) @ Matrix.Rotation(math.pi, 4, "Y")


def shot(name):
    SC.render.filepath = os.path.join(HERE, "previews", name)
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------- props
def tube(name, path, r, closed=True, n=16, mat=None):
    bm = bmesh.new()
    rings = []
    m = len(path)
    for i, p in enumerate(path):
        p0, p1 = Vector(path[i - 1] if (closed or i > 0) else p), Vector(path[(i + 1) % m] if (closed or i < m - 1) else p)
        t = (p1 - p0).normalized()
        a = Vector((1, 0, 0)) if abs(t.x) < 0.9 else Vector((0, 1, 0))
        u = t.cross(a).normalized()
        v = t.cross(u)
        rings.append([bm.verts.new(Vector(p) + r * (math.cos(2 * math.pi * j / n) * u + math.sin(2 * math.pi * j / n) * v)) for j in range(n)])
    for i in range(m if closed else m - 1):
        a, b = rings[i], rings[(i + 1) % m]
        for j in range(n):
            bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    studio_col().objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def carabiner(M):
    """Wire carabiner (3.5 mm wire): small end wraps the tunnel bar, D-shaped big end above."""
    yc, zc, R, L, R2, dz = 41.85, -16.4, 5.5, 32.0, 9.5, -2.5
    path = [(P["X0"], yc + R * math.cos(a), zc + R * math.sin(a)) for a in (math.pi / 2 + math.pi * k / 24 for k in range(25))]
    path += [(P["X0"], yc + L + R2 * math.cos(a), zc + dz + R2 * math.sin(a)) for a in (-math.pi / 2 + math.pi * k / 24 for k in range(25))]
    tube("AIO_Carabiner", [M @ Vector(p) for p in path], 1.75, mat=flat("AIO_Alu", "#9aa3ad", 0.3, 1.0))
    return M @ Vector((P["X0"], yc + L + R2 - 1.75 - 2.5, zc + dz))


def deformed_leaf(strap_top_y, delta):
    """Copy of the leaf mesh with the clip tongue bent open by `delta` at the strap's top edge."""
    src = bpy.data.objects["Leaf"].data
    me = src.copy()
    a = P["TONGUE_ROOT"] - strap_top_y  # uniform-beam shape, only for the picture
    for v in me.vertices:
        s = P["TONGUE_ROOT"] - v.co.y
        if s <= 0 or abs(v.co.x - P["X0"]) > P["SLIT_X"] - P["SLIT_W"] / 2 + 0.01:
            continue
        d = delta * s * s * (3 * a - s) / (2 * a**3) if s <= a else delta * (1 + 1.5 * (s - a) / a)
        v.co.z -= d
    return me


# ---------------------------------------------------------------- shots
def s_hero():
    studio("#2a2a2f", center=(0, 20, 40))
    pose(standing(), P["OPEN"])
    camera((165, -255, 150), (0, 14, 38), lens=70, fstop=5.6, focus=(0, 0, 40))
    shot("01_hero_on_stand.png")


def s_back_xray():
    studio(CREAM, center=(0, 0, 45))
    leaf = bpy.data.objects["Leaf"]
    old = leaf.data.materials[0]
    leaf.data.materials[0] = plastic("AIO_LeafXray", ORANGE, alpha=0.22)
    pose(upright(z0=46.0) @ Matrix.Rotation(math.pi, 4, "Y"), 0.0)
    camera((150, -250, 110), (0, 0, 46), lens=75, fstop=8)
    shot("02_back_magnets_xray.png")
    leaf.data.materials[0] = old


def s_stand_side():
    studio(CREAM, center=(0, 20, 40))
    pose(Matrix.Rotation(-math.pi / 2, 4, "Z") @ standing(), P["OPEN"])  # key side to the camera
    camera((25, -330, 70), (25, 0, 38), ortho=140)
    shot("03_stand_side.png")


def s_back_closed():
    studio("#2a2a2f", center=(0, 0, 10))
    pose(lying(back=False), 0.0)
    camera((120, -170, 260), (0, 0, 8), lens=70, fstop=8)
    shot("04_back_closed.png")


def s_clip():
    studio(CREAM, center=(0, 0, 60))
    strap_top, t = P["STUB_Y"] - 0.5, 2.5  # 25 mm webbing, 2.5 mm thick, pushed up to the stubs
    leaf = bpy.data.objects["Leaf"]
    orig = leaf.data
    leaf.data = deformed_leaf(strap_top, t - P["LEAF_GAP"] + 0.05)
    M = Matrix.Rotation(math.radians(200), 4, "Z") @ upright(z0=60.0)  # back 3/4 view
    pose(M, 0.0)
    zs = P["ZK"] - t / 2
    me = bpy.data.meshes.new("AIO_Strap")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    me.transform(Matrix.Translation((0, strap_top - 12.5, zs)) @ Matrix.Diagonal((320, 25, t, 1)))
    ob = bpy.data.objects.new("AIO_Strap", me)
    studio_col().objects.link(ob)
    ob.matrix_world = M
    me.materials.append(flat("AIO_Webbing", "#3d4a3a", 0.85))
    camera((190, -230, 120), (0, 0, 55), lens=70, fstop=5.6)
    shot("05_clipped_to_strap.png")
    leaf.data = orig


def s_carabiner():
    studio(CREAM, center=(0, 0, 70))
    # hang: rotate about the bar so the estimated centre of mass sits under it
    com, piv = Vector((0, -2.3, -7.4)), Vector((0, 41.85, -16.4))
    d = com - piv
    tilt = math.degrees(math.atan2(d.z, -d.y))  # angle of the CoM below the pivot line
    M = Matrix.Translation((0, 0, 75)) @ Matrix.Rotation(math.radians(90 + tilt), 4, "X")
    pose(M, 0.0)
    h = carabiner(M)
    tube("AIO_Hook", [h + Vector((-40, 0, 0)), h + Vector((40, 0, 0))], 2.5, closed=False, mat=flat("AIO_Black", "#111113", 0.5))
    target = M @ Vector((0, 20, -8))
    camera(target + Vector((200, -300, 90)), target, lens=62, fstop=8)
    shot("06_hanging_carabiner.png")


def s_exploded():
    studio("#2a2a2f", center=(0, 0, 30))
    off = {"Front_Shell": (0, 0, 70), "HW_K10_PCB": (0, 0, 44), "HW_K10_Screen": (0, 0, 44), "HW_K10_Display": (0, 0, 44), "HW_K10_USB": (0, 0, 44), "HW_K10_Camera": (0, 0, 44), "HW_K10_Speaker": (0, 0, 44), "HW_K10_SwitchA": (0, 0, 44), "HW_K10_SwitchB": (0, 0, 44), "Battery_Retainer": (0, 0, 26), "HW_Battery": (0, 0, 13), "HW_Module": (0, 0, 13), "HW_Module_USBC": (0, 0, 13), "HW_Switch": (14, 0, 6), "HW_Motor": (0, -42, 6), "HW_Motor_Foam": (0, -42, 2), "HW_Driver": (0, -42, 4), "HW_Washers": (0, 0, -10), "HW_Pin": (-45, 0, -14), "Leaf": (0, 0, -36), "HW_Mags_N": (0, 0, -24), "HW_Mags_S": (0, 0, -24)}
    pose(Matrix.Translation((0, 0, 60)) @ lying(back=True), 0.0, offsets=off)
    camera((280, -380, 300), (0, -8, 72), lens=68, fstop=11)
    shot("07_exploded.png")


def s_keys():
    studio("#2a2a2f", center=(30, 0, 30))
    pose(lying(back=True), 0.0)
    target = Vector((31.5, 22.0, -3.0 - P["ZB"]))
    camera(target + Vector((95, -40, 30)), target, lens=85, fstop=4, focus=target)
    shot("08_keys_closeup.png")


def s_tunnel():
    studio(CREAM, center=(0, 40, 20))
    pose(lying(back=False), 0.0)
    target = Vector((0.0, 42.0, 12.0))
    camera(target + Vector((60, 110, 70)), target, lens=85, fstop=5.6, focus=target)
    shot("09_tunnel_and_hinge.png")


SHOTS = {"hero": s_hero, "xray": s_back_xray, "side": s_stand_side, "back": s_back_closed, "clip": s_clip, "carabiner": s_carabiner, "exploded": s_exploded, "keys": s_keys, "tunnel": s_tunnel}

# render_hero.py execs this file with AIO_LIBRARY set, to reuse the scene helpers above
# without exporting STLs or rendering the previews.
if not globals().get("AIO_LIBRARY"):
    result = {"stl": export_stls()}
    if os.environ.get("AIO_SKIP_RENDER") != "1":
        os.makedirs(os.path.join(HERE, "previews"), exist_ok=True)
        setup_render(int(os.environ.get("AIO_SAMPLES", "128")))
        materials()
        names = [s for s in os.environ.get("AIO_SHOTS", ",".join(SHOTS)).split(",") if s]
        for s in names:
            SHOTS[s]()
            for ob in list(studio_col().objects):
                if ob.name in ("AIO_Carabiner", "AIO_Hook", "AIO_Strap"):
                    me = ob.data
                    bpy.data.objects.remove(ob, do_unlink=True)
                    bpy.data.meshes.remove(me)
        pose(Matrix.Identity(4), 0.0)
    if bpy.app.background:
        import json

        print("AIO_EXPORT " + json.dumps(result))
