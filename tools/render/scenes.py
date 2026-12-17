"""Gerätebilder für MinePower in Blender rendern (seit 3.6, neu in 3.7).

    blender -b --factory-startup -P scenes.py -- <szene> <ausgabe.png> --layout layout.json [--samples N] [--size 1440]

Szenen: car_on, car_sleep, car_empty, water, heatpump, climate, battery

Einheitlicher Aufbau: Jedes Gerät steht in einer Raumecke (zwei Wände) auf
derselben Bodenplatte, gleiche Kamera, gleiches Licht. Auto in der Garage,
Warmwasserspeicher und Speicher im Hauswirtschaftsraum, Wärmepumpe draußen
an der Hauswand, Klimagerät im Wohnzimmer.

Projektion wie im Frontend (SceneArt): (x, y, z) → viewBox 120 × 100 bei
(60 + (x − y)·0.866, 58 + (x + y)·0.5 − z). Blender bekommt (y, x, z).

Live-Ebenen: Flächen, hinter denen etwas Lebendiges passiert (Sichtfenster
im Speicher, Ladestandsleiste, Akku-Leiste, Ventilator), bekommen einen
Holdout-Shader und sind im PNG durchsichtig. Das Frontend zeichnet den
Inhalt UNTER das Bild – Rahmen, Gitter und Verdeckung stammen damit aus dem
Rendering und passen immer. Maße kommen aus layout.json (gemeinsam mit dem
Frontend). Alles aus Grundkörpern, keine fremden Modelle.
"""
from __future__ import annotations

import json
import math
import sys

import bmesh
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SCENE = ARGS[0] if ARGS else "car_on"
OUT = ARGS[1] if len(ARGS) > 1 else f"/tmp/{SCENE}.png"
SAMPLES = int(ARGS[ARGS.index("--samples") + 1]) if "--samples" in ARGS else 160
SIZE = int(ARGS[ARGS.index("--size") + 1]) if "--size" in ARGS else 1440
LAYOUT = ARGS[ARGS.index("--layout") + 1] if "--layout" in ARGS else "layout.json"
GPU = "--cpu" not in ARGS
L = json.load(open(LAYOUT))
T, WT, H = L["T"], L["wallT"], L["H"]

#: Verschiebung für Baugruppen (Auto) – wird in allen Erzeugern angewandt
OFF = [0.0, 0.0, 0.0]


def V(x, y, z):
    """MinePower-Koordinaten → Blender (mit Verschiebung OFF)."""
    return Vector((y + OFF[1], x + OFF[0], z + OFF[2]))


def hexcol(h: str, a: float = 1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return (*lin, a)


# ------------------------------------------------------------------ Szene

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.film_transparent = True
    sc.render.resolution_x = SIZE
    sc.render.resolution_y = int(SIZE * 100 / 120)
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.cycles.max_bounces = 8
    if GPU:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
                for d in prefs.devices:
                    d.use = d.type != "CPU"
                sc.cycles.device = "GPU"
                print("GPU:", kind)
                break
            except Exception:  # noqa: BLE001
                continue

    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 120 / 1.224745
    cam_data.shift_y = 8 / 120
    cam_data.clip_end = 1000
    cam = bpy.data.objects.new("cam", cam_data)
    sc.collection.objects.link(cam)
    cam.location = (200, 200, 200)
    cam.rotation_euler = (math.radians(54.735610), 0, math.radians(135))
    sc.camera = cam

    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = hexcol("#f1f4f8")
    bg.inputs[1].default_value = 0.55
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 3.8
    sun_d.angle = math.radians(10)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    # Sonne von vorn links oben: Schatten fallen nach hinten rechts auf Boden und Wand
    d = Vector((1.0, 0.35, 1.3)).normalized()  # Blender (y, x, z) – Richtung ZUR Sonne
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    fill_d = bpy.data.lights.new("fill", "AREA")
    fill_d.energy = 4500
    fill_d.size = 140
    fill = bpy.data.objects.new("fill", fill_d)
    sc.collection.objects.link(fill)
    fill.location = V(90, 60, 80)
    fill.rotation_euler = (V(90, 60, 80) * -1).normalized().to_track_quat("-Z", "Y").to_euler()


MATS: dict[str, bpy.types.Material] = {}


def mat(name: str, color: str, rough=0.5, metal=0.0, coat=0.0, emit: str | None = None, emit_strength=0.0,
        transmission=0.0) -> bpy.types.Material:
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexcol(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.06
    if emit:
        b.inputs["Emission Color"].default_value = hexcol(emit)
        b.inputs["Emission Strength"].default_value = emit_strength
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
    MATS[name] = m
    return m


def holdout() -> bpy.types.Material:
    """Durchsichtig im PNG – hier zeichnet das Frontend live darunter."""
    if "holdout" in MATS:
        return MATS["holdout"]
    m = bpy.data.materials.new("holdout")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    h = nt.nodes.new("ShaderNodeHoldout")
    nt.links.new(h.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    MATS["holdout"] = m
    return m


def pattern_mat(name, kind, c1, c2, scale, rough=0.5, mortar=0.03, brick_w=1.0, row_h=1.0, noise=0.0):
    """Boden mit Fliesen/Dielen (Brick-Textur, Objektkoordinaten in Szeneneinheiten)."""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1 / scale
    br.inputs["Mortar Size"].default_value = mortar
    br.inputs["Brick Width"].default_value = brick_w
    br.inputs["Row Height"].default_value = row_h
    br.inputs["Color1"].default_value = hexcol(c1)
    br.inputs["Color2"].default_value = hexcol(c2)
    br.inputs["Mortar"].default_value = hexcol("#b9bec4" if kind == "tile" else "#7a5b3a")
    br.offset = 0.5 if kind == "wood" else 0.0
    br.squash = 1.0
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    if noise:
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.6
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = noise
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(br.outputs["Color"], mix.inputs[6])
        nt.links.new(nz.outputs["Color"], mix.inputs[7])
        nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    else:
        nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    MATS[name] = m
    return m


def obj_from_bm(bm, name, mats, smooth=True, closed=True):
    # V() tauscht x/y (Spiegelung) – Normalen danach neu nach außen richten
    if closed:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return o


def add_mod(o, kind, **kw):
    m = o.modifiers.new(kind.lower(), kind)
    for k, v in kw.items():
        setattr(m, k, v)
    return m


def rbox(x, y, z, dx, dy, dz, m, bevel=0.6, segs=4, name="box", top=None):
    """Quader mit runden Kanten. top = anderes Material für die Oberseite."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        cx, cy, cz = v.co.x + 0.5, v.co.y + 0.5, v.co.z + 0.5
        v.co = V(x + cx * dx, y + cy * dy, z + cz * dz)
    mats = [m]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if top is not None:
        mats.append(top)
        for f in bm.faces:
            f.normal_update()
            if f.normal.z > 0.9:
                f.material_index = 1
    o = obj_from_bm(bm, name, mats, smooth=False)
    if bevel > 0:
        add_mod(o, "BEVEL", width=min(bevel, dx / 2.05, dy / 2.05, dz / 2.05), segments=segs, limit_method="NONE",
                harden_normals=False)
        for p in o.data.polygons:
            p.use_smooth = True
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def cyl_z(cx, cy, z0, r, h, m, bevel=0.5, verts=96, name="cyl"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r, depth=h)
    for v in bm.verts:
        v.co = V(cx + v.co.y, cy + v.co.x, z0 + h / 2 + v.co.z)
    o = obj_from_bm(bm, name, [m], smooth=True)
    if bevel:
        add_mod(o, "BEVEL", width=bevel, segments=5, limit_method="ANGLE")
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def cyl_axis(axis, c, a0, r, w, m, bevel=0.3, verts=64, name="cyl"):
    """Zylinder entlang MinePower-x oder -y. c = Mittelpunkt der beiden anderen Achsen, a0 = Start."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r, depth=w)
    for v in bm.verts:
        p, q, s = v.co
        if axis == "y":   # Achse y, Querschnitt (x, z)
            v.co = V(c[0] + p, a0 + w / 2 + s, c[1] + q)
        else:             # Achse x, Querschnitt (y, z)
            v.co = V(a0 + w / 2 + s, c[0] + p, c[1] + q)
    o = obj_from_bm(bm, name, [m], smooth=True)
    if bevel:
        add_mod(o, "BEVEL", width=bevel, segments=4, limit_method="ANGLE")
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def bezier(points, r, m, name="curve", res=32):
    """Kabel/Rohr als kubische Bézierkurve (Start, c1, c2, Ende) – identisch mit dem SVG-Pfad."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 6
    cu.resolution_u = res
    cu.use_fill_caps = True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(1)
    a, c1, c2, b = [V(*p) for p in points]
    p0, p1 = sp.bezier_points[0], sp.bezier_points[1]
    p0.co, p0.handle_right, p0.handle_left = a, c1, a + (a - c1)
    p1.co, p1.handle_left, p1.handle_right = b, c2, b + (b - c2)
    o = bpy.data.objects.new(name, cu)
    o.data.materials.append(m)
    bpy.context.scene.collection.objects.link(o)
    return o


def tube(points, r, m, cyclic=False, name="tube"):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, co in zip(sp.points, points):
        p.co = (*V(*co), 1)
    sp.use_cyclic_u = cyclic
    o = bpy.data.objects.new(name, cu)
    o.data.materials.append(m)
    bpy.context.scene.collection.objects.link(o)
    return o


def decal(target, plane, u0, u1, v0, v1, at, m, offset=0.04, thick=0.06, name="decal", nu=24, nv=4, project=True):
    """Aufkleber auf gekrümmter Fläche: Gitter vor der Fläche, per Shrinkwrap aufgelegt.
    plane 'x': Gitter in (y=u, z=v) bei x=at, projiziert entlang −x (bzw. +x wenn at < 0).
    plane 'y': Gitter in (x=u, z=v) bei y=at, projiziert entlang −y."""
    bm = bmesh.new()
    vs = []
    for i in range(nu + 1):
        row = []
        for j in range(nv + 1):
            u = u0 + (u1 - u0) * i / nu
            v = v0 + (v1 - v0) * j / nv
            row.append(bm.verts.new(V(at, u, v) if plane == "x" else V(u, at, v)))
        vs.append(row)
    for i in range(nu):
        for j in range(nv):
            bm.faces.new((vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]))
    o = obj_from_bm(bm, name, [m], smooth=True, closed=False)
    sw = add_mod(o, "SHRINKWRAP", target=target, offset=offset)
    if project:
        sw.wrap_method = "PROJECT"
        # MinePower-x = Blender-Y, MinePower-y = Blender-X
        if plane == "x":
            sw.use_project_y = True
        else:
            sw.use_project_x = True
        sw.use_negative_direction = True
        sw.use_positive_direction = True
    else:
        sw.wrap_method = "NEAREST_SURFACEPOINT"
    if thick:
        add_mod(o, "SOLIDIFY", thickness=thick, offset=1.0)
    return o


def poly_decal(target, plane, poly, at, m, offset=0.04, thick=0.05, name="pdecal", step=0.35, cuts=2):
    """Aufkleber mit beliebigem Umriss (poly in (u, v) der Ebene) auf gekrümmter Fläche.
    plane 'x': (y=u, z=v) bei x=at; 'y': (x=u, z=v) bei y=at; 'z': (x=u, y=v) bei z=at."""
    bm = bmesh.new()
    def P3(u, v):
        return V(at, u, v) if plane == "x" else V(u, at, v) if plane == "y" else V(u, v, at)
    vs = []
    for i in range(len(poly)):
        (u0, v0), (u1, v1) = poly[i], poly[(i + 1) % len(poly)]
        n = max(1, int(math.hypot(u1 - u0, v1 - v0) / step))
        for k in range(n):
            t = k / n
            vs.append(bm.verts.new(P3(u0 + (u1 - u0) * t, v0 + (v1 - v0) * t)))
    bm.faces.new(vs)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    for _ in range(cuts):
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    o = obj_from_bm(bm, name, [m], smooth=True, closed=False)
    sw = add_mod(o, "SHRINKWRAP", target=target, offset=offset)
    sw.wrap_method = "PROJECT"
    if plane == "x":
        sw.use_project_y = True
    elif plane == "y":
        sw.use_project_x = True
    else:
        sw.use_project_z = True
    sw.use_negative_direction = True
    sw.use_positive_direction = True
    if thick:
        add_mod(o, "SOLIDIFY", thickness=thick, offset=1.0)
    return o


def save_anchors(extra: dict):
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    bpy.context.view_layer.update()
    out = {}
    for k, p in extra.items():
        co = world_to_camera_view(sc, sc.camera, V(*p))
        out[k] = [round(co.x * 120, 2), round((1 - co.y) * 100, 2)]
    print("ANCHORS", json.dumps(out))


def render():
    bpy.context.scene.render.filepath = OUT
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------- Raumecke

def tile_side_mat():
    """Seiten der Bodenplatte: Verlauf grün → blau (Markenzeichen, wie im Energiefluss)."""
    m = bpy.data.materials.new("tile")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.55
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    sc = nt.nodes.new("ShaderNodeMath")
    sc.operation = "MULTIPLY_ADD"
    sc.inputs[1].default_value = 1 / (4 * T)
    sc.inputs[2].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = hexcol("#a3cf3c")
    ramp.color_ramp.elements[1].position = 0.9
    ramp.color_ramp.elements[1].color = hexcol("#4f86c6")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["Y"], sub.inputs[0])
    nt.links.new(sep.outputs["X"], sub.inputs[1])
    nt.links.new(sub.outputs[0], sc.inputs[0])
    nt.links.new(sc.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m


FLOORS = {
    "garage": lambda: mat("fl_garage", "#a9afb6", rough=0.32, coat=0.25),
    "utility": lambda: pattern_mat("fl_util", "tile", "#dcdfe2", "#d3d7db", scale=6.0, rough=0.35, mortar=0.025),
    "living": lambda: pattern_mat("fl_wood", "wood", "#c9a06f", "#b98d5c", scale=3.0, rough=0.45, mortar=0.01,
                                  brick_w=6.0, row_h=1.0, noise=0.25),
    "garden": lambda: pattern_mat("fl_grass", "tile", "#9cbf78", "#93b86f", scale=60.0, rough=0.9, mortar=0.0, noise=0.35),
}
WALLS = {
    "garage": ("#d9dce0", "#cdd1d6"),
    "utility": ("#f2efe9", "#e8e4dc"),
    "living": ("#ece7df", "#e2dcd2"),
    "garden": ("#f1ece3", "#e6e0d5"),
}


def room(kind: str):
    """Bodenplatte mit Boden und zwei Wänden hinten (x = −T und y = −T)."""
    rbox(-T, -T, -7, 2 * T, 2 * T, 7, tile_side_mat(), bevel=0.5, name="tile", top=FLOORS[kind]())
    a, b = WALLS[kind]
    wa, wb = mat(f"wallA_{kind}", a, rough=0.85), mat(f"wallB_{kind}", b, rough=0.85)
    cap = mat("wallcap", "#ffffff", rough=0.6)
    rbox(-T, -T + WT, 0, WT, 2 * T - WT, H, wa, bevel=0.15, name="wallA", top=cap)
    rbox(-T, -T, 0, 2 * T, WT, H, wb, bevel=0.15, name="wallB", top=cap)
    if kind == "garden":
        # Sockel der Hauswand
        sock = mat("sockel", "#7b8088", rough=0.7)
        rbox(-T + WT - 0.01, -T + WT, 0, 0.35, 2 * T - WT, 3.2, sock, bevel=0.08, name="sockA")
        rbox(-T + WT, -T + WT - 0.01, 0, 2 * T - WT, 0.35, 3.2, sock, bevel=0.08, name="sockB")
    else:
        skirt = mat("skirt", "#ffffff", rough=0.5)
        rbox(-T + WT - 0.01, -T + WT, 0, 0.3, 2 * T - WT, 1.0, skirt, bevel=0.08, name="skirtA")
        rbox(-T + WT, -T + WT - 0.01, 0, 2 * T - WT, 0.3, 1.0, skirt, bevel=0.08, name="skirtB")


def window_on_wall_a(y0, y1, z0, z1, glass="#a9c8e2"):
    """Fenster in der linken Wand (Ebene x = −T + WT), Blick in den Himmel."""
    x = -T + WT
    frame = mat("winframe", "#ffffff", rough=0.4)
    gl = mat("winglass", glass, rough=0.06, coat=0.6)
    rbox(x - 0.05, y0, z0, 0.45, y1 - y0, z1 - z0, frame, bevel=0.15, name="winframe")
    rbox(x + 0.2, y0 + 0.7, z0 + 0.7, 0.32, y1 - y0 - 1.4, z1 - z0 - 1.4, gl, bevel=0.05, name="winglass")
    rbox(x + 0.2, (y0 + y1) / 2 - 0.25, z0 + 0.7, 0.42, 0.5, z1 - z0 - 1.4, frame, bevel=0.05, name="winbar")
    rbox(x - 0.05, y0 - 0.3, z0 - 0.8, 1.6, y1 - y0 + 0.6, 0.8, frame, bevel=0.2, name="sill")


# ------------------------------------------------------------------- Auto

#: Querschnitte (x, Unterkante, Gürtellinie, Dach, halbe Breite, halbe Breite Dach)
SECS = [
    (-23.0, 3.4, 8.4, 8.8, 7.6, 6.4),
    (-22.5, 2.5, 9.6, 10.0, 8.8, 7.2),
    (-21.4, 2.0, 10.0, 11.0, 9.15, 7.5),
    (-18.9, 1.9, 10.1, 14.4, 9.25, 7.7),
    (-16.0, 1.9, 10.2, 15.9, 9.25, 7.9),
    (-10.0, 1.9, 10.2, 16.4, 9.25, 8.0),
    (-4.8, 1.9, 10.2, 16.45, 9.25, 8.0),
    (-3.6, 1.9, 10.2, 16.45, 9.25, 8.0),
    (2.6, 1.9, 10.1, 16.1, 9.25, 7.9),
    (6.4, 1.9, 9.9, 14.0, 9.25, 7.6),
    (10.2, 1.9, 9.5, 10.1, 9.2, 7.4),
    (15.0, 1.95, 8.9, 9.3, 9.1, 7.2),
    (19.0, 2.1, 8.0, 8.35, 8.85, 6.9),
    (21.7, 2.4, 6.9, 7.2, 8.4, 6.5),
    (23.0, 3.1, 5.8, 6.0, 7.4, 5.8),
]
#: Abschnitte (Index i → i+1), deren Seitenfenster Lack sind (B-Säule)
PILLAR = {6}


def ring(s):
    x, zb, belt, roof, w, wg = s
    roof = max(roof, belt + 0.35)
    zr5 = max(roof - 0.55, belt + 0.25)
    def half(sg):
        return [
            (x, sg * w * 0.9, zb), (x, sg * w, zb + 1.5), (x, sg * w, belt - 1.4), (x, sg * w * 0.985, belt),
            (x, sg * (w - 0.9), belt + 0.2), (x, sg * wg, zr5), (x, sg * wg * 0.78, roof),
        ]
    return half(-1) + list(reversed(half(1)))


def car_body():
    paint = mat("paint", "#f4f6f9", rough=0.22, coat=0.9)
    glass = mat("glass", "#121820", rough=0.05, coat=1.0)
    under = mat("under", "#16191d", rough=0.9)
    bm = bmesh.new()
    rings = [[bm.verts.new(V(*p)) for p in ring(s)] for s in SECS]
    n = len(rings[0])
    for i in range(len(SECS) - 1):
        a, b = SECS[i], SECS[i + 1]
        gh = (a[3] - a[2] > 1.5) or (b[3] - b[2] > 1.5)
        steep = gh and abs(b[3] - a[3]) / (b[0] - a[0]) > 0.3
        for k in range(n):
            k2 = (k + 1) % n
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            if k == n - 1:
                f.material_index = 2
            elif gh and steep and k in (5, 6, 7):
                f.material_index = 1          # Front-/Heckscheibe (A-/C-Säule bleiben Lack)
            else:
                f.material_index = 0
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body = obj_from_bm(bm, "body", [paint, glass, under], smooth=True)
    add_mod(body, "SUBSURF", levels=2, render_levels=3)
    C = L["car"]
    R, az = C["wheelR"], C["axleZ"]
    arch = mat("arch", "#16191d", rough=0.9)
    for wx in C["wheels"]:
        cutter = cyl_axis("y", (wx, az), -12, R + 0.85, 24, arch, bevel=0, verts=72, name="cut")
        cutter.hide_render = True
        cutter.display_type = "WIRE"
        bo = add_mod(body, "BOOLEAN", operation="DIFFERENCE", solver="EXACT")
        bo.object = cutter
        cyl_axis("y", (wx, az), -8.9, R + 0.8, 17.8, arch, bevel=0, name="archliner")
    return body


def wheels():
    C = L["car"]
    R, az, w = C["wheelR"], C["axleZ"], C["w"]
    tire = mat("tire", "#1b1d21", rough=0.8)
    rim = mat("rim", "#c9ced5", rough=0.25, metal=0.7)
    rim_d = mat("rimdark", "#3a4048", rough=0.4, metal=0.5)
    for wx in C["wheels"]:
        for side in (1, -1):
            width = 2.5
            y0 = w - 0.45 - width if side == 1 else -w + 0.45
            cyl_axis("y", (wx, az), y0, R, width, tire, bevel=0.8, verts=72, name="tire")
            face = y0 + width if side == 1 else y0
            sg = 1 if side == 1 else -1
            cyl_axis("y", (wx, az), face - (0.12 if side == 1 else 0.02), R * 0.72, 0.14, rim_d, bevel=0.05,
                     name="rimbase")
            cyl_axis("y", (wx, az), face - (0.02 if side == 1 else 0.1), R * 0.7, 0.12, rim, bevel=0.15,
                     name="rimface")
            for k in range(6):
                a = k / 6 * 2 * math.pi + 0.25
                cyl_axis("y", (wx + math.cos(a) * R * 0.44, az + math.sin(a) * R * 0.44),
                         face + (0.08 if sg > 0 else -0.16), R * 0.15, 0.08, rim_d, bevel=0, verts=24, name="hole")
            cyl_axis("y", (wx, az), face + (0.06 if sg > 0 else -0.14), R * 0.16, 0.1, rim_d, bevel=0.03,
                     name="cap")


def car(lights_on: bool):
    C = L["car"]
    OFF[:] = C["o"]
    body = car_body()
    wheels()
    w = C["w"]
    dark = mat("trim", "#1f242b", rough=0.45)
    lamp = mat("lamp_on" if lights_on else "lamp_off", "#f6f9ff" if lights_on else "#b9c1ca", rough=0.15,
               emit="#eaf3ff" if lights_on else None, emit_strength=8.0 if lights_on else 0)
    rear = mat("rear_on" if lights_on else "rear_off", "#e5484d" if lights_on else "#8c3237", rough=0.25,
               emit="#ff2d2d" if lights_on else None, emit_strength=1.2 if lights_on else 0)
    # Front: dunkles Band mit Lichtleiste, darunter Lufteinlass
    decal(body, "x", -7.0, 7.0, 4.9, 5.75, 30, dark, offset=0.02, thick=0.05, name="lampband")
    decal(body, "x", -6.6, 6.6, 5.15, 5.45, 30, lamp, offset=0.06, thick=0.04, name="headlight")
    decal(body, "x", -4.6, 4.6, 3.5, 4.3, 30, dark, offset=0.02, thick=0.05, name="intake")
    # Heck: durchgehende Rückleuchte
    # Rückleuchte: von hinten nicht sichtbar, nur die Ecke auf der Seite
    poly_decal(body, "y", [(-22.4, 7.6), (-20.6, 7.7), (-20.6, 8.2), (-22.6, 8.2)], 30, rear, offset=0.03,
               name="tailside")
    # Schweller (dunkel) mit Ladestands-Leiste (Holdout)
    S = C["strip"]
    decal(body, "y", S["x0"] - 0.6, S["x1"] + 0.6, 2.35, 5.1, 30, dark, offset=0.02, thick=0.04, name="sill", nu=40)
    decal(body, "y", S["x0"], S["x1"], S["z0"], S["z1"], 30, holdout(), offset=0.07, thick=0.02, name="socstrip",
          nu=40, nv=2)
    # Seitenfenster (sichtbare Seite y+): vorderes und hinteres Fenster, B-Säule dazwischen
    glass = MATS["glass"]
    poly_decal(body, "y", [(8.6, 10.45), (5.2, 15.0), (-3.9, 15.55), (-3.9, 10.45)], 30, glass, offset=0.03,
               name="winF")
    poly_decal(body, "y", [(-5.0, 10.45), (-5.0, 15.55), (-14.6, 15.2), (-18.6, 10.45)], 30, glass, offset=0.03,
               name="winR")
    # Glasdach: dunkle Fläche mit Lackrand
    poly_decal(body, "z", [(5.4, -6.0), (5.4, 6.0), (-15.0, 6.0), (-15.0, -6.0)], 30, glass, offset=0.03,
               name="roofglass", step=0.6)
    # Türfugen und Griffe (nur sichtbare Seite)
    seam = mat("seam", "#b7bec7", rough=0.5)
    for sx in (-4.2, 8.4):
        decal(body, "y", sx - 0.06, sx + 0.06, 2.6, 10.0, 30, seam, offset=0.01, thick=0.02, name="seam", nu=2, nv=12)
    for hx in (-12.0, -1.6):
        decal(body, "y", hx, hx + 2.0, 8.7, 9.05, 30, seam, offset=0.02, thick=0.03, name="handle", nu=6, nv=2)
    # Ladeklappe hinten links
    px, _, pz = C["port"]
    decal(body, "y", px - 0.9, px + 0.9, pz - 0.65, pz + 0.65, 30, mat("port", "#3a4048", rough=0.35), offset=0.03,
          thick=0.04, name="port", nu=6, nv=4)
    # Spiegel an der A-Säule
    for sg in (1, -1):
        y0m = w - 1.2 if sg > 0 else -w - 0.4
        rbox(6.6, y0m, 10.3, 2.2, 1.6, 1.3, MATS["paint"], bevel=0.55, name="mirror")
    OFF[:] = [0, 0, 0]


def wallbox():
    B = L["wallbox"]
    white = mat("wbwhite", "#f6f7f9", rough=0.3, coat=0.4)
    dark = mat("wbdark", "#1c2026", rough=0.25)
    x0, d, y0, w, z0, h = B["x0"], B["d"], B["y0"], B["w"], B["z0"], B["h"]
    rbox(x0, y0, z0, d, w, h, white, bevel=0.8, name="wb")
    # Display-Feld (Ladestand kommt live)
    rbox(x0 + d - 0.05, y0 + 0.8, z0 + h - 3.0, 0.15, w - 1.6, 1.6, dark, bevel=0.12, name="wbdisp")
    # Kabelhalter unten
    rbox(x0 + d - 0.6, y0 + w / 2 - 0.9, z0 - 0.5, 0.9, 1.8, 0.8, dark, bevel=0.3, name="wbgland")


def garage_extras():
    # Leuchtband an der rechten Wand, Bodenmarkierung, Radstopp
    lightm = mat("walllight", "#ffffff", rough=0.3, emit="#fff8ea", emit_strength=2.0)
    rbox(-18, -T + WT, 26.2, 30, 0.35, 0.7, lightm, bevel=0.15, name="lightbar")
    line = mat("floorline", "#f3c64b", rough=0.6)
    C = L["car"]
    oy = C["o"][1]
    for yy in (oy - 12.6, oy + 12.6):
        rbox(-24, yy - 0.4, 0.015, 48, 0.8, 0.05, line, bevel=0, name="line")
    # Regal mit Kisten an der rechten Wand
    shelf = mat("shelf", "#8a6a4a", rough=0.6)
    rbox(12, -T + WT, 14, 13, 3.2, 0.5, shelf, bevel=0.1, name="shelf")
    for i, (bx, col) in enumerate(((13, "#5b8fd1"), (17.4, "#e7a33b"), (21.4, "#7a8794"))):
        rbox(bx, -T + WT + 0.3, 14.5, 3.4, 2.6, 2.6 + (i % 2) * 0.8, mat(f"crate{i}", col, rough=0.6), bevel=0.25,
             name="crate")


def scene_car(variant: str):
    room("garage")
    garage_extras()
    wallbox()
    if variant != "empty":
        car(lights_on=variant == "on")
        bezier(L["carCable"], 0.42, mat("cable", "#22262c", rough=0.55), name="cable")
    else:
        # Kabel hängt aufgerollt an der Wallbox
        B = L["wallbox"]
        bezier([[B["x0"] + 1.8, B["y0"] + B["w"] / 2, B["z0"] - 0.2], [B["x0"] + 3.2, B["y0"] + 3, 2],
                [B["x0"] + 3.4, B["y0"] + 7.5, 2], [B["x0"] + 2.2, B["y0"] + B["w"] + 0.6, B["z0"] + 0.5]],
               0.42, mat("cable", "#22262c", rough=0.55), name="cable")
    C = L["car"]
    o = C["o"]
    p = C["port"]
    save_anchors({"port": (p[0] + o[0], p[1] + o[1], p[2]), "strip0": (C["strip"]["x0"] + o[0], C["strip"]["y"] + o[1],
                                                                          C["strip"]["z0"])})


# --------------------------------------------------------- Warmwasser

def tank(cx, cy, r, z0, z1, win, m_body, m_frame):
    """Stehender Speicher mit Sichtfenster (Holdout) und Rahmen."""
    cyl_z(cx, cy, z0, r, z1 - z0, m_body, bevel=1.6, name="tank")
    cyl_z(cx, cy, z1, r * 0.55, 1.4, mat("dome", "#e3e8ed", rough=0.35), bevel=0.5, name="dome")
    a0, a1 = win["a"] - win["half"], win["a"] + win["half"]
    wz0, wz1 = win["z0"], win["z1"]
    n = 32
    # Fensterfläche knapp vor dem Mantel: Holdout
    bm = bmesh.new()
    vs = []
    rr = r + 0.03
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        vs.append((bm.verts.new(V(cx + rr * math.cos(a), cy + rr * math.sin(a), wz0)),
                   bm.verts.new(V(cx + rr * math.cos(a), cy + rr * math.sin(a), wz1))))
    for i in range(n):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    obj_from_bm(bm, "window", [holdout()], smooth=True, closed=False)
    # Rahmen
    pts = []
    rf = r + 0.2
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + rf * math.cos(a), cy + rf * math.sin(a), wz1))
    for i in range(n, -1, -1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + rf * math.cos(a), cy + rf * math.sin(a), wz0))
    tube(pts, 0.42, m_frame, cyclic=True, name="frame")


def scene_water():
    room("utility")
    W = L["water"]
    cx, cy = W["c"]
    steel = mat("tankwhite", "#f3f5f8", rough=0.3, coat=0.5)
    frame = mat("frame", "#aab3bd", rough=0.3, metal=0.6)
    feet = mat("feet", "#6b7280", rough=0.6)
    for a in (0.3, 2.4, 4.4):
        rbox(cx + 7 * math.cos(a) - 0.8, cy + 7 * math.sin(a) - 0.8, 0, 1.6, 1.6, W["z0"] + 0.3, feet, bevel=0.3,
             name="foot")
    tank(cx, cy, W["r"], W["z0"], W["z1"], W["win"], steel, frame)
    # Anschlüsse: Kalt unten, Warm oben, Richtung rechte Wand
    hot, cold = mat("hot", "#d9534f", rough=0.4), mat("cold", "#3b82f6", rough=0.4)
    for z, m in ((W["z1"] - 4, hot), (W["z0"] + 3.5, cold)):
        a = -0.25
        sx, sy = cx + (W["r"] - 0.4) * math.cos(a), cy + (W["r"] - 0.4) * math.sin(a)
        bezier([(sx, sy, z), (sx + 4, sy, z), (sx + 5, -T + WT + 3, z), (sx + 5, -T + WT - 0.2, z)], 0.55, m,
               name="pipe")
        cyl_axis("y", (sx + 5, z), -T + WT - 0.1, 1.0, 0.35, mat("rosette", "#e5e7ea", rough=0.4), bevel=0.1,
                 name="ros")
    # Regler mit Anzeige an der rechten Wand, Kabel zum Heizstab
    C = W["ctrl"]
    rbox(C["x0"], C["y"], C["z0"], C["w"], C["d"], C["h"], mat("ctrl", "#f7f8fa", rough=0.3, coat=0.3), bevel=0.6,
         name="ctrl")
    rbox(C["x0"] + 0.9, C["y"] + C["d"] - 0.05, C["z0"] + C["h"] - 4.6, C["w"] - 1.8, 0.15, 3.4,
         mat("disp", "#11161c", rough=0.2), bevel=0.25, name="disp")
    rod = (cx + (W["r"] - 0.3) * math.cos(0.15), cy + (W["r"] - 0.3) * math.sin(0.15), W["z0"] + 2.2)
    cyl_axis("x", (rod[1], rod[2]), rod[0] - 0.5, 1.3, 1.6, mat("rodcap", "#8b95a1", rough=0.4, metal=0.5),
             bevel=0.2, name="rodcap")
    bezier([(C["x0"] + 2, C["y"] + C["d"] - 0.3, C["z0"]), (C["x0"] + 2, C["y"] + 6, 1.5),
            (rod[0] + 3.5, rod[1] + 1.5, 1.2), (rod[0] + 1.1, rod[1], rod[2])], 0.28, mat("wire", "#5b636e", rough=0.5),
           name="wire")
    save_anchors({"top": (cx, cy, W["z1"])})


# --------------------------------------------------------- Wärmepumpe

def scene_heatpump():
    room("garden")
    window_on_wall_a(2, 18, 11, 25)
    P = L["hp"]
    x0, x1, y0, y1, z0, z1 = P["x0"], P["x1"], P["y0"], P["y1"], P["z0"], P["z1"]
    pad = mat("pad", "#c7c9cc", rough=0.8)
    rbox(x0 - 2.5, -T + WT, 0, x1 - x0 + 9, y1 - (-T + WT) + 3.5, 0.45, pad, bevel=0.15, name="pad")
    feet = mat("feet", "#4b5563", rough=0.6)
    rbox(x0 + 2, y0 + 1, 0.4, 2.4, y1 - y0 - 2, z0 - 0.4, feet, bevel=0.3, name="foot")
    rbox(x1 - 4.4, y0 + 1, 0.4, 2.4, y1 - y0 - 2, z0 - 0.4, feet, bevel=0.3, name="foot2")
    unit = rbox(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, mat("unit", "#f3f5f7", rough=0.3, coat=0.35), bevel=1.2,
                name="unit")
    F = P["fan"]
    # Öffnung: Holdout-Scheibe knapp vor der Front (Lüfter dreht live darunter), Einfassung als Ring
    cyl_axis("y", (F["x"], F["z"]), y1 - 0.02, F["r"] + 0.3, 0.1, holdout(), bevel=0, verts=128, name="fanhole")
    shroud = mat("shroud", "#d9dee4", rough=0.35)
    tube([(F["x"] + (F["r"] + 0.55) * math.cos(t / 96 * 2 * math.pi), y1 + 0.15,
           F["z"] + (F["r"] + 0.55) * math.sin(t / 96 * 2 * math.pi)) for t in range(96)], 0.45, shroud, cyclic=True,
         name="shroud")
    # Gitter vor dem Lüfter
    grille = mat("grille", "#2b3038", rough=0.5, metal=0.3)
    gy = y1 + 0.55
    for rr in (2.2, 4.4, 6.6, F["r"] + 0.25):
        tube([(F["x"] + rr * math.cos(t / 48 * 2 * math.pi), gy, F["z"] + rr * math.sin(t / 48 * 2 * math.pi))
              for t in range(48)], 0.11, grille, cyclic=True, name="ring")
    for k in range(4):
        a = k * math.pi / 4
        tube([(F["x"] - F["r"] * math.cos(a), gy, F["z"] - F["r"] * math.sin(a)),
              (F["x"] + F["r"] * math.cos(a), gy, F["z"] + F["r"] * math.sin(a))], 0.11, grille, name="spoke")
    # Anzeige oben rechts auf der Front
    D = P["disp"]
    rbox(D["x0"], y1 - 0.1, D["z0"], D["x1"] - D["x0"], 0.25, D["z1"] - D["z0"], mat("disp", "#11161c", rough=0.2),
         bevel=0.25, name="disp")
    # Lamellen an der rechten Seite (Verdampfer)
    vent = mat("vent", "#cfd5dc", rough=0.5)
    for i in range(7):
        rbox(x1 - 0.1, y0 + 1.6, z0 + 3 + i * 2.2, 0.3, y1 - y0 - 3.2, 0.7, vent, bevel=0.1, name="vent")
    # Vor-/Rücklauf in die Hauswand
    hot, cold = mat("hot", "#d9534f", rough=0.45), mat("cold", "#3b82f6", rough=0.45)
    bezier(P["hot"], 0.75, hot, name="hot")
    bezier(P["cold"], 0.75, cold, name="cold")
    ros = mat("rosette", "#e5e7ea", rough=0.4)
    for pth in (P["hot"], P["cold"]):
        e = pth[-1] if pth is P["hot"] else pth[0]
        cyl_axis("y", (e[0], e[2]), -T + WT - 0.1, 1.3, 0.4, ros, bevel=0.1, name="ros")
    # Busch für den Maßstab
    leaf = mat("bush", "#4f8a45", rough=0.7)
    for (bx, by, r) in ((-20, 18, 3.6), (-17, 20.5, 3.0), (-21.5, 21.5, 2.8)):
        o = cyl_z(bx, by, 0, r, r * 1.6, leaf, bevel=r * 0.9, verts=32, name="bush")
    save_anchors({"fan": (F["x"], y1, F["z"])})


# ---------------------------------------------------------------- Klima

def scene_climate():
    room("living")
    window_on_wall_a(-4, 14, 10, 25)
    rbox(-8, -4, 0.02, 24, 18, 0.25, mat("rug", "#eef0f2", rough=0.95), bevel=0.2, name="rug")
    chair = mat("chair", "#5b6b7d", rough=0.7)
    rbox(5, 7, 0.3, 9, 9, 4.4, chair, bevel=1.0, name="seat")
    rbox(5, 7, 0.3, 2.6, 9, 10, chair, bevel=1.0, name="back")
    rbox(5, 7, 0.3, 9, 2.2, 6.8, chair, bevel=0.9, name="armL")
    rbox(5, 13.8, 0.3, 9, 2.2, 6.8, chair, bevel=0.9, name="armR")
    pot = mat("pot", "#e9e4dc", rough=0.5)
    leaf = mat("leaf", "#5f9b55", rough=0.6)
    cyl_z(-20, 20, 0, 2.8, 5, pot, bevel=0.4, name="pot")
    for i, (dx, dy, h) in enumerate(((0, 0, 9), (1.2, 0.8, 7), (-1, 1, 7.5), (0.6, -1.2, 6.5))):
        cyl_z(-20 + dx, 20 + dy, 5, 1.2, h, leaf, bevel=0.5, verts=24, name=f"leaf{i}")
    # Sideboard unter dem Klimagerät
    sb = mat("sideboard", "#d8cbb8", rough=0.5)
    rbox(-10, -T + WT, 0, 20, 5, 6.5, sb, bevel=0.3, name="sideboard")
    A = L["ac"]
    rbox(A["x0"], A["y0"], A["z0"], A["x1"] - A["x0"], A["y1"] - A["y0"], A["z1"] - A["z0"],
         mat("ac", "#fdfdfd", rough=0.2, coat=0.7), bevel=1.6, name="ac")
    rbox(A["x0"] + 1.5, A["y1"] - 0.05, A["z0"] + 0.7, A["x1"] - A["x0"] - 3, 0.25, 1.3,
         mat("acslot", "#39404a", rough=0.5), bevel=0.3, name="acslot")
    D = A["disp"]
    rbox(D["x0"], A["y1"] - 0.08, D["z0"], D["x1"] - D["x0"], 0.2, D["z1"] - D["z0"], mat("disp", "#11161c", rough=0.2),
         bevel=0.25, name="disp")
    rbox(A["x1"] - 3, -T + WT, 0, 0.8, 0.8, A["z0"], mat("pipe", "#e3e7ec", rough=0.5), bevel=0.3, name="duct")
    save_anchors({"slot": (0, A["y1"], A["z0"] + 1.3)})


# ------------------------------------------------------------- Speicher

def scene_battery():
    room("utility")
    B = L["bat"]
    x0, x1, y0, y1, z0, z1 = B["x0"], B["x1"], B["y0"], B["y1"], B["z0"], B["z1"]
    white = mat("bat", "#f3f5f8", rough=0.3, coat=0.4)
    dark = mat("batdark", "#20252c", rough=0.35)
    rbox(x0 + 1, y0 + 1, 0, x1 - x0 - 2, y1 - y0 - 2, z0 + 0.2, mat("batfoot", "#4b5563", rough=0.6), bevel=0.3,
         name="foot")
    rbox(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, white, bevel=1.1, name="cab")
    # Fugen der Module (nur Optik)
    seam = mat("batseam", "#d5dbe2", rough=0.4)
    for k in (1, 2, 3):
        z = z0 + (z1 - z0) * k / 4
        rbox(x0 + 0.4, y1 - 0.06, z - 0.08, x1 - x0 - 0.8, 0.1, 0.16, seam, bevel=0, name="modseam")
    # EINE Ladestands-Leiste: dunkler Rahmen, darin Holdout
    R = B["bar"]
    rbox(R["x0"] - 0.6, y1 - 0.08, R["z0"] - 0.6, R["x1"] - R["x0"] + 1.2, 0.2, R["z1"] - R["z0"] + 1.2, dark,
         bevel=0.4, name="barframe")
    rbox(R["x0"], y1 + 0.05, R["z0"], R["x1"] - R["x0"], 0.12, R["z1"] - R["z0"], holdout(), bevel=0.0, name="bar")
    # Logo-Feld rechts
    rbox(x1 - 6, y1 - 0.05, z1 - 5, 4, 0.12, 1.0, mat("logo", "#9aa4ae", rough=0.4), bevel=0.2, name="logo")
    # Wechselrichter an der rechten Wand
    I = B["inv"]
    rbox(I["x0"], I["y0"], I["z0"], I["x1"] - I["x0"], I["d"], I["z1"] - I["z0"], white, bevel=0.8, name="inv")
    rbox(I["x0"] + 1.5, I["y0"] + I["d"] - 0.05, I["z1"] - 4.2, I["x1"] - I["x0"] - 3, 0.15, 2.4,
         mat("disp", "#11161c", rough=0.2), bevel=0.25, name="invdisp")
    for i in range(3):
        rbox(I["x0"] + 2 + i * 2.2, I["y0"] + I["d"] - 0.05, I["z0"] + 1.5, 1.4, 0.12, 2.6,
             mat("invvent", "#d5dbe2", rough=0.4), bevel=0.2, name="invvent")
    bezier(B["cable"], 0.5, mat("cable", "#22262c", rough=0.55), name="cable")
    save_anchors({"bar0": (R["x0"], y1, R["z0"])})


def main():
    reset()
    if SCENE.startswith("car_"):
        scene_car(SCENE[4:])
    elif SCENE == "water":
        scene_water()
    elif SCENE == "heatpump":
        scene_heatpump()
    elif SCENE == "climate":
        scene_climate()
    elif SCENE == "battery":
        scene_battery()
    else:
        raise SystemExit(f"unbekannte Szene {SCENE}")
    render()


main()
