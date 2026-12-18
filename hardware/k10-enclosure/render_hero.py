# Marketing renders of the K10 enclosure (Cycles). Run in Blender after build_enclosure.py:
#     K10_DIR = "<repo>/hardware/k10-enclosure"
#     exec(open(K10_DIR + "/render_hero.py").read())
#     build_scene(); render_shots()            # or render_shots(["hero"]) for one shot
#
# It builds its own scene "VibeOS_Hero" from copies of the parts in the "K10_Enclosure" scene and
# never modifies that scene. The K10 board is a simple stand-in (PCB slab, screen module, LEDs):
# DFRobot's board model is not redistributed. Screens are the off-device previews of the K10 UI in
# docs/media/k10-screens/ (apps/k10/tools/preview.py from VOS-055, touch-target outlines turned off).
# Techniques and sources: docs/design/blender-render-notes.md.
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = globals().get("K10_DIR") or (os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.getcwd())
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
SCREENS = os.path.join(REPO, "docs", "media", "k10-screens")
OUT = os.path.join(REPO, "docs", "media")
SRC = "K10_Enclosure"
HERO = "VibeOS_Hero"


def _params():
    src = open(os.path.join(HERE, "build_enclosure.py")).read()
    ns = {}
    exec(src.split("# ---------------------------------------------------------------- run")[0], ns)
    return ns


P = _params()


def srgb(h):
    """'#rrggbb' -> linear RGBA."""
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


# Vibo palette: the robot's orange head, charcoal, a warm cream and the amber of its eyes.
ORANGE, CHARCOAL, CREAM, AMBER = "#e2703f", "#26272b", "#efe4d3", "#f2b53c"
COLORWAYS = {
    "vibo": {"front": CHARCOAL, "back": ORANGE, "caps": ORANGE, "leaf": ORANGE},
    "ember": {"front": ORANGE, "back": CHARCOAL, "caps": CREAM, "leaf": CHARCOAL},
    "cream": {"front": CREAM, "back": CREAM, "caps": ORANGE, "leaf": ORANGE},
    "night": {"front": CHARCOAL, "back": CHARCOAL, "caps": ORANGE, "leaf": ORANGE},
}


# ---------------------------------------------------------------- scene and materials
def scene():
    sc = bpy.data.scenes.get(HERO) or bpy.data.scenes.new(HERO)
    sc.unit_settings.system, sc.unit_settings.scale_length, sc.unit_settings.length_unit = "METRIC", 0.001, "MILLIMETERS"
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    sc.cycles.samples = 256
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces, sc.cycles.transmission_bounces = 8, 8
    sc.cycles.sample_clamp_indirect = 8.0
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.film_transparent = False
    sc.render.filepath = "//"  # render() sets the real output; keep local paths out of the .blend
    if sc.world is None or sc.world.name != "Hero_World":
        sc.world = bpy.data.worlds.get("Hero_World") or bpy.data.worlds.new("Hero_World")
    w = sc.world
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = srgb("#3a3330")
    bg.inputs["Strength"].default_value = 0.35
    return sc


def collection(sc, name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in sc.collection.children:
        sc.collection.children.link(c)
    return c


def clear(sc):
    """Empty the hero scene, and drop the per-build data it leaves behind (lights, backdrop, carabiners)."""
    for c in list(sc.collection.children):
        for ob in list(c.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(c)
    for ob in list(sc.collection.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll, prefixes in ((bpy.data.meshes, ("Backdrop", "Carabiner_")), (bpy.data.lights, ("Key", "Fill", "Rim_", "Top", "Backdrop_Glow"))):
        for d in list(coll):
            if d.users == 0 and d.name.startswith(prefixes):
                coll.remove(d)


def _nodes(m):
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return nt, bsdf


def plastic(name, hexcol, axis="Z", rough=0.38, layer=0.2, bump=0.035):
    """FDM plastic: subsurface glow, rounded layer beads along the print axis, roughness noise."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, b = _nodes(m)
    col = srgb(hexcol)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    b.inputs["Subsurface Weight"].default_value = 0.18
    b.inputs["Subsurface Radius"].default_value = (col[0] + 0.2, col[1] + 0.2, col[2] + 0.2)
    b.inputs["Subsurface Scale"].default_value = 0.8  # mm
    b.inputs["Specular IOR Level"].default_value = 0.55
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def op(kind, a, bval=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = kind
        if isinstance(a, float):
            n.inputs[0].default_value = a
        else:
            nt.links.new(a, n.inputs[0])
        if bval is not None:
            if isinstance(bval, float):
                n.inputs[1].default_value = bval
            else:
                nt.links.new(bval, n.inputs[1])
        return n.outputs[0]

    t = op("FRACT", op("DIVIDE", sep.outputs[axis], layer))  # 0..1 across each layer
    s = op("SUBTRACT", op("MULTIPLY", t, 2.0), 1.0)
    bead = op("SQRT", op("MAXIMUM", op("SUBTRACT", 1.0, op("MULTIPLY", s, s)), 0.0))  # round bead profile
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 1.0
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


def flat(name, hexcol, rough=0.5, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = srgb(hexcol)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = srgb(emit)
        b.inputs["Emission Strength"].default_value = strength
    return m


def screen_material(screen, strength=2.2):
    """Glossy black glass with the UI as emission, so the screen glows and still reflects the lights."""
    name = "Screen_" + screen
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = (0.004, 0.004, 0.005, 1)
    b.inputs["Roughness"].default_value = 0.04
    b.inputs["Specular IOR Level"].default_value = 0.35
    b.inputs["Emission Strength"].default_value = strength
    img = bpy.data.images.load(os.path.join(SCREENS, screen + ".png"), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    return m


# ---------------------------------------------------------------- geometry
def mesh_box(name, x0, x1, y0, y1, z0, z1):
    me = bpy.data.meshes.get(name)
    if me is None:
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bm.to_mesh(me)
        bm.free()
        me.transform(Matrix.Diagonal(((x1 - x0), (y1 - y0), (z1 - z0), 1)))
        me.transform(Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)))
    return me


def screen_mesh():
    """Active area x -22.1..21.1, y -30.85..26.75 [M], UV 0..1 = the 240 x 320 screen, top = USB edge."""
    me = bpy.data.meshes.get("K10_Screen_Area")
    if me is None:
        me = bpy.data.meshes.new("K10_Screen_Area")
        x0, x1, y0, y1, z = -22.1, 21.1, -30.85, 26.75, 6.36
        me.from_pydata([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new(name="UV")
        for i, c in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
            uv.data[i].uv = c
    return me


def part_mesh(name):
    """A smooth-shaded copy of a part mesh (sharp above 35 deg) so the R6 corners read as round."""
    key = "Hero_" + name
    me = bpy.data.meshes.get(key)
    if me is None:
        me = bpy.data.objects[name].data.copy()
        me.name = key
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(35))
    return me


def link(col, name, me, mat, parent, M=None):
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    if M is not None:
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = M
    if mat:  # meshes are shared between devices, so the material sits on the object
        if len(ob.data.materials) == 0:
            ob.data.materials.append(None)
        for slot in ob.material_slots:
            slot.link = "OBJECT"
            slot.material = mat
    if name.split(".")[0].endswith(("Shell", "Leaf", "Cap_A", "Cap_B", "Cradle")):
        bev = ob.modifiers.new("edge_bevel", "BEVEL")
        bev.width, bev.segments, bev.limit_method, bev.angle_limit = 0.35, 2, "ANGLE", math.radians(40)
        bev.harden_normals = True
    return ob


def ks_matrices():
    """Device standing on the open kickstand with its bottom-back edge at the origin, and the leaf."""
    Q, _, _ = P["ks_desk"]()
    s, c = math.sin(P["KS_LEAN"]), math.cos(P["KS_LEAN"])
    R = Matrix(((1, 0, 0), (0, s, -c), (0, c, s)))
    M = R.to_4x4()
    M.translation = -(R @ Vector((0, Q[0], Q[1])))
    yp, zp = P["KS_PIN"]
    hinge = Matrix.Translation((0, yp, zp)) @ Matrix.Rotation(P["KS_OPEN"], 4, "X") @ Matrix.Translation((0, -yp, -zp))
    return M, hinge


def cradle_matrices():
    """Device seated in the 20-degree desk cradle (cradle base on z = 0, centred on x = 0), and the cradle."""
    _, _, P0, _, m = P["cradle_profile"]()
    s, c = math.sin(P["TILT"]), math.cos(P["TILT"])
    R = Matrix(((1, 0, 0), (0, s, -c), (0, c, s)))
    M = R.to_4x4()
    M.translation = Vector((0, P0[0] + 0.4 * m[0], P0[1] + 0.4 * m[1])) - R @ Vector((0, P["YB"], P["ZF"]))
    C = bpy.data.objects["Desk_Cradle"].matrix_world.copy()
    C.translation.x -= P["CRADLE_X"]
    return M, C


def device(sc, tag, back="Back_Shell", colorway="vibo", screen="home-needs-you", leaf=None, cradle=None):
    """One assembled device under an empty 'Dev_<tag>' (device frame). leaf: None, 'folded' or 'open'.
    cradle: a colour for the desk cradle, which is placed so that root = placement @ cradle_matrices()[0]."""
    col = collection(sc, "Dev_" + tag)
    root = bpy.data.objects.new("Dev_" + tag, None)
    root.empty_display_size = 20
    col.objects.link(root)
    cw = COLORWAYS[colorway]
    m_front = plastic("PETG_front_" + colorway, cw["front"])
    m_back = plastic("PETG_back_" + colorway, cw["back"])
    m_caps = plastic("PETG_caps_" + colorway, cw["caps"], axis="X", layer=0.12)
    m_leaf = plastic("PETG_leaf_" + colorway, cw["leaf"])
    link(col, tag + "_Front_Shell", part_mesh("Front_Shell"), m_front, root)
    link(col, tag + "_" + back, part_mesh(back), m_back, root)
    link(col, tag + "_Button_Cap_A", part_mesh("Button_Cap_A"), m_caps, root)
    link(col, tag + "_Button_Cap_B", part_mesh("Button_Cap_B"), m_caps, root)
    if leaf:
        _, hinge = ks_matrices()
        link(col, tag + "_Kickstand_Leaf", part_mesh("Kickstand_Leaf"), m_leaf, root, hinge if leaf == "open" else None)
    if cradle:
        M, C = cradle_matrices()
        link(col, tag + "_Desk_Cradle", part_mesh("Desk_Cradle"), plastic("PETG_cradle_" + cradle, cradle), root, M.inverted() @ C)
    # K10 stand-in, visible only through the bezel openings
    link(col, tag + "_PCB", mesh_box("K10_PCB", -26.18, 25.22, -41.5, 41.5, 1.02, 2.63), flat("K10_PCB", "#1d3b2a", 0.45), root)
    link(col, tag + "_Screen_Module", mesh_box("K10_Screen_Module", -24.0, 23.0, -33.2, 29.0, 2.63, 6.34), flat("K10_Black", "#050506", 0.2), root)
    link(col, tag + "_Screen", screen_mesh(), screen_material(screen), root)
    for i, x in enumerate((-6.0, -0.4, 5.2)):
        link(col, f"{tag}_LED{i}", mesh_box(f"K10_LED{i}", x - 1, x + 1, -33.6, -32.0, 2.63, 3.2), flat("K10_LED", "#ffb070", 0.3, emit="#ff9a4a", strength=6.0), root)
    for x in (-0.38, 9.54, 15.98, 23.03):
        link(col, f"{tag}_Sensor{x}", mesh_box(f"K10_Sensor{x}", x - 1.2, x + 1.2, 38.2, 40.6, 2.63, 3.6), flat("K10_Sensor", "#bfc3c7", 0.35, metal=0.6), root)
    return root


def carabiner(sc, tag, parent, y0=57.0, zc=-16.3, r_in=5.5, wire=2.0, length=46.0):
    """Wire loop seated on the eye (render-only, after render_previews.carabiner_prop), brushed aluminium."""
    R = r_in + wire
    path = []
    for k in range(33):
        a = math.pi * k / 32
        path.append((y0 - R * math.sin(a), zc + R * math.cos(a)))
    path.append((y0 + length / 2, zc - R))
    for k in range(33):
        a = math.pi * k / 32
        path.append((y0 + length - R * math.sin(-a), zc - R * math.cos(a)))
    path.append((y0 + length / 2, zc + R))
    bm = bmesh.new()
    rings, n, seg = [], len(path), 20
    for i, (y, z) in enumerate(path):
        y1, z1 = path[(i + 1) % n]
        y_, z_ = path[i - 1]
        t = Vector((0, y1 - y_, z1 - z_)).normalized()
        nrm = Vector((0, -t.z, t.y))
        rings.append([bm.verts.new(Vector((-0.48, y, z)) + wire * (math.cos(2 * math.pi * j / seg) * Vector((1, 0, 0)) + math.sin(2 * math.pi * j / seg) * nrm)) for j in range(seg)])
    for i in range(n):
        a, b = rings[i], rings[(i + 1) % n]
        for j in range(seg):
            bm.faces.new((a[j], a[(j + 1) % seg], b[(j + 1) % seg], b[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Carabiner_" + tag)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    col = parent.users_collection[0]
    return link(col, tag + "_Carabiner", me, flat("Anodised_Amber", AMBER, 0.28, metal=1.0), parent)


def cyclorama(sc, hexcol, name="Backdrop", radius=260.0, depth=900.0, height=700.0, width=3000.0):
    """Seamless infinity cove: floor, quarter-circle bend, wall. Floor at z = 0, wall at y = +radius."""
    col = collection(sc, "Studio")
    prof = [(-depth, 0.0)] + [(radius * math.sin(math.pi / 2 * k / 24), radius - radius * math.cos(math.pi / 2 * k / 24)) for k in range(25)] + [(radius, height)]
    bm = bmesh.new()
    left = [bm.verts.new((-width / 2, y, z)) for y, z in prof]
    right = [bm.verts.new((width / 2, y, z)) for y, z in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.data.materials.append(flat("Backdrop_" + hexcol, hexcol, 0.6))
    return ob


def area(sc, name, loc, target, size, power, color="#fff4ea", shape="RECTANGLE", size_y=None):
    col = collection(sc, "Studio")
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = shape
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.energy = power
    ld.color = srgb(color)[:3]
    ob = bpy.data.objects.new(name, ld)
    col.objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def camera(sc, loc, target, lens=85, fstop=None, focus=None):
    cd = bpy.data.cameras.get("Hero_Cam") or bpy.data.cameras.new("Hero_Cam")
    cam = bpy.data.objects.get("Hero_Cam")
    if cam is None:
        cam = bpy.data.objects.new("Hero_Cam", cd)
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    cd.clip_start, cd.clip_end = 5, 20000
    cd.lens = lens
    cd.sensor_width = 36
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.dof.use_dof = fstop is not None
    if fstop:
        cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = (Vector(focus or target) - Vector(loc)).length
    sc.camera = cam
    return cam


def spot(sc, name, loc, target, power, color, angle=60, blend=1.0, radius=40):
    col = collection(sc, "Studio")
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy, ld.spot_size, ld.spot_blend, ld.shadow_soft_size = power, math.radians(angle), blend, radius
    ld.color = srgb(color)[:3]
    ob = bpy.data.objects.new(name, ld)
    col.objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


def studio(sc, backdrop, key=1.0, glow=None):
    """Big soft key (left), broad fill (right), two rim strips behind, soft top; glow = a warm pool
    of light on the backdrop wall behind the product."""
    cyclorama(sc, backdrop)
    if glow:
        spot(sc, "Backdrop_Glow", (0, -150, 160), (0, 260, 120), 2.5e6, glow, angle=70)
    area(sc, "Key", (-400, -170, 300), (0, 0, 40), 380, 5.0e6 * key, "#fff1e4", size_y=260)
    area(sc, "Fill", (360, -200, 120), (0, 0, 40), 600, 1.2e6 * key, "#ffe9dc")
    area(sc, "Rim_L", (-230, 220, 160), (0, 0, 40), 500, 3.0e6 * key, "#ffd2b0", size_y=60)
    area(sc, "Rim_R", (260, 200, 200), (0, 0, 40), 500, 2.4e6 * key, "#ffffff", size_y=60)
    area(sc, "Top", (0, 220, 520), (0, 40, 0), 400, 1.2e6 * key, "#ffffff")


def exclude_screens(sc):
    """Light linking: studio lights don't reach the screens, so the UI is never washed out by a
    softbox reflection. The screens still reflect the backdrop and the other devices."""
    recv = bpy.data.collections.get("Hero_Screen_Excl") or bpy.data.collections.new("Hero_Screen_Excl")
    for ob in list(recv.objects):
        recv.objects.unlink(ob)
    for ob in sc.objects:
        if ob.name.endswith("_Screen"):
            recv.objects.link(ob)
    for ob in sc.objects:
        if ob.type == "LIGHT":
            ob.light_linking.receiver_collection = recv
            for co in recv.collection_objects:
                co.light_linking.link_state = "EXCLUDE"


# ---------------------------------------------------------------- shots
def place(root, M):
    root.matrix_world = M
    bpy.context.view_layer.update()


def T(x=0.0, y=0.0, z=0.0):
    return Matrix.Translation((x, y, z))


def Rz(deg):
    return Matrix.Rotation(math.radians(deg), 4, "Z")


def Rx(deg):
    return Matrix.Rotation(math.radians(deg), 4, "X")


def lying():
    """Lying on its back, screen up (back face at z = 0)."""
    return T(z=-P["ZK"])


BACKDROP = {"hero": "#2a2a2f"}


def shot_hero(sc):
    studio(sc, BACKDROP["hero"], glow=ORANGE)
    M, _ = ks_matrices()
    a = device(sc, "A", "Kickstand_Back_Shell", "vibo", "home-needs-you", leaf="open")
    place(a, Rz(-14) @ M)
    Mc, _ = cradle_matrices()
    b = device(sc, "B", "Back_Shell", "cream", "question", cradle=ORANGE)
    place(b, T(-125, 40, 0) @ Rz(24) @ Mc)
    c = device(sc, "C", "Carabiner_Back_Shell", "ember", "home-working")
    place(c, T(110, 25, 0) @ Rz(55) @ lying())
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    camera(sc, (80, -360, 175), (-28, 25, 34), lens=58, fstop=3.2, focus=(0, -10, 45))


def shot_lineup(sc):
    """The three back shells side by side, seen from behind: plain + cradle, kickstand, carabiner."""
    studio(sc, "#e9a07a")
    M, _ = ks_matrices()
    Mc, _ = cradle_matrices()
    a = device(sc, "A", "Back_Shell", "cream", "home-working", cradle=CHARCOAL)
    place(a, T(-100, 0, 0) @ Rz(180 - 12) @ Mc)
    b = device(sc, "B", "Kickstand_Back_Shell", "vibo", "home-needs-you", leaf="open")
    place(b, T(0, 10, 0) @ Rz(180) @ M)
    c = device(sc, "C", "Carabiner_Back_Shell", "night", "voice", cradle=ORANGE)
    place(c, T(100, 0, 0) @ Rz(180 + 12) @ Mc)
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    camera(sc, (70, -520, 210), (0, 15, 40), lens=50, fstop=8.0)


def shot_kickstand(sc):
    """Macro on the fold-out leaf and its hinge, from behind and low."""
    studio(sc, "#efe4d3")
    M, _ = ks_matrices()
    a = device(sc, "A", "Kickstand_Back_Shell", "vibo", "home-needs-you", leaf="open")
    place(a, Rz(145) @ M)
    pin = a.matrix_world @ Vector((-0.48, P["KS_PIN"][0], P["KS_PIN"][1]))
    mid = a.matrix_world @ Vector((-0.48, 0.0, P["ZK"] - 8))
    look_at = pin.lerp(mid, 0.45)
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1200
    side = a.matrix_world.to_3x3() @ Vector((-0.85, 0.0, -0.55))  # left side and back of the device
    side.z = 0
    look_at = look_at + Vector((0, 0, -10))
    cam = look_at + side.normalized() * 330 + Vector((0, 0, 20))
    camera(sc, cam, look_at, lens=85, fstop=4.0, focus=pin)


def shot_carabiner(sc):
    """The device hanging from its carabiner eye, close on the eye."""
    studio(sc, "#e9a07a")
    a = device(sc, "A", "Carabiner_Back_Shell", "night", "home-needs-you")
    carabiner(sc, "A", a, length=60.0)
    place(a, T(0, 0, 75) @ Rz(-28) @ Rx(90) @ Rx(-8))
    eye = a.matrix_world @ Vector((-0.48, 52.0, -16.3))
    look_at = eye + Vector((0, 0, -14))
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1200
    front = a.matrix_world.to_3x3() @ Vector((-0.6, 0.0, 0.8))  # front-left of the device
    front.z = 0
    cam = look_at + front.normalized() * 250 + Vector((0, 0, 55))
    camera(sc, cam, look_at, lens=85, fstop=4.0, focus=eye)


def shot_screens(sc):
    """Flat lay from above: four colourways, four screens."""
    studio(sc, "#e9a07a")
    for i, (cw, scr, x, y, r) in enumerate([("vibo", "home-needs-you", -105, 30, 8), ("cream", "question", -35, -20, -5), ("ember", "confirm", 35, 25, 6), ("night", "voice-reply", 105, -15, -9)]):
        d = device(sc, "S%d" % i, "Back_Shell", cw, scr)
        place(d, T(x, y, 0) @ Rz(r) @ lying())
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    camera(sc, (0, -60, 520), (0, 5, 0), lens=50, fstop=11.0)


SHOTS = {"hero": shot_hero, "lineup": shot_lineup, "kickstand": shot_kickstand, "carabiner": shot_carabiner, "screens": shot_screens}


def build_scene(name="hero"):
    sc = scene()
    clear(sc)
    SHOTS[name](sc)
    exclude_screens(sc)
    return sc


def render(name, samples=None, path=None, percentage=100):
    sc = build_scene(name)
    if samples:
        sc.cycles.samples = samples
    sc.render.resolution_percentage = percentage
    sc.render.filepath = path or os.path.join(OUT, f"k10-{name}.png")
    with bpy.context.temp_override(scene=sc):
        bpy.ops.render.render(write_still=True, scene=sc.name)
    return sc.render.filepath


def render_shots(names=None, **kw):
    return [render(n, **kw) for n in (names or list(SHOTS))]


def render_turntable(out_dir, frames=48, samples=64, size=(640, 480)):
    """Frames for a looping turntable: the device turns, the lights and camera stay put.
    Encode with ffmpeg, e.g. (see docs/design/blender-render-notes.md):
    ffmpeg -framerate 16 -i f_%03d.png -vf "split[a][b];[a]palettegen[p];[b][p]paletteuse" k10-turntable.gif"""
    sc = scene()
    clear(sc)
    studio(sc, "#2a2a2f", glow=ORANGE)
    M, _ = ks_matrices()
    a = device(sc, "A", "Kickstand_Back_Shell", "vibo", "home-needs-you", leaf="open")
    exclude_screens(sc)
    sc.cycles.samples = samples
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    centre = Vector((0, 20, 0))  # roughly under the device's footprint (case edge + leaf foot)
    camera(sc, (0, -300, 120), (0, 0, 38), lens=60, fstop=5.6, focus=(0, 0, 40))
    os.makedirs(out_dir, exist_ok=True)
    for i in range(frames):
        place(a, T(*centre) @ Rz(360.0 * i / frames - 25) @ T(*-centre) @ M)
        sc.render.filepath = os.path.join(out_dir, "f_%03d.png" % i)
        with bpy.context.temp_override(scene=sc):
            bpy.ops.render.render(write_still=True, scene=sc.name)
    return out_dir
