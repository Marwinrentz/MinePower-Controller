"""Gerätebilder für MinePower in Blender rendern (seit 3.6, überarbeitet in 3.7).

    blender -b --factory-startup -P scenes.py -- <szene> <ausgabe.png> --layout layout.json [--samples N] [--size 1440]

Szenen: car_on, car_sleep, car_empty, water, heatpump, climate, battery

Einheitlich: Jedes Gerät steht auf derselben blau-grünen Platte, gleiche
Kamera, gleiches Licht. Das Auto steht in einer offenen Garage auf der Platte.

Projektion wie im Frontend (SceneArt): (x, y, z) -> viewBox 120 x 100 bei
(60 + (x - y)*0.866, 58 + (x + y)*0.5 - z). Blender bekommt (y, x, z).

Live-Ebenen: Flächen, hinter denen etwas Lebendiges passiert (Sichtfenster
im Speicher, Ladestandsleisten, Lüfteröffnung), bekommen einen Holdout-Shader
und sind im PNG durchsichtig. Das Frontend zeichnet den Inhalt UNTER das
Bild - Rahmen, Gitter und Verdeckung stammen aus dem Rendering und passen
immer. Maße kommen aus layout.json (gemeinsam mit dem Frontend). Alles aus
Grundkörpern im Skript, keine fremden Modelle.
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
T = L["T"]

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
    bg.inputs[1].default_value = 0.42
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 3.2
    sun_d.angle = math.radians(10)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    # Sonne von vorn links oben: Schatten fallen nach hinten rechts auf Boden und Wand
    d = Vector((1.0, 0.35, 1.3)).normalized()  # Blender (y, x, z) – Richtung ZUR Sonne
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    fill_d = bpy.data.lights.new("fill", "AREA")
    fill_d.energy = 3500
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




# ---------------------------------------------------------------- Platte

def plate_mat():
    """Bodenplatte: Verlauf grün → blau (Markenzeichen, wie im Energiefluss)."""
    if "plate" in MATS:
        return MATS["plate"]
    m = bpy.data.materials.new("plate")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.5
    b.inputs["Coat Weight"].default_value = 0.25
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
    MATS["plate"] = m
    return m


def plate():
    rbox(-T, -T, -7, 2 * T, 2 * T, 7, plate_mat(), bevel=0.6, name="plate")


# ------------------------------------------------------------- Profilkörper

def profile_body(poly, y0, y1, m, bevel=1.2, segs=6, taper=None, name="prof"):
    """Körper aus einem Seitenprofil (Punkte (x, z)), entlang y von y0 bis y1 extrudiert.
    taper(z) → Faktor für die Breite (Dacheinzug)."""
    bm = bmesh.new()
    a = [bm.verts.new(V(x, y0, z)) for x, z in poly]
    b = [bm.verts.new(V(x, y1, z)) for x, z in poly]
    n = len(poly)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))
    if taper:
        yc = (y0 + y1) / 2
        for v in bm.verts:
            # Blender: X = MinePower-y
            f = taper(v.co.z)
            v.co.x = yc + OFF[1] + (v.co.x - yc - OFF[1]) * f
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method="BEAUTY",
                          ngon_method="EAR_CLIP")
    o = obj_from_bm(bm, name, [m], smooth=False)
    add_mod(o, "BEVEL", width=bevel, segments=segs, limit_method="ANGLE", angle_limit=math.radians(25),
            harden_normals=True)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def arc(cx, cz, r, a0, a1, n=18):
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n), cz + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


# ------------------------------------------------------------------- Auto
#
# Vorbild ist das Auto aus der Übersicht (FlowArt): kompakter Wagen mit
# flachem Unterbau, Glaskabine mit weißem Dach und weißen Säulen, schräger
# Frontscheibe, gelben Scheinwerfern, Ladedose vorn rechts und Ladestand als
# Leiste auf dem Dach. Hier als echte Körper mit runden Kanten.

def car(lights_on: bool, roof_slot: bool = True):
    C = L["car"]
    OFF[:] = [C["o"][0], C["o"][1], 0]
    w, R, AR = C["w"], C["wheelR"], C["archR"]
    az = R
    rx, fx = C["wheels"]
    paint = mat("paint", "#f6f7f9", rough=0.2, coat=1.0)
    paint_r = mat("paint_r", "#f6f7f9", rough=0.2, coat=1.0)
    glass = mat("glass", "#2c3542", rough=0.05, coat=1.0)
    dark = mat("trim", "#1d2229", rough=0.45)
    zb = 2.6
    # Unterbau: runder Quader, Radläufe per Boolean, gewichtete Normalen -> glatte, ebene Flanken
    body = rbox(-21.4, -w, zb, 42.8, 2 * w, 11.4 - zb, paint, bevel=2.4, segs=8, name="body")
    for mo in list(body.modifiers):
        if mo.type == "WEIGHTED_NORMAL":
            body.modifiers.remove(mo)
    for wx in (rx, fx):
        cut = cyl_axis("y", (wx, az), -w - 2, AR, 2 * w + 4, dark, bevel=0, verts=96, name="archcut")
        cut.hide_render = True
        cut.display_type = "WIRE"
        bo = add_mod(body, "BOOLEAN", operation="DIFFERENCE", solver="EXACT")
        bo.object = cut
    add_mod(body, "WEIGHTED_NORMAL", keep_sharp=True, weight=100, mode="FACE_AREA")
    # dunkle Schwellerleiste und Stoßfänger unten rundum
    for sy in (w - 0.25, -w - 0.25):
        rbox(rx + AR + 0.3, sy, zb + 0.1, fx - rx - 2 * AR - 0.6, 0.5, 1.4, dark, bevel=0.4, name="sill")
        rbox(fx + AR + 0.3, sy, zb + 0.1, 21.0 - fx - AR - 0.6, 0.5, 1.4, dark, bevel=0.4, name="bumpF")
        rbox(-21.0 + 0.3, sy, zb + 0.1, rx - AR + 21.0 - 0.6, 0.5, 1.4, dark, bevel=0.4, name="bumpR")
    # Kabine: Glas rundum, schräge Frontscheibe
    cab = [(10.6, 11.0), (3.4, 18.0), (-13.4, 18.0), (-14.6, 11.0)]
    profile_body(cab, -w + 1.0, w - 1.0, glass, bevel=0.9, segs=6, taper=lambda z: 1 - 0.07 * max(0, (z - 11) / 7),
                 name="cabin")
    # Weißes Dach, etwas überstehend
    roof = [(3.9, 17.7), (3.2, 18.7), (-13.6, 18.7), (-14.0, 17.7)]
    profile_body(roof, -w + 1.2, w - 1.2, paint, bevel=0.45, segs=5, name="roof")
    # Säulen (weiß): C hinten, B Mitte, A entlang der Scheibenkante
    for sg in (1, -1):
        yo = (w - 1.0 - 0.45) if sg > 0 else (-w + 1.0 - 0.05)
        rbox(-14.4, yo - 0.05 * sg, 11.0, 2.3, 0.6, 7.2, paint, bevel=0.25, name="cpillar")
        rbox(-5.0, yo - 0.05 * sg, 11.0, 1.4, 0.6, 7.2, paint, bevel=0.25, name="bpillar")
        ya = (w - 1.15) if sg > 0 else (-w + 1.15)
        tube([(10.4, ya, 11.1), (3.5, ya, 17.9)], 0.42, paint, name="apillar")
    # Räder
    tire = mat("tire", "#1d2025", rough=0.8)
    rim = mat("rim", "#c3c9d1", rough=0.22, metal=0.8)
    rim_d = mat("rimdark", "#5a636e", rough=0.4, metal=0.4)
    for wx in (rx, fx):
        for side in (1, -1):
            width = 2.6
            y0 = w - 0.15 - width if side == 1 else -w + 0.15
            cyl_axis("y", (wx, az), y0, R, width, tire, bevel=0.9, verts=96, name="tire")
            if side == 1:
                face = y0 + width
                cyl_axis("y", (wx, az), face - 0.12, R * 0.62, 0.2, rim, bevel=0.12, name="rim")
                cyl_axis("y", (wx, az), face - 0.02, R * 0.22, 0.14, rim_d, bevel=0.05, name="hub")
                for k in range(5):
                    a = k / 5 * 2 * math.pi + 0.3
                    cyl_axis("y", (wx + math.cos(a) * R * 0.4, az + math.sin(a) * R * 0.4), face, R * 0.1, 0.1,
                             rim_d, bevel=0, verts=20, name="bolt")
        cyl_axis("y", (wx, az), -w + 0.4, AR - 0.1, 2 * w - 0.8, mat("arch", "#121418", rough=0.9), bevel=0,
                 name="archliner")
    # Front (Ebene x = 21): gelbe Scheinwerfer, Kühlergrill, Ladedose rechts
    lamp = mat("lamp_on" if lights_on else "lamp_off", "#f3cf5a" if lights_on else "#e3d6a6", rough=0.15,
               emit="#ffcf3a" if lights_on else None, emit_strength=0.7 if lights_on else 0)
    for ys in (-6.2, 2.4):
        rbox(21.15, ys - 0.25, 7.7, 0.5, 4.3, 2.0, dark, bevel=0.35, name="headhouse")
        rbox(21.35, ys, 7.95, 0.45, 3.8, 1.5, lamp, bevel=0.3, name="head")
    rbox(21.1, -2.4, 4.6, 0.5, 4.0, 1.6, dark, bevel=0.35, name="grille")
    rbox(20.8, -8.0, 2.8, 0.9, 16.0, 1.0, dark, bevel=0.35, name="bumper")
    px, py, pz = C["port"]
    rbox(px - 0.5, py - 1.0, pz - 0.8, 0.6, 2.0, 1.6, mat("port", "#4b5563", rough=0.35), bevel=0.3, name="port")
    # Seite: Türfugen, Griffe, Spiegel, Rückleuchte
    seam = mat("seam", "#b5bdc7", rough=0.5)
    for sx in (-4.4, 6.0):
        rbox(sx - 0.06, w - 0.02, 4.0, 0.12, 0.1, 7.0, seam, bevel=0, name="seam")
    for hx in (-12.0, -1.2):
        rbox(hx, w - 0.1, 9.2, 2.4, 0.3, 0.45, seam, bevel=0.12, name="handle")
    for sg in (1, -1):
        y0m = w - 0.6 if sg > 0 else -w - 1.6
        rbox(6.6, y0m, 11.0, 2.0, 2.2, 1.6, paint, bevel=0.55, name="mirror")
    rear = mat("rear_on" if lights_on else "rear_off", "#e5484d" if lights_on else "#9b3a3e", rough=0.25,
               emit="#ff3b3b" if lights_on else None, emit_strength=0.8 if lights_on else 0)
    rbox(-19.8, w - 0.15, 8.6, 2.8, 0.35, 1.4, rear, bevel=0.3, name="tailL")
    # Ladestands-Leiste auf dem Dach (Holdout) mit dunklem Rand
    S = C["roofStrip"]
    if not roof_slot:
        OFF[:] = [0, 0, 0]
        return
    rbox(S["x0"] - 0.45, S["y0"] - 0.45, S["z"] - 0.3, S["x1"] - S["x0"] + 0.9, S["y1"] - S["y0"] + 0.9, 0.38, dark,
         bevel=0.3, name="roofslot")
    rbox(S["x0"], S["y0"], S["z"] + 0.06, S["x1"] - S["x0"], S["y1"] - S["y0"], 0.05, holdout(), bevel=0,
         name="roofstrip")
    OFF[:] = [0, 0, 0]


def garage():
    G = L["car"]["garage"]
    wt, h = G["wall"], G["h"]
    x0, y0 = G["x0"], G["y0"]
    wall = mat("gwall", "#e2e5e9", rough=0.8)
    wall2 = mat("gwall2", "#d3d7dc", rough=0.8)
    cap = mat("gcap", "#ffffff", rough=0.6)
    conc = mat("gfloor", "#aeb4bb", rough=0.45, coat=0.15)
    ex = 26.0
    rbox(x0, y0, 0, ex - x0, ex - y0, 0.35, conc, bevel=0.2, name="gfloor")
    rbox(x0, y0 + wt, 0.3, wt, ex - y0 - wt, h, wall, bevel=0.2, name="wallA", top=cap)
    rbox(x0, y0, 0.3, ex - x0, wt, h, wall2, bevel=0.2, name="wallB", top=cap)
    beam = mat("gbeam", "#8f99a4", rough=0.45, metal=0.3)
    rbox(ex - 1.2, y0, 0.3, 1.2, 1.2, h, beam, bevel=0.2, name="post")
    rbox(x0, ex - 1.2, 0.3, 1.2, 1.2, h, beam, bevel=0.2, name="post2")
    rbox(x0, y0, h - 0.3, ex - x0, 1.2, 1.2, beam, bevel=0.2, name="beamB")
    rbox(x0, y0, h - 0.3, 1.2, ex - y0, 1.2, beam, bevel=0.2, name="beamA")
    rbox(ex - 1.2, y0, h - 0.3, 1.2, 14, 1.2, beam, bevel=0.2, name="beamR")
    rbox(-24, y0 + wt, h - 3.0, 30, 0.5, 0.7, mat("walllight", "#ffffff", rough=0.3, emit="#fff6e5",
                                                  emit_strength=2.5), bevel=0.2, name="lightbar")
    # Regal mit Kisten an der linken Wand hinten
    shelf = mat("shelf", "#9a7650", rough=0.6)
    rbox(x0 + wt, -22, 13, 3.4, 12, 0.5, shelf, bevel=0.1, name="shelf")
    for i, (by, col) in enumerate(((-21, "#5b8fd1"), (-16.8, "#e7a33b"), (-13.2, "#7a8794"))):
        rbox(x0 + wt + 0.3, by, 13.5, 2.8, 3.2, 2.6 + (i % 2) * 0.8, mat(f"crate{i}", col, rough=0.6), bevel=0.25,
             name="crate")
    # Stellplatz-Markierung
    line = mat("floorline", "#f3c64b", rough=0.6)
    for yy in (-12.2, 12.2):
        rbox(-24, yy - 0.35, 0.36, 48, 0.7, 0.04, line, bevel=0, name="line")


def wallbox():
    B = L["wallbox"]
    white = mat("wbwhite", "#f6f7f9", rough=0.25, coat=0.5)
    dark = mat("wbdark", "#161a20", rough=0.2)
    x0, x1, y0, d, z0, z1 = B["x0"], B["x1"], B["y0"], B["d"], B["z0"], B["z1"]
    rbox(x0, y0, z0, x1 - x0, d, z1 - z0, white, bevel=1.0, segs=6, name="wb")
    D = B["disp"]
    rbox(D["x0"], y0 + d - 0.1, D["z0"], D["x1"] - D["x0"], 0.22, D["z1"] - D["z0"], dark, bevel=0.15, name="wbdisp")
    rbox((x0 + x1) / 2 - 1.0, y0 + d - 0.1, z1 - 2.6, 2.0, 0.22, 0.4,
         mat("wbled", "#9be7b0", rough=0.3, emit="#5fd37a", emit_strength=1.0), bevel=0.1, name="wbled")
    rbox((x0 + x1) / 2 - 0.9, y0 + d - 0.5, z0 - 0.6, 1.8, 0.9, 0.9, dark, bevel=0.3, name="wbgland")


def scene_car(variant: str):
    plate()
    garage()
    wallbox()
    cable = mat("cable", "#20242a", rough=0.55)
    B = L["wallbox"]
    if variant != "empty":
        car(lights_on=variant == "on")
        bezier(L["carCable"], 0.45, cable, name="cable")
        e = L["carCable"][-1]
        rbox(e[0] - 0.2, e[1] - 0.6, e[2] - 0.6, 1.4, 1.2, 1.2, mat("plug", "#2a2f36", rough=0.4), bevel=0.35,
             name="plug")
    else:
        cx = (B["x0"] + B["x1"]) / 2
        bezier([[cx, B["y0"] + B["d"] - 0.2, B["z0"] - 0.4], [cx - 2.5, B["y0"] + 5, 2.0], [cx + 3.5, B["y0"] + 5, 2.0],
                [B["x1"] - 0.3, B["y0"] + B["d"] + 0.3, B["z0"] + 1.0]], 0.45, cable, name="cable")
    C = L["car"]
    S = C["roofStrip"]
    save_anchors({"port": tuple(C["port"]), "roof0": (S["x0"], S["y0"], S["z"])})


# --------------------------------------------------------- Warmwasser

def tank(cx, cy, r, z0, z1, win, m_body, m_frame):
    """Stehender Speicher mit Sichtfenster (Holdout) und Rahmen."""
    cyl_z(cx, cy, z0, r, z1 - z0, m_body, bevel=1.8, verts=128, name="tank")
    cyl_z(cx, cy, z1 - 0.2, r * 0.5, 1.2, mat("dome", "#e2e7ec", rough=0.3), bevel=0.5, name="dome")
    # Zierringe oben und unten
    ring_m = mat("tankring", "#c6cdd5", rough=0.3, metal=0.5)
    for z in (z0 + 2.0, z1 - 2.0):
        tube([(cx + (r + 0.05) * math.cos(t / 128 * 2 * math.pi), cy + (r + 0.05) * math.sin(t / 128 * 2 * math.pi), z)
              for t in range(128)], 0.18, ring_m, cyclic=True, name="tring")
    a0, a1 = win["a"] - win["half"], win["a"] + win["half"]
    wz0, wz1 = win["z0"], win["z1"]
    n = 40
    bm = bmesh.new()
    vs = []
    rr = r + 0.04
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        vs.append((bm.verts.new(V(cx + rr * math.cos(a), cy + rr * math.sin(a), wz0)),
                   bm.verts.new(V(cx + rr * math.cos(a), cy + rr * math.sin(a), wz1))))
    for i in range(n):
        bm.faces.new((vs[i][0], vs[i + 1][0], vs[i + 1][1], vs[i][1]))
    obj_from_bm(bm, "window", [holdout()], smooth=True, closed=False)
    pts = []
    rf = r + 0.22
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + rf * math.cos(a), cy + rf * math.sin(a), wz1))
    for i in range(n, -1, -1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + rf * math.cos(a), cy + rf * math.sin(a), wz0))
    tube(pts, 0.45, m_frame, cyclic=True, name="frame")


def scene_water():
    plate()
    W = L["water"]
    cx, cy = W["c"]
    steel = mat("tankwhite", "#f4f6f9", rough=0.25, coat=0.6)
    frame = mat("frame", "#aab3bd", rough=0.25, metal=0.7)
    feet = mat("feet", "#5b636e", rough=0.6)
    cyl_z(cx, cy, 0, W["r"] * 0.8, W["z0"] + 0.2, feet, bevel=0.4, name="base")
    tank(cx, cy, W["r"], W["z0"], W["z1"], W["win"], steel, frame)
    # Anschlüsse oben (warm) und unten (kalt) nach hinten rechts in den Boden
    hot, cold = mat("hot", "#d9534f", rough=0.4), mat("cold", "#3b82f6", rough=0.4)
    for z, m, dy in ((W["z1"] - 5, hot, 0.0), (W["z0"] + 4.0, cold, -2.6)):
        a = -0.95
        sx, sy = cx + (W["r"] - 0.3) * math.cos(a), cy + (W["r"] - 0.3) * math.sin(a) + dy * 0
        bezier([(sx, sy, z), (sx + 4, sy - 2, z), (sx + 6, sy - 3, z * 0.3), (sx + 6, sy - 3, -0.6)], 0.55, m,
               name="pipe")
    # Regler mit Anzeige am Speicher, Kabel zum Heizstab unten
    C = W["ctrl"]
    rbox(C["x0"], C["y0"], C["z0"], C["x1"] - C["x0"], C["y1"] - C["y0"], C["z1"] - C["z0"],
         mat("ctrl", "#f7f8fa", rough=0.25, coat=0.4), bevel=0.6, name="ctrl")
    rbox(C["x1"] - 0.1, C["y0"] + 0.8, C["z1"] - 4.4, 0.2, C["y1"] - C["y0"] - 1.6, 3.2,
         mat("disp", "#11161c", rough=0.2), bevel=0.25, name="disp")
    rod_z = W["z0"] + 2.6
    rx, ry = cx + W["r"] * math.cos(-0.3), cy + W["r"] * math.sin(-0.3)
    cyl_axis("x", (ry, rod_z), rx - 0.6, 1.4, 1.6, mat("rodcap", "#8b95a1", rough=0.35, metal=0.6), bevel=0.25,
             name="rodcap")
    bezier([((C["x0"] + C["x1"]) / 2, (C["y0"] + C["y1"]) / 2, C["z0"]), ((C["x0"] + C["x1"]) / 2 + 1, -2, C["z0"] - 4),
            (rx + 2.5, ry + 1, rod_z + 2), (rx + 1.0, ry, rod_z)], 0.3, mat("wire", "#4b5563", rough=0.5), name="wire")
    save_anchors({"top": (cx, cy, W["z1"])})


# --------------------------------------------------------- Wärmepumpe

def scene_heatpump():
    plate()
    P = L["hp"]
    x0, x1, y0, y1, z0, z1 = P["x0"], P["x1"], P["y0"], P["y1"], P["z0"], P["z1"]
    feet = mat("feet", "#4b5563", rough=0.6)
    for fx in (x0 + 2, x1 - 4.4):
        rbox(fx, y0 + 0.5, 0, 2.4, y1 - y0 - 1, z0 + 0.2, feet, bevel=0.35, name="foot")
    body = mat("unit", "#eef1f4", rough=0.28, coat=0.45)
    rbox(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, body, bevel=1.4, segs=6, name="unit")
    # dunkle Deckelkante oben (Design)
    rbox(x0 + 0.3, y0 + 0.3, z1 - 0.6, x1 - x0 - 0.6, y1 - y0 - 0.6, 1.2, mat("unittop", "#3a4048", rough=0.4),
         bevel=0.5, name="lid")
    F = P["fan"]
    cyl_axis("y", (F["x"], F["z"]), y1 - 0.02, F["r"] + 0.3, 0.12, holdout(), bevel=0, verts=128, name="fanhole")
    shroud = mat("shroud", "#d5dae0", rough=0.3)
    tube([(F["x"] + (F["r"] + 0.6) * math.cos(t / 128 * 2 * math.pi), y1 + 0.12,
           F["z"] + (F["r"] + 0.6) * math.sin(t / 128 * 2 * math.pi)) for t in range(128)], 0.5, shroud, cyclic=True,
         name="shroud")
    grille = mat("grille", "#2b3038", rough=0.5, metal=0.3)
    gy = y1 + 0.7
    for rr in (2.4, 4.6, 6.8):
        tube([(F["x"] + rr * math.cos(t / 64 * 2 * math.pi), gy, F["z"] + rr * math.sin(t / 64 * 2 * math.pi))
              for t in range(64)], 0.1, grille, cyclic=True, name="ring")
    for k in range(4):
        a = k * math.pi / 4 + math.pi / 8
        tube([(F["x"] - (F["r"] + 0.4) * math.cos(a), gy, F["z"] - (F["r"] + 0.4) * math.sin(a)),
              (F["x"] + (F["r"] + 0.4) * math.cos(a), gy, F["z"] + (F["r"] + 0.4) * math.sin(a))], 0.1, grille,
             name="spoke")
    D = P["disp"]
    rbox(D["x0"], y1 - 0.1, D["z0"], D["x1"] - D["x0"], 0.25, D["z1"] - D["z0"], mat("disp", "#11161c", rough=0.2),
         bevel=0.25, name="disp")
    # Typenschild/Logo-Streifen
    rbox(D["x0"], y1 - 0.08, D["z0"] - 3.2, D["x1"] - D["x0"], 0.2, 0.6, mat("logo", "#9aa4ae", rough=0.4),
         bevel=0.2, name="logo")
    # Lamellen rechts (Verdampfer)
    vent = mat("vent", "#c3cad2", rough=0.45)
    for i in range(8):
        rbox(x1 - 0.15, y0 + 1.4, z0 + 2.4 + i * 2.0, 0.35, y1 - y0 - 2.8, 0.75, vent, bevel=0.12, name="vent")
    # Vor- und Rücklauf (gedämmt) an der rechten Seite in den Boden
    hot, cold = mat("hot", "#d9534f", rough=0.45), mat("cold", "#3b82f6", rough=0.45)
    bezier(P["hot"], 0.8, hot, name="hot")
    bezier(P["cold"], 0.8, cold, name="cold")
    save_anchors({"fan": (F["x"], y1, F["z"])})


# ---------------------------------------------------------------- Klima

def scene_climate():
    plate()
    A = L["ac"]
    wy = A["wallY"]
    # Wandstück, an dem das Innengerät hängt
    wall = mat("cwall", "#efe9e0", rough=0.85)
    rbox(-24, wy - 1.6, 0, 48, 1.6, 31, wall, bevel=0.3, name="wall", top=mat("wallcap", "#ffffff", rough=0.6))
    rbox(-24, wy - 0.01, 0, 48, 0.3, 1.0, mat("skirt", "#ffffff", rough=0.5), bevel=0.08, name="skirt")
    # Holzboden vor der Wand
    rbox(-24, wy, 0, 48, 26 - wy - 2, 0.3, pattern_mat("fl_wood", "wood", "#c9a06f", "#b98d5c", scale=3.0, rough=0.45,
                                                       mortar=0.01, brick_w=6.0, row_h=1.0, noise=0.25),
         bevel=0.15, name="floor")
    # Sofa mit der Lehne an der Wand, unter dem Klimagerät
    fab = mat("sofa", "#5f7186", rough=0.85)
    cush = mat("cushion", "#6c7f95", rough=0.85)
    leg = mat("sofaleg", "#3a2f26", rough=0.5)
    sx0, sx1, sy0, sd = -10.5, 10.5, wy, 8.5
    for lx in (sx0 + 0.8, sx1 - 1.6):
        for ly in (sy0 + 0.8, sy0 + sd - 1.6):
            rbox(lx, ly, 0.3, 0.8, 0.8, 1.2, leg, bevel=0.15, name="leg")
    rbox(sx0, sy0, 1.4, sx1 - sx0, sd, 2.6, fab, bevel=0.8, name="base")
    rbox(sx0, sy0, 1.4, sx1 - sx0, 2.6, 9.2, fab, bevel=1.0, name="backrest")
    rbox(sx0, sy0, 1.4, 2.2, sd, 6.0, fab, bevel=0.9, name="armL")
    rbox(sx1 - 2.2, sy0, 1.4, 2.2, sd, 6.0, fab, bevel=0.9, name="armR")
    for i in range(2):
        cx0 = sx0 + 2.3 + i * (sx1 - sx0 - 4.6) / 2
        rbox(cx0 + 0.1, sy0 + 2.6, 4.0, (sx1 - sx0 - 4.6) / 2 - 0.2, sd - 2.7, 1.6, cush, bevel=0.7, name="seatcush")
        rbox(cx0 + 0.1, sy0 + 2.0, 5.4, (sx1 - sx0 - 4.6) / 2 - 0.2, 1.6, 5.0, cush, bevel=0.7, name="backcush")
    rbox(sx1 - 6.2, sy0 + 3.0, 5.6, 3.0, 1.2, 3.0, mat("pillow", "#e7a33b", rough=0.85), bevel=0.6, name="pillow")
    # Teppich und kleiner Tisch davor
    rbox(-9, sy0 + 11, 0.32, 18, 12, 0.18, mat("rug", "#eef0f2", rough=0.95), bevel=0.15, name="rug")
    tab = mat("table", "#d8cbb8", rough=0.45)
    cyl_z(0, sy0 + 17, 0.5, 0.6, 3.6, mat("tableleg", "#3a2f26", rough=0.5), bevel=0.1, name="tableleg")
    cyl_z(0, sy0 + 17, 4.0, 4.2, 0.6, tab, bevel=0.25, name="tabletop")
    pot = mat("pot", "#e9e4dc", rough=0.5)
    leaf = mat("leaf", "#5f9b55", rough=0.6)
    cyl_z(-19, -18, 0.3, 2.8, 5, pot, bevel=0.4, name="pot")
    for i, (dx, dy, h) in enumerate(((0, 0, 9), (1.2, 0.8, 7), (-1, 1, 7.5), (0.6, -1.2, 6.5))):
        cyl_z(-19 + dx, -18 + dy, 5.3, 1.2, h, leaf, bevel=0.5, verts=24, name=f"leaf{i}")
    rbox(A["x0"], A["y0"], A["z0"], A["x1"] - A["x0"], A["y1"] - A["y0"], A["z1"] - A["z0"],
         mat("ac", "#fdfdfd", rough=0.18, coat=0.8), bevel=1.8, segs=6, name="ac")
    rbox(A["x0"] + 1.5, A["y1"] - 0.05, A["z0"] + 0.7, A["x1"] - A["x0"] - 3, 0.25, 1.3,
         mat("acslot", "#39404a", rough=0.5), bevel=0.3, name="acslot")
    D = A["disp"]
    rbox(D["x0"], A["y1"] - 0.08, D["z0"], D["x1"] - D["x0"], 0.2, D["z1"] - D["z0"], mat("disp", "#11161c", rough=0.2),
         bevel=0.25, name="disp")
    rbox(A["x1"] - 3, wy, 0.3, 0.9, 0.9, A["z0"], mat("duct", "#e3e7ec", rough=0.5), bevel=0.3, name="duct")
    save_anchors({"slot": (0, A["y1"], A["z0"] + 1.3)})


# ------------------------------------------------------------- Speicher

def scene_battery():
    plate()
    B = L["bat"]
    x0, x1, y0, y1, z0, z1 = B["x0"], B["x1"], B["y0"], B["y1"], B["z0"], B["z1"]
    white = mat("bat", "#f4f6f9", rough=0.25, coat=0.5)
    dark = mat("batdark", "#1b2027", rough=0.3)
    rbox(x0 + 0.8, y0 + 0.8, 0, x1 - x0 - 1.6, y1 - y0 - 1.6, z0 + 0.3, mat("batfoot", "#4b5563", rough=0.6),
         bevel=0.3, name="foot")
    rbox(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, white, bevel=1.3, segs=6, name="cab")
    # Deckel in Dunkelgrau
    rbox(x0 + 0.2, y0 + 0.2, z1 - 0.4, x1 - x0 - 0.4, y1 - y0 - 0.4, 1.4, mat("battop", "#3a4048", rough=0.35),
         bevel=0.6, name="lid")
    # EINE Ladestands-Leiste
    R = B["bar"]
    rbox(R["x0"] - 0.7, y1 - 0.1, R["z0"] - 0.7, R["x1"] - R["x0"] + 1.4, 0.25, R["z1"] - R["z0"] + 1.4, dark,
         bevel=0.5, name="barframe")
    rbox(R["x0"], y1 + 0.17, R["z0"], R["x1"] - R["x0"], 0.08, R["z1"] - R["z0"], holdout(), bevel=0, name="bar")
    # Seitliche Kühlrippen (rechts)
    vent = mat("batvent", "#d3d9e0", rough=0.4)
    for i in range(6):
        rbox(x1 - 0.12, y0 + 1.6, z0 + 4 + i * 1.6, 0.3, y1 - y0 - 3.2, 0.6, vent, bevel=0.1, name="vent")
    bezier(B["cable"], 0.55, mat("cable", "#22262c", rough=0.55), name="cable")
    save_anchors({"bar0": (R["x0"], y1, R["z0"])})


# ======================================================== Übersicht (Icons)
#
# Die Bilder im Energiefluss der Übersicht, im selben Design wie die alten
# SVG-Zeichnungen (FlowArt), aber als echte Körper. Gleiche Koordinaten wie
# dort, damit die Live-Ebenen (Ladestand, Thermometer, Lüfter, Luft, Strom)
# passen. Maße: layout.json → "icons".

def plate_tone(tone: str):
    """Platte in einer anderen Farbe (Netz: rot → blau)."""
    if tone == "green":
        return plate()
    m = plate_mat().copy()
    m.name = "plate_" + tone
    ramp = [n for n in m.node_tree.nodes if n.type == "VALTORGB"][0]
    ramp.color_ramp.elements[0].color = hexcol("#ec4a63")
    ramp.color_ramp.elements[1].color = hexcol("#6f82d6")
    rbox(-T, -T, -7, 2 * T, 2 * T, 7, m, bevel=0.6, name="plate")


def quad_mesh(p, m, name="quad", thick=0.0):
    bm = bmesh.new()
    vs = [bm.verts.new(V(*q)) for q in p]
    bm.faces.new(vs)
    o = obj_from_bm(bm, name, [m], smooth=False, closed=False)
    if thick:
        add_mod(o, "SOLIDIFY", thickness=thick, offset=-1.0)
    return o


def lerp3(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def solar_panel(a, b, c, d, cols, rows, frame_m, cell_m, thick=1.2):
    """Modul: heller Rahmen (Platte) und dunkelblaue Zellen mit Fugen."""
    # Rahmen als dicke Platte
    quad_mesh([a, b, c, d], frame_m, name="panelframe", thick=thick)
    inset = 0.08
    for i in range(cols):
        for j in range(rows):
            u0, u1 = i / cols + inset / cols * 2, (i + 1) / cols - inset / cols * 2
            v0, v1 = j / rows + inset / rows * 2, (j + 1) / rows - inset / rows * 2
            def P(u, v):
                return lerp3(lerp3(a, b, u), lerp3(d, c, u), v)
            # Zellen knapp über der Oberfläche (Normale zeigt nach oben/vorn)
            p = [P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)]
            n = Vector(V(*p[1])) - Vector(V(*p[0]))
            n = n.cross(Vector(V(*p[3])) - Vector(V(*p[0]))).normalized() * 0.06
            bm = bmesh.new()
            vs = [bm.verts.new(Vector(V(*q)) + n) for q in p]
            bm.faces.new(vs)
            obj_from_bm(bm, "cell", [cell_m], smooth=False, closed=False)


def icon_pv():
    plate()
    steel = mat("leg", "#9aa3ad", rough=0.4, metal=0.6)
    for (x, y, h) in ((-14, -10, 23), (14, -10, 23), (-14, 11, 7), (14, 11, 7)):
        cyl_z(x, y, 0, 0.7, h, steel, bevel=0.2, verts=24, name="leg")
    a, b, c, d = (-17, 13, 6), (17, 13, 6), (17, -12, 25), (-17, -12, 25)
    solar_panel(a, b, c, d, 6, 4, mat("pvframe", "#dfe5ec", rough=0.35, metal=0.4),
                mat("pvcell", "#1d3a72", rough=0.12, coat=0.8))


def icon_grid():
    plate_tone("red")
    st = mat("steel", "#8b95a1", rough=0.4, metal=0.7)
    legs = [(-7, -7, 0), (7, -7, 0), (7, 7, 0), (-7, 7, 0)]
    top = [(-2.2, -2.2, 44), (2.2, -2.2, 44), (2.2, 2.2, 44), (-2.2, 2.2, 44)]
    at = lambda z: [lerp3(legs[i], top[i], z / 44) for i in range(4)]
    r = 0.38
    for i in range(4):
        tube([legs[i], top[i]], r * 1.3, st, name="leg")
    zs = [0, 11, 22, 33, 44]
    for k, z in enumerate(zs):
        ring = at(z)
        for i in range(4):
            tube([ring[i], ring[(i + 1) % 4]], r, st, name="ring")
        if k < 4:
            nxt = at(zs[k + 1])
            for i in range(4):
                tube([ring[i], nxt[(i + 1) % 4]], r * 0.8, st, name="x")
                tube([ring[(i + 1) % 4], nxt[i]], r * 0.8, st, name="x")
    ins = mat("insul", "#7dd3fc", rough=0.2, coat=0.6)
    wire = mat("wire", "#3b414a", rough=0.5)
    for z, w in ((38, 17), (46, 12)):
        tube([(-w, 0, z), (w, 0, z)], r * 1.1, st, name="arm")
        tube([(-w, 0, z), (-2, 0, z + 4)], r, st, name="armA")
        tube([(w, 0, z), (2, 0, z + 4)], r, st, name="armB")
        for x in (-w, w):
            cyl_z(x, 0, z - 3.5, 0.75, 3.5, ins, bevel=0.2, verts=24, name="ins")
            bezier([(x, -34, z - 1.5), (x, -20, z - 3.5), (x, -8, z - 3.8), (x, 0, z - 3.5)], 0.18, wire, name="wb")
            bezier([(x, 0, z - 3.5), (x, 10, z - 5.5), (x, 22, z - 8), (x, 30, z - 9)], 0.18, wire, name="wf")
    tube([(0, 0, 44), (0, 0, 54)], r, st, name="spike")


def icon_battery():
    plate()
    I = L["icons"]["battery"]
    h = 38
    rbox(-11, -11, 0, 22, 22, h, mat("ibat", "#f3f4f6", rough=0.28, coat=0.4), bevel=1.0, segs=5, name="cab")
    rbox(-11.05, -11.05, h - 4, 22.1, 22.1, 4.05, mat("ibattop", "#40454e", rough=0.35), bevel=1.0, segs=5,
         name="band")
    # Blitz auf dem Deckel
    bolt = [(2.5, -7), (-4, 1), (0, 1), (-2.5, 7), (4, -1), (0, -1)]
    bm = bmesh.new()
    vs = [bm.verts.new(V(x, y, h + 0.02)) for x, y in bolt]
    bm.faces.new(vs)
    o = obj_from_bm(bm, "bolt", [mat("bolt", "#f5c518", rough=0.3, emit="#f5c518", emit_strength=0.2)], smooth=False,
                    closed=False)
    add_mod(o, "SOLIDIFY", thickness=0.35, offset=1.0)
    B = I["bar"]
    rbox(B["x0"] - 0.6, 10.9, B["z0"] - 0.6, B["x1"] - B["x0"] + 1.2, 0.3, B["z1"] - B["z0"] + 1.2,
         mat("ibarframe", "#cfd5dc", rough=0.4), bevel=0.4, name="barframe")
    rbox(B["x0"], 11.25, B["z0"], B["x1"] - B["x0"], 0.05, B["z1"] - B["z0"], holdout(), bevel=0, name="bar")


def icon_house():
    plate()
    W, Dp, H, R, O = 20, 13, 21, 37, 2.5
    wall = mat("hwall", "#f4f5f7", rough=0.6)
    rbox(-W, -Dp, 0, 2 * W, 2 * Dp, H, wall, bevel=0.3, name="walls")
    # Giebel (rechts und links) als Prisma
    bm = bmesh.new()
    pr = [(-W, -Dp, H), (-W, Dp, H), (-W, 0, R), (W, -Dp, H), (W, Dp, H), (W, 0, R)]
    vs = [bm.verts.new(V(*p)) for p in pr]
    bm.faces.new((vs[0], vs[1], vs[2]))
    bm.faces.new((vs[3], vs[5], vs[4]))
    bm.faces.new((vs[0], vs[3], vs[4], vs[1]))
    bm.faces.new((vs[1], vs[4], vs[5], vs[2]))
    bm.faces.new((vs[2], vs[5], vs[3], vs[0]))
    obj_from_bm(bm, "gable", [wall], smooth=False)
    # Dachflächen (dunkel), mit Überstand
    roof_m = mat("roof", "#4a505b", rough=0.6)
    def roof_face(sgn):
        y_eave = sgn * (Dp + O)
        z_eave = H - 1.6
        return [(-W - O, 0, R + 0.6), (W + O, 0, R + 0.6), (W + O, y_eave, z_eave), (-W - O, y_eave, z_eave)]
    quad_mesh(roof_face(1), roof_m, name="roofF", thick=0.9)
    quad_mesh(list(reversed(roof_face(-1))), roof_m, name="roofB", thick=0.9)
    # Module auf der vorderen Dachfläche
    rf = roof_face(1)
    def on_roof(u, v):
        return lerp3(lerp3(rf[0], rf[1], u), lerp3(rf[3], rf[2], u), v)
    a, b = on_roof(0.07, 0.86), on_roof(0.93, 0.86)
    c, d = on_roof(0.93, 0.12), on_roof(0.07, 0.12)
    a, b, c, d = [(p[0], p[1], p[2] + 0.5) for p in (a, b, c, d)]
    solar_panel(a, b, c, d, 6, 2, mat("pvframe", "#dfe5ec", rough=0.35, metal=0.4),
                mat("pvcell", "#1d3a72", rough=0.12, coat=0.8), thick=0.5)
    # Fenster und Tür
    win = mat("hwin", "#596273", rough=0.1, coat=0.8)
    frame = mat("hframe", "#ffffff", rough=0.4)
    for (x0, x1, z0, z1) in ((-16, -9, 9, 17), (-5, 2, 9, 17)):
        rbox(x0 - 0.5, Dp - 0.1, z0 - 0.5, x1 - x0 + 1, 0.35, z1 - z0 + 1, frame, bevel=0.15, name="wframe")
        rbox(x0, Dp + 0.1, z0, x1 - x0, 0.2, z1 - z0, win, bevel=0.1, name="win")
    rbox(8, Dp - 0.05, 0, 6, 0.35, 14, mat("door", "#596273", rough=0.4), bevel=0.15, name="door")
    for (y0, y1) in ((-6, 0), (3, 8)):
        rbox(W - 0.1, y0 - 0.5, 7.5, 0.35, y1 - y0 + 1, 8, frame, bevel=0.15, name="wframe2")
        rbox(W + 0.1, y0, 8, 0.2, y1 - y0, 7, win, bevel=0.1, name="win2")


def icon_car(present: bool):
    plate()
    steel = mat("post", "#9aa3ad", rough=0.4, metal=0.5)
    rbox(14, -22, 0, 3, 3, 24, steel, bevel=0.4, name="post")
    rbox(12, -19, 13, 7, 3, 10, mat("wbwhite", "#f6f7f9", rough=0.25, coat=0.5), bevel=0.8, name="wb")
    rbox(13, -16.1, 16.5, 5, 0.25, 1.7, mat("wbdark", "#161a20", rough=0.2), bevel=0.15, name="wbdisp")
    if present:
        OFF[:] = [0, 0, 0]
        car(lights_on=True, roof_slot=False)
        bezier([(15.5, -16.0, 13.5), (20, -12, 0.5), (24, 0, 0.5), (21.6, 5.5, 7.0)], 0.6,
               mat("cable", "#20242a", rough=0.55), name="cable")
    else:
        line = mat("pline", "#ffffff", rough=0.6)
        for (x0, y0, dx, dy) in ((-21, -9, 42, 0.6), (-21, 8.4, 42, 0.6), (-21, -9, 0.6, 18), (20.4, -9, 0.6, 18)):
            rbox(x0, y0, 0.0, dx, dy, 0.08, line, bevel=0, name="pline")


def icon_water():
    plate()
    steel = mat("tankwhite", "#f4f6f9", rough=0.25, coat=0.6)
    I = L["icons"]["water"]
    cyl_z(0, 0, 0, 11, 36, steel, bevel=1.4, verts=128, name="tank")
    cyl_z(0, 0, 36, 4.6, 0.8, mat("dome", "#cfd6de", rough=0.3), bevel=0.3, name="dome")
    hot, cold = mat("hot", "#e5484d", rough=0.4), mat("cold", "#3b82f6", rough=0.4)
    bezier([(7.5, 7.5, 3.0), (12, 12, 3.0), (18, 14, 1.0), (22, 16, 0.6)], 0.9, cold, name="cold")
    bezier([(9.5, 4.0, 26.0), (16, 6, 26.0), (19, 9, 12.0), (19, 10, 0.4)], 0.9, hot, name="hot")
    # Thermometer vorn (Ebene y = r, Holdout-Säule)
    Th = I["thermo"]
    ty = 11.3
    rbox(Th["x0"] - 0.9, ty - 0.6, Th["z0"] - 0.9, Th["x1"] - Th["x0"] + 1.8, 0.7, Th["z1"] - Th["z0"] + 1.8,
         mat("thermo", "#e5e9ee", rough=0.3, coat=0.4), bevel=0.8, name="thermo")
    rbox(Th["x0"], ty + 0.05, Th["z0"], Th["x1"] - Th["x0"], 0.05, Th["z1"] - Th["z0"], holdout(), bevel=0,
         name="thermocol")


def icon_heatpump():
    plate()
    x0, y0, z0, dx, dy, dz = -17, -8, 4, 34, 16, 27
    I = L["icons"]["heatpump"]
    feet = mat("feet", "#4b5563", rough=0.6)
    rbox(x0 + 2, y0 + 1, 0, 3, dy - 2, z0, feet, bevel=0.3, name="foot")
    rbox(x0 + dx - 5, y0 + 1, 0, 3, dy - 2, z0, feet, bevel=0.3, name="foot2")
    hot, cold = mat("hot", "#e5484d", rough=0.4), mat("cold", "#3b82f6", rough=0.4)
    bezier([(x0, y0 + 5, z0 + 8), (x0 - 4, y0 + 5, z0 + 8), (x0 - 8, y0 + 3, z0 + 14), (x0 - 9, -26, z0 + 14)], 0.8, hot,
           name="hot")
    bezier([(x0, y0 + 10, z0 + 5), (x0 - 5, y0 + 10, z0 + 5), (x0 - 10, y0 + 6, z0 + 9), (x0 - 11, -26, z0 + 9)], 0.8,
           cold, name="cold")
    rbox(x0, y0, z0, dx, dy, dz, mat("unit", "#f3f5f7", rough=0.28, coat=0.4), bevel=1.2, segs=5, name="unit")
    fy = y0 + dy
    fx, fz = I["fan"]["x"], I["fan"]["z"]
    shroud = mat("shroud", "#d7dde4", rough=0.3)
    cyl_axis("y", (fx, fz), fy - 0.1, 10.5, 0.5, shroud, bevel=0.2, verts=96, name="shroud")
    cyl_axis("y", (fx, fz), fy + 0.42, 9.0, 0.06, holdout(), bevel=0, verts=96, name="fanhole")
    grille = mat("grille", "#2b3038", rough=0.5, metal=0.3)
    for rr in (3.0, 6.0):
        tube([(fx + rr * math.cos(t / 48 * 2 * math.pi), fy + 0.9, fz + rr * math.sin(t / 48 * 2 * math.pi))
              for t in range(48)], 0.16, grille, cyclic=True, name="ring")
    for k in range(2):
        a = k * math.pi / 2 + math.pi / 4
        tube([(fx - 9 * math.cos(a), fy + 0.9, fz - 9 * math.sin(a)), (fx + 9 * math.cos(a), fy + 0.9, fz + 9 * math.sin(a))],
             0.16, grille, name="spoke")
    vent = mat("vent", "#c3cad2", rough=0.45)
    for i in range(5):
        rbox(x0 + dx - 0.15, y0 + 3, z0 + 4.4 + i * 4.5, 0.35, dy - 6, 1.0, vent, bevel=0.15, name="vent")
    rbox(x0 + dx - 9, fy - 0.1, z0 + dz - 9, 6, 0.3, 5, mat("disp", "#1f2937", rough=0.2), bevel=0.2, name="disp")
    Th = I["thermo"]
    rbox(Th["x0"] - 0.7, fy - 0.1, Th["z0"] - 0.7, Th["x1"] - Th["x0"] + 1.4, 0.35, Th["z1"] - Th["z0"] + 1.4,
         mat("thermo", "#e5e9ee", rough=0.3, coat=0.4), bevel=0.5, name="thermo")
    rbox(Th["x0"], fy + 0.3, Th["z0"], Th["x1"] - Th["x0"], 0.05, Th["z1"] - Th["z0"], holdout(), bevel=0,
         name="thermocol")


def icon_climate():
    plate()
    wy0, wy1 = -15, -11
    rbox(-22, wy0, 0, 44, wy1 - wy0, 46, mat("cwall", "#f1e8da", rough=0.85), bevel=0.4, name="wall",
         top=mat("cwalltop", "#e2d6c4", rough=0.85))
    u = dict(x0=-16, x1=16, y0=wy1, y1=wy1 + 8, z0=27, z1=38)
    tube([(u["x1"] - 1, u["y0"] + 1, u["z0"]), (u["x1"] - 1, u["y0"] + 1, 0)], 0.6, mat("duct", "#2a2e35", rough=0.5),
         name="duct")
    rbox(u["x0"], u["y0"], u["z0"], u["x1"] - u["x0"], u["y1"] - u["y0"], u["z1"] - u["z0"],
         mat("ac", "#fdfdfd", rough=0.18, coat=0.8), bevel=1.8, segs=6, name="ac")
    rbox(u["x0"] + 2, u["y1"] - 0.1, u["z0"] + 0.8, u["x1"] - u["x0"] - 4, 0.3, 1.8, mat("acslot", "#374151", rough=0.5),
         bevel=0.3, name="acslot")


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
    elif SCENE == "icon_car_empty":
        icon_car(False)
    elif SCENE == "icon_car":
        icon_car(True)
    elif SCENE.startswith("icon_"):
        globals()[SCENE]()
    else:
        raise SystemExit(f"unbekannte Szene {SCENE}")
    render()


main()
