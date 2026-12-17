"""Gerätebilder für MinePower in Blender rendern (seit 3.6).

    blender -b --factory-startup -P scenes.py -- <szene> <ausgabe.png> [--samples N] [--size 1440]

Szenen: car_on, car_sleep, car_empty, water, heatpump, climate, battery

Alle Szenen nutzen dieselbe isometrische Projektion wie die SVG-Bilder im
Frontend (FlowArt/SceneArt): Ein Punkt (x, y, z) landet im viewBox 120 × 100
bei (60 + (x − y)·0.866, 58 + (x + y)·0.5 − z). Dadurch passen die live
gezeichneten Ebenen (Füllstand, Temperatur, Strom im Kabel, Ventilator)
genau auf das Rendering. Modelliert wird in diesen Koordinaten; Blender
bekommt (y, x, z), weil die SVG-Projektion gespiegelt ist.

Alles wird aus Grundkörpern im Skript erzeugt – keine fremden Modelle, keine
Lizenzfragen. Ausgabe: PNG mit transparentem Hintergrund.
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
GPU = "--cpu" not in ARGS


def V(x, y, z):
    """MinePower-Koordinaten → Blender."""
    return Vector((y, x, z))


def hexcol(h: str, a: float = 1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    # sRGB → linear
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

    # Kamera: isometrisch, Blick aus (1, 1, 1)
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

    # Licht: weicher Himmel + Sonne von links oben vorn (wie im SVG)
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = hexcol("#eef2f7")
    bg.inputs[1].default_value = 0.85
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 3.2
    sun_d.angle = math.radians(14)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    d = V(-0.35, 0.75, 1.0).normalized()
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    fill_d = bpy.data.lights.new("fill", "AREA")
    fill_d.energy = 9000
    fill_d.size = 120
    fill = bpy.data.objects.new("fill", fill_d)
    sc.collection.objects.link(fill)
    fill.location = V(90, -40, 70)
    fill.rotation_euler = (V(90, -40, 70) * -1).normalized().to_track_quat("-Z", "Y").to_euler()


MATS: dict[str, bpy.types.Material] = {}


def mat(name: str, color: str, rough=0.5, metal=0.0, coat=0.0, emit: str | None = None, emit_strength=0.0,
        transmission=0.0, alpha=1.0) -> bpy.types.Material:
    key = name
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hexcol(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    if emit:
        b.inputs["Emission Color"].default_value = hexcol(emit)
        b.inputs["Emission Strength"].default_value = emit_strength
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    MATS[key] = m
    return m


def obj_from_bm(bm, name, mats, smooth=True):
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


def rbox(x, y, z, dx, dy, dz, m, bevel=0.6, segs=4, name="box"):
    """Quader mit runden Kanten, in MinePower-Koordinaten."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x + 0.5, v.co.y + 0.5, v.co.z + 0.5))
        # x/y tauschen (siehe V)
        v.co = Vector((y + v.co.y * dy, x + v.co.x * dx, z + v.co.z * dz))
    o = obj_from_bm(bm, name, [m], smooth=False)
    if bevel > 0:
        add_mod(o, "BEVEL", width=min(bevel, dx / 2.05, dy / 2.05, dz / 2.05), segments=segs, limit_method="NONE")
        for p in o.data.polygons:
            p.use_smooth = True
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def cyl_z(cx, cy, z0, r, h, m, bevel=0.5, verts=96, name="cyl"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r, depth=h)
    for v in bm.verts:
        v.co = Vector((cy + v.co.x, cx + v.co.y, z0 + h / 2 + v.co.z))
    o = obj_from_bm(bm, name, [m], smooth=True)
    if bevel:
        add_mod(o, "BEVEL", width=bevel, segments=5, limit_method="ANGLE")
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def cyl_y(cx, y0, cz, r, w, m, bevel=0.3, verts=64, name="cyly"):
    """Zylinder mit Achse entlang MinePower-y (von y0 bis y0+w)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r, depth=w)
    # create_cone: Achse z → auf Blender-X (= MinePower-y) drehen
    for v in bm.verts:
        x, y, z = v.co
        v.co = Vector((y0 + w / 2 + z, cx + x, cz + y))
    o = obj_from_bm(bm, name, [m], smooth=True)
    if bevel:
        add_mod(o, "BEVEL", width=bevel, segments=4, limit_method="ANGLE")
        add_mod(o, "WEIGHTED_NORMAL", keep_sharp=True)
    return o


def curve(points, r, m, name="curve", res=24):
    """Kabel/Rohr als Bézier (Punkte in MinePower-Koordinaten: Start, c1, c2, Ende)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 6
    cu.resolution_u = res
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


TILE = {"green": ("#a3cf3c", "#4f86c6")}


def tile(t=28, d=7):
    """Bodenkachel mit Farbverlauf grün → blau (wie im SVG)."""
    m = bpy.data.materials.new("tile")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.55
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    math1 = nt.nodes.new("ShaderNodeMath")
    math1.operation = "SUBTRACT"
    scale = nt.nodes.new("ShaderNodeMath")
    scale.operation = "MULTIPLY_ADD"
    scale.inputs[1].default_value = 1 / (4 * t)
    scale.inputs[2].default_value = 0.5
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = hexcol("#a3cf3c")
    ramp.color_ramp.elements[1].position = 0.9
    ramp.color_ramp.elements[1].color = hexcol("#4f86c6")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    # Bildschirm links → rechts = MinePower (x − y) = Blender (Y − X)
    nt.links.new(sep.outputs["Y"], math1.inputs[0])
    nt.links.new(sep.outputs["X"], math1.inputs[1])
    nt.links.new(math1.outputs[0], scale.inputs[0])
    nt.links.new(scale.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    o = rbox(-t, -t, -d, 2 * t, 2 * t, d, m, bevel=0.5, name="tile")
    return o


def save_anchors(extra: dict):
    """Kontrolle: Projektion eines Punkts nach viewBox-Koordinaten."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    out = {}
    for k, p in extra.items():
        co = world_to_camera_view(sc, sc.camera, V(*p))
        out[k] = [round(co.x * 120, 2), round((1 - co.y) * 100, 2)]
    print("ANCHORS", json.dumps(out))


def render():
    bpy.context.scene.render.filepath = OUT
    bpy.ops.render.render(write_still=True)


# ------------------------------------------------------------------- Auto

SECS = [
    (-22.6, 3.6, 8.8, 8.8, 7.9, 6.0),
    (-21.9, 2.7, 10.5, 10.7, 8.8, 6.3),
    (-20.2, 2.4, 11.1, 11.6, 9.1, 6.5),
    (-15.2, 2.4, 11.4, 16.9, 9.2, 6.7),
    (-9.0, 2.4, 11.5, 17.8, 9.25, 6.9),
    (-1.0, 2.4, 11.4, 17.9, 9.25, 6.9),
    (4.2, 2.4, 11.2, 16.9, 9.2, 6.8),
    (11.2, 2.4, 10.4, 10.7, 9.1, 7.1),
    (17.6, 2.4, 9.4, 9.5, 8.9, 7.1),
    (21.2, 2.7, 8.1, 8.1, 8.4, 6.8),
    (22.8, 3.7, 6.8, 6.8, 7.4, 6.0),
]


def ring(s):
    x, zb, belt, roof, w, wg = s
    roof = max(roof, belt + 0.4)
    zr5 = max(roof - 0.6, belt + 0.25)
    half = lambda sg: [
        (x, sg * w * 0.93, zb), (x, sg * w, zb + 1.7), (x, sg * w, belt - 1.3), (x, sg * w * 0.975, belt),
        (x, sg * (w - 0.95), belt + 0.15), (x, sg * wg, zr5), (x, sg * wg * 0.82, roof),
    ]
    return half(-1) + list(reversed(half(1)))


def car(lights_on: bool):
    paint = mat("paint", "#eef1f5", rough=0.28, coat=0.8)
    glass = mat("glass", "#161d26", rough=0.04, coat=1.0)
    trim = mat("trim", "#2b3038", rough=0.6)
    under = mat("under", "#15181c", rough=0.9)
    bm = bmesh.new()
    rings = []
    for s in SECS:
        rings.append([bm.verts.new(V(*p)) for p in ring(s)])
    n = len(rings[0])
    for i in range(len(SECS) - 1):
        a, b = SECS[i], SECS[i + 1]
        gh = (a[3] - a[2] > 1.5) or (b[3] - b[2] > 1.5)
        steep = gh and abs(b[3] - a[3]) / (b[0] - a[0]) > 0.3
        for k in range(n):
            k2 = (k + 1) % n
            f = bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
            if k == n - 1:
                f.material_index = 3
            elif k in (0, n - 2):
                f.material_index = 2
            elif k in (4, 5, 6, 7, 8) and gh:
                # Glashaus komplett dunkel (Panoramadach) – ruhiger als Streifen
                f.material_index = 1
            else:
                f.material_index = 0
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    body = obj_from_bm(bm, "body", [paint, glass, trim, under], smooth=True)
    add_mod(body, "SUBSURF", levels=1, render_levels=2)
    # Radläufe ausschneiden
    for wx in (-13.0, 13.4):
        cutter = cyl_y(wx, -12, 4.25, 5.1, 24, trim, bevel=0, verts=64, name="cut")
        cutter.hide_render = True
        cutter.display_type = "WIRE"
        bo = add_mod(body, "BOOLEAN", operation="DIFFERENCE", solver="EXACT")
        bo.object = cutter
        # Radhaus innen dunkel
        cyl_y(wx, -8.6, 4.25, 5.0, 17.2, under, bevel=0, name="arch")
    # Räder
    tire = mat("tire", "#1d1f23", rough=0.85)
    rim = mat("rim", "#d5dae0", rough=0.3, metal=0.0, coat=0.6)
    rim_dark = mat("rimdark", "#4b525b", rough=0.4, metal=0.6)
    for wx in (-13.0, 13.4):
        for side in (1, -1):
            y0 = 9.0 - 2.5 if side == 1 else -9.0
            t = cyl_y(wx, y0, 4.25, 4.25, 2.5, tire, bevel=0.9, name="tire")
            if side == 1:
                cyl_y(wx, y0 + 2.45, 4.25, 3.0, 0.18, rim_dark, bevel=0.05, name="rimbase")
                cyl_y(wx, y0 + 2.5, 4.25, 2.95, 0.12, rim, bevel=0.15, name="rimface")
                for k in range(5):
                    a = k / 5 * 2 * math.pi + 0.3
                    cyl_y(wx + math.cos(a) * 1.85, y0 + 2.58, 4.25 + math.sin(a) * 1.85, 0.62, 0.06, rim_dark,
                                 bevel=0, verts=24, name="hole")
                cyl_y(wx, y0 + 2.6, 4.25, 0.7, 0.1, rim_dark, bevel=0.05, name="cap")
    # Spiegel
    rbox(8.4, 8.1, 10.6, 2.2, 1.9, 1.4, paint, bevel=0.5, name="mirror")
    rbox(8.4, -10.0, 10.6, 2.2, 1.9, 1.4, paint, bevel=0.5, name="mirror2")
    # Lichter
    lamp = mat("lamp_on" if lights_on else "lamp_off", "#f4f8ff" if lights_on else "#aab3bd", rough=0.2,
               emit="#eef5ff" if lights_on else None, emit_strength=6.0 if lights_on else 0)
    rear = mat("rear_on" if lights_on else "rear_off", "#e5484d" if lights_on else "#8f3438", rough=0.3,
               emit="#ff3b3b" if lights_on else None, emit_strength=3.0 if lights_on else 0)
    # Lichtband über die ganze Front, knapp vor der (geglätteten) Haube
    # dunkles Gehäuse, darin ein schmaler Lichtstreifen (weiß auf weiß wäre unsichtbar)
    rbox(20.4, -6.8, 5.7, 2.2, 13.6, 1.25, mat("lamphouse", "#1b2027", rough=0.15, coat=1.0), bevel=0.45, name="lamphouse")
    rbox(20.75, -6.2, 6.15, 2.0, 12.4, 0.32, lamp, bevel=0.12, name="head")
    rbox(20.9, -5.0, 3.6, 1.7, 10.0, 1.3, mat("grille", "#2a2f36", rough=0.5), bevel=0.4, name="grille")
    rbox(-23.0, -7.6, 8.3, 0.9, 15.2, 0.55, rear, bevel=0.2, name="tail")
    # Schweller-Leiste für den Ladestand (dunkel, Füllung kommt live)
    rbox(-8.4, 8.55, 3.95, 17.0, 0.45, 1.15, mat("slot", "#23272d", rough=0.5), bevel=0.15, name="slot")
    # Ladedose hinten links
    rbox(-20.4, 8.3, 8.3, 1.6, 0.45, 1.3, mat("port", "#3a4048", rough=0.4), bevel=0.2, name="port")


def wallbox():
    post = mat("post", "#9aa3ad", rough=0.4, metal=0.6)
    white = mat("wbwhite", "#f4f6f8", rough=0.35, coat=0.3)
    dark = mat("wbdark", "#1c2026", rough=0.3)
    rbox(-27.4, 11.2, 0, 1.6, 1.6, 21, post, bevel=0.3, name="post")
    rbox(-26.2, 10.2, 11, 2.2, 5.2, 7.6, white, bevel=0.7, name="wb")
    rbox(-24.05, 11.0, 15.4, 0.2, 3.6, 1.6, dark, bevel=0.1, name="wbdisp")


def parking():
    m = mat("line", "#ffffff", rough=0.6)
    for x in (-25.5, 25.5):
        rbox(x - 0.6, -13, 0, 1.2, 26, 0.12, m, bevel=0, name="line")


def scene_car(variant: str):
    tile()
    parking()
    wallbox()
    if variant != "empty":
        car(lights_on=variant == "on")
        cable_m = mat("cable", "#202328", rough=0.6)
        port = (-19.6, 9.25, 8.95)
        curve([(-24.3, 12.8, 11.2), (-23.4, 13.8, 1), (-20.2, 12.4, 0.6), port], 0.45, cable_m, name="cable")
    save_anchors({"origin": (0, 0, 0), "port": (-19.6, 9.25, 8.95), "slot0": (-8.4, 9.4, 3.85)})


# --------------------------------------------------------------- Speicher

def tank_frame(cx, cy, r, z0, z1, m, a0=math.pi / 4 - 0.62, a1=math.pi / 4 + 0.62):
    """Rahmen um das Sichtfenster (Rohr entlang der Kante)."""
    pts = []
    n = 24
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append(V(cx + (r + 0.15) * math.cos(a), cy + (r + 0.15) * math.sin(a), z1))
    for i in range(n, -1, -1):
        a = a0 + (a1 - a0) * i / n
        pts.append(V(cx + (r + 0.15) * math.cos(a), cy + (r + 0.15) * math.sin(a), z0))
    cu = bpy.data.curves.new("frame", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.45
    cu.bevel_resolution = 4
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, co in zip(sp.points, pts):
        p.co = (*co, 1)
    sp.use_cyclic_u = True
    o = bpy.data.objects.new("frame", cu)
    o.data.materials.append(m)
    bpy.context.scene.collection.objects.link(o)
    # dunkle Fensterfläche (wird live überzeichnet)
    bm = bmesh.new()
    vs = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        vs.append((bm.verts.new(V(cx + (r + 0.02) * math.cos(a), cy + (r + 0.02) * math.sin(a), z0)),
                   bm.verts.new(V(cx + (r + 0.02) * math.cos(a), cy + (r + 0.02) * math.sin(a), z1))))
    for i in range(n):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    obj_from_bm(bm, "window", [mat("win", "#2a313a", rough=0.1)], smooth=True)


def scene_water():
    tile()
    steel = mat("tankwhite", "#f3f5f8", rough=0.32, coat=0.4)
    grey = mat("plinth", "#9aa3ad", rough=0.5)
    rbox(-14, -14, 0, 24, 24, 3, grey, bevel=0.6, name="plinth")
    cyl_z(-2, -2, 3, 12, 40, steel, bevel=1.6, name="tank")
    cyl_z(-2, -2, 43, 12 * 0.62, 1.6, mat("dome", "#e3e8ed", rough=0.35), bevel=0.5, name="dome")
    tank_frame(-2, -2, 12, 8, 38, mat("frame", "#aeb6c0", rough=0.3, metal=0.5))
    rbox(12, -4, 3, 6, 9, 13, mat("ctrl", "#f6f7f9", rough=0.35, coat=0.3), bevel=0.9, name="ctrl")
    rbox(17.95, -3.4, 9.4, 0.2, 7, 5.4, mat("disp", "#161a20", rough=0.2), bevel=0.25, name="disp")
    curve([(14, 5, 3.5), (12, 8, 1), (8, 8, 2), (6.2, 6.5, 8)], 0.25, mat("wire", "#6b7280", rough=0.5), name="wire")
    save_anchors({"origin": (0, 0, 0), "top": (-2, -2, 43)})


def scene_heatpump():
    tile()
    steel = mat("tankwhite", "#f3f5f8", rough=0.32, coat=0.4)
    grey = mat("plinth", "#9aa3ad", rough=0.5)
    rbox(-26, -11, 0, 15, 15, 2, grey, bevel=0.5, name="plinth")
    cyl_z(-18.5, -3.5, 2, 7, 36, steel, bevel=1.2, name="tank")
    cyl_z(-18.5, -3.5, 38, 4.2, 1.1, mat("dome", "#e3e8ed", rough=0.35), bevel=0.4, name="dome")
    tank_frame(-18.5, -3.5, 7, 8, 33, mat("frame", "#aeb6c0", rough=0.3, metal=0.5))
    ux, uy, uz, ud, uw, uh = -2, 5, 3, 25, 11, 20
    feet = mat("feet", "#4b5563", rough=0.6)
    rbox(ux + 2, uy + 1, 0, 2.4, uw - 2, uz, feet, bevel=0.3, name="foot")
    rbox(ux + ud - 4.4, uy + 1, 0, 2.4, uw - 2, uz, feet, bevel=0.3, name="foot2")
    unit = rbox(ux, uy, uz, ud, uw, uh, mat("unit", "#f2f4f7", rough=0.35, coat=0.3), bevel=1.2, name="unit")
    # Ventilatoröffnung
    cut = cyl_y(ux + 9.5, uy + uw - 1.2, uz + uh / 2, 8.6, 3, feet, bevel=0, verts=96, name="fancut")
    cut.hide_render = True
    b = add_mod(unit, "BOOLEAN", operation="DIFFERENCE", solver="EXACT")
    b.object = cut
    unit.modifiers.move(len(unit.modifiers) - 1, 0)
    cyl_y(ux + 9.5, uy + uw - 1.4, uz + uh / 2, 8.7, 0.3, mat("fanbg", "#1c2026", rough=0.6), bevel=0, name="fanbg")
    # Lamellen rechts
    vent = mat("vent", "#c9d0d8", rough=0.5)
    for i in range(5):
        rbox(ux + ud - 0.05, uy + 1.6, uz + uh - 8 - i * 2.2 - 0.3, 0.25, uw - 3.2, 0.6, vent, bevel=0.1, name="vent")
    rbox(ux + ud - 6.5, uy + uw - 0.05, uz + uh - 3 - 2.4, 4.6, 0.2, 2.4, mat("disp", "#161a20", rough=0.2), bevel=0.2, name="disp")
    hot, cold = mat("hot", "#e5484d", rough=0.35), mat("cold", "#3b82f6", rough=0.35)
    curve([(ux, uy + 5, uz + 12), (ux - 3, uy + 4, uz + 12), (-10, 1, 16), (-12.2, 0, 16)], 0.75, hot, name="hot")
    curve([(-12.2, 0, 6), (-10, 1, 6), (ux - 3, uy + 4, uz + 4), (ux, uy + 5, uz + 4)], 0.75, cold, name="cold")
    save_anchors({"origin": (0, 0, 0), "fan": (ux + 9.5, uy + uw, uz + uh / 2)})


def scene_climate():
    T, H = 27, 31
    wall_a = mat("wallA", "#cfd6de", rough=0.85)
    wall_b = mat("wallB", "#dde2e8", rough=0.85)
    floor = mat("floor", "#c89f6e", rough=0.45)
    tile()
    rbox(-T, -T, 0, 2 * T, 2 * T, 0.4, floor, bevel=0.2, name="floor")
    # Teppich, damit der Raum nicht leer wirkt
    rbox(-8, -6, 0.4, 24, 18, 0.3, mat("rug", "#eef0f2", rough=0.95), bevel=0.25, name="rug")
    # Sessel, damit man die Größe des Raums einschätzen kann
    chair = mat("chair", "#5b6b7d", rough=0.7)
    rbox(4, 6, 0.7, 9, 9, 4.2, chair, bevel=1.0, name="seat")
    rbox(4, 6, 0.7, 2.6, 9, 9.5, chair, bevel=1.0, name="back")
    rbox(4, 6, 0.7, 9, 2.2, 6.5, chair, bevel=0.9, name="armL")
    rbox(4, 12.8, 0.7, 9, 2.2, 6.5, chair, bevel=0.9, name="armR")
    pot = mat("pot", "#e9e4dc", rough=0.5)
    leaf = mat("leaf", "#5f9b55", rough=0.6)
    cyl_z(-20, 18, 0.4, 2.8, 5, pot, bevel=0.4, name="pot")
    for i, (dx, dy, h) in enumerate(((0, 0, 9), (1.2, 0.8, 7), (-1, 1, 7.5), (0.6, -1.2, 6.5))):
        cyl_z(-20 + dx, 18 + dy, 5, 1.2, h, leaf, bevel=0.5, verts=24, name=f"leaf{i}")
    plank = mat("plank", "#d6c19b", rough=0.6)
    for y in (-15, -3, 9, 21):
        rbox(-T, y - 0.08, 0, 2 * T, 0.16, 0.03, plank, bevel=0, name="plank")
    rbox(-T - 1.5, -T, 0, 1.5, 2 * T, H, wall_a, bevel=0.2, name="wallA")
    rbox(-T, -T - 1.5, 0, 2 * T, 1.5, H, wall_b, bevel=0.2, name="wallB")
    # Fenster in der linken Wand
    frame = mat("winframe", "#ffffff", rough=0.4)
    glass = mat("winglass", "#bcd8ee", rough=0.05)
    rbox(-T + 0.0, -2, 10, 0.4, 18, 15, frame, bevel=0.2, name="winframe")
    rbox(-T + 0.2, -1.2, 10.8, 0.35, 16.4, 13.4, glass, bevel=0.05, name="winglass")
    rbox(-T + 0.2, 6.75, 10.8, 0.5, 0.5, 13.4, frame, bevel=0.1, name="winbar")
    u = dict(x0=-13, x1=13, y0=-T, y1=-T + 6, z0=19, z1=26.5)
    rbox(u["x0"], u["y0"], u["z0"], u["x1"] - u["x0"], u["y1"] - u["y0"], u["z1"] - u["z0"],
         mat("ac", "#fdfdfd", rough=0.22, coat=0.6), bevel=1.6, name="ac")
    rbox(u["x0"] + 1.5, u["y1"] - 0.05, u["z0"] + 0.9, u["x1"] - u["x0"] - 3, 0.2, 1.3, mat("acslot", "#39404a", rough=0.5),
         bevel=0.3, name="acslot")
    rbox(u["x1"] - 2.6, -T + 0.2, 0, 0.8, 0.8, u["z0"], mat("pipe", "#d7dde4", rough=0.5), bevel=0.3, name="pipe")
    save_anchors({"origin": (0, 0, 0)})


def scene_battery():
    tile()
    x0, y0, w, d, base, mh, mods = -9, -7, 18, 11, 3, 6.6, 4
    white = mat("bat", "#f2f4f7", rough=0.33, coat=0.3)
    top = mat("battop", "#e1e6eb", rough=0.35, coat=0.3)
    dark = mat("batslot", "#22272e", rough=0.4)
    rbox(x0 + 1, y0 + 1, 0, w - 2, d - 2, base, mat("batfoot", "#4b5563", rough=0.6), bevel=0.3, name="foot")
    for i in range(mods):
        rbox(x0, y0, base + i * mh + 0.15, w, d, mh - 0.3, white, bevel=0.9, name="mod")
        za = base + i * mh + 1.4
        rbox(x0 + 3, y0 + d - 0.05, za, w - 6, 0.2, mh - 3, dark, bevel=0.25, name="slot")
    rbox(x0, y0, base + mods * mh + 0.15, w, d, 4.2, top, bevel=0.9, name="top")
    cable_m = mat("cable", "#2b3038", rough=0.6)
    curve([(x0 + w, y0 + d / 2, base + 4), (x0 + w + 6, y0 + d / 2, 1), (18, -6, 0.4), (28, -10, 0.4)], 0.6, cable_m, name="cable")
    save_anchors({"origin": (0, 0, 0)})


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
