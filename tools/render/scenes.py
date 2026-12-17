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
# Neutrales, flaches E-Crossover. Aufbau wie ein Tonmodell: Unterbau und
# Kabine als Seitenprofile, vereinigt per Voxel-Remesh und geglättet – eine
# durchgehende, glatte Karosserie ohne Wellen. Radläufe werden danach
# ausgeschnitten. Fenster, Lichter und Fugen sind Aufkleber, die auf die
# Oberfläche projiziert werden (sitzen deshalb immer genau auf dem Blech).

def _extrude(bm, poly, y0, y1, plan=None, taper=None):
    """Seitenprofil (x, z) zwischen y0 und y1 als geschlossener Körper in bm."""
    yc = (y0 + y1) / 2
    def mk(x, y, z):
        f = 1.0
        if plan:
            f *= plan(x)
        if taper:
            f *= taper(z)
        return bm.verts.new(V(x, yc + (y - yc) * f, z))
    a = [mk(x, y0, z) for x, z in poly]
    b = [mk(x, y1, z) for x, z in poly]
    n = len(poly)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))


def car(lights_on: bool, roof_slot: bool = True):
    C = L["car"]
    OFF[:] = [C["o"][0], C["o"][1], 0]
    R, AR, az = C["wheelR"], C["archR"], C["wheelR"]
    rx, fx = C["wheels"]
    w = C["w"]
    paint = mat("paint", "#eef1f5", rough=0.22, coat=1.0)
    glass = mat("glass", "#1b222c", rough=0.05, coat=1.0)
    dark = mat("trim", "#1d2229", rough=0.45)
    # Grundkörper
    lower = [(19.4, 2.4), (20.0, 4.6), (19.8, 6.6), (18.2, 7.7), (12.0, 8.7), (8.0, 9.3), (-14.0, 9.6),
             (-18.6, 9.4), (-19.9, 8.0), (-20.0, 3.6), (-19.2, 2.2), (18.6, 2.2)]
    cabin = [(9.6, 8.9), (2.8, 13.5), (0.0, 13.9), (-8.0, 13.9), (-14.0, 12.6), (-18.8, 9.3)]
    plan = lambda x: 1.0 - 0.13 * max(0.0, (abs(x) - 15.0) / 5.0) ** 2
    bm = bmesh.new()
    _extrude(bm, lower, -w, w, plan=plan)
    _extrude(bm, cabin, -w + 0.6, w - 0.6, taper=lambda z: 1.0 - 0.17 * max(0.0, (z - 9.0) / 5.0))
    body = obj_from_bm(bm, "body", [paint], smooth=True)
    add_mod(body, "BEVEL", width=1.8, segments=6, limit_method="ANGLE", angle_limit=math.radians(20))
    add_mod(body, "REMESH", mode="VOXEL", voxel_size=0.18, adaptivity=0.0)
    add_mod(body, "SMOOTH", factor=1.0, iterations=30)
    for wx in (rx, fx):
        cut = cyl_axis("y", (wx, az), -12, AR, 24, dark, bevel=0, verts=96, name="archcut")
        cut.hide_render = True
        cut.display_type = "WIRE"
        bo = add_mod(body, "BOOLEAN", operation="DIFFERENCE", solver="EXACT")
        bo.object = cut
        cyl_axis("y", (wx, az), -w + 0.9, AR - 0.05, 2 * w - 1.8, mat("arch", "#121418", rough=0.9), bevel=0,
                 name="liner")
    add_mod(body, "WEIGHTED_NORMAL", keep_sharp=False)
    bpy.context.view_layer.update()
    # Fenster: Seiten (beide Seiten über y-Projektion), Front- und Heckscheibe (x-Projektion)
    side = [(7.4, 9.9), (2.9, 12.9), (0.0, 13.2), (-8.0, 13.2), (-13.4, 12.1), (-16.4, 10.1), (-16.4, 9.9)]
    # nur die sichtbare Seite (y+); die andere sieht man nicht, Projektion ins Leere gäbe Streifen
    poly_decal(body, "y", side, 30, glass, offset=0.03, name="sidewin", step=0.3)
    poly_decal(body, "y", [(-4.3, 9.9), (-3.3, 9.9), (-3.3, 13.2), (-4.3, 13.2)], 30, paint, offset=0.06,
               name="bpillar", step=0.2, cuts=1)
    poly_decal(body, "x", [(-5.6, 9.7), (5.6, 9.7), (4.6, 13.3), (-4.6, 13.3)], 30, glass, offset=0.03,
               name="windshield", step=0.3)
    # Lichter: Front-Lichtband, Rücklichtband (mit Ecke auf der Seite)
    lamp = mat("lamp_on" if lights_on else "lamp_off", "#f4f7fb" if lights_on else "#cfd5dc", rough=0.15,
               emit="#eaf2ff" if lights_on else None, emit_strength=6.0 if lights_on else 0)
    rear = mat("rear_on" if lights_on else "rear_off", "#e5484d" if lights_on else "#9b3a3e", rough=0.25,
               emit="#ff3b3b" if lights_on else None, emit_strength=1.5 if lights_on else 0)
    poly_decal(body, "x", [(-6.6, 6.5), (6.6, 6.5), (6.4, 7.05), (-6.4, 7.05)], 30, dark, offset=0.03, name="lampband")
    poly_decal(body, "x", [(-6.3, 6.62), (-3.4, 6.62), (-3.4, 6.92), (-6.3, 6.92)], 30, lamp, offset=0.06, name="headL",
               step=0.2, cuts=1)
    poly_decal(body, "x", [(3.4, 6.62), (6.3, 6.62), (6.3, 6.92), (3.4, 6.92)], 30, lamp, offset=0.06, name="headR",
               step=0.2, cuts=1)
    poly_decal(body, "x", [(-4.6, 3.2), (4.6, 3.2), (4.2, 4.3), (-4.2, 4.3)], 30, dark, offset=0.03, name="intake")
    poly_decal(body, "y", [(-19.0, 8.0), (-17.4, 8.1), (-17.4, 8.6), (-19.0, 8.6)], 30, rear, offset=0.04,
               name="tailside", step=0.2, cuts=1)
    # Schweller dunkel, Türfugen, Griffe, Ladeklappe
    poly_decal(body, "y", [(rx + AR + 0.6, 2.9), (fx - AR - 0.6, 2.9), (fx - AR - 0.6, 3.7), (rx + AR + 0.6, 3.7)], 30,
               dark, offset=0.03, name="sill")
    seam = mat("seam", "#aab3bd", rough=0.5)
    for sx in (-4.0, 6.2):
        poly_decal(body, "y", [(sx - 0.05, 3.6), (sx + 0.05, 3.6), (sx + 0.05, 9.5), (sx - 0.05, 9.5)], 30, seam,
                   offset=0.03, name="seam", step=0.25, cuts=1)
    for hx in (-10.0, 0.6):
        poly_decal(body, "y", [(hx, 8.2), (hx + 1.8, 8.2), (hx + 1.8, 8.5), (hx, 8.5)], 30, seam, offset=0.04,
                   name="handle", step=0.2, cuts=1)
    px, pz = C["port"][0], C["port"][2]
    poly_decal(body, "y", [(px - 0.75, pz - 0.55), (px + 0.75, pz - 0.55), (px + 0.75, pz + 0.55), (px - 0.75, pz + 0.55)],
               30, mat("port", "#4b5563", rough=0.35), offset=0.05, name="port", step=0.2, cuts=1)
    dg = bpy.context.evaluated_depsgraph_get()
    hit, loc, *_ = bpy.context.scene.ray_cast(dg, V(px, 30, pz), Vector((-1.0, 0.0, 0.0)))
    hy = (loc.x - OFF[1]) if hit else C["w"]
    print("PORTHIT", round(hy, 3))
    C["_porty"] = hy
    # Spiegel: Fuß steckt in der Tür, Gehäuse nach außen
    for sg in (1, -1):
        yi = w - 1.0
        rbox(7.4, yi if sg > 0 else -yi - 1.0, 9.0, 1.2, 1.0, 0.6, dark, bevel=0.2, name="mstalk")
        rbox(6.9, (w - 0.1) if sg > 0 else (-w - 1.5), 9.3, 1.8, 1.6, 1.15, paint, bevel=0.5, name="mirror")
    # Räder (Aero-Felgen)
    tire = mat("tire", "#1d2025", rough=0.8)
    rim = mat("rim", "#bfc6ce", rough=0.25, metal=0.8)
    rim_d = mat("rimdark", "#3a414a", rough=0.4, metal=0.4)
    for wx in (rx, fx):
        for sd in (1, -1):
            width = 2.4
            y0 = w - 0.4 - width if sd == 1 else -w + 0.4
            cyl_axis("y", (wx, az), y0, R, width, tire, bevel=0.85, verts=96, name="tire")
            if sd == 1:
                face = y0 + width
                cyl_axis("y", (wx, az), face - 0.15, R * 0.7, 0.22, rim, bevel=0.15, name="rim")
                for k in range(5):
                    a = k / 5 * 2 * math.pi + 0.3
                    tube([(wx + math.cos(a) * R * 0.18, face + 0.1, az + math.sin(a) * R * 0.18),
                          (wx + math.cos(a + 0.5) * R * 0.62, face + 0.1, az + math.sin(a + 0.5) * R * 0.62)],
                         0.22, rim_d, name="spoke")
                cyl_axis("y", (wx, az), face - 0.02, R * 0.16, 0.16, rim_d, bevel=0.04, name="hub")
    if roof_slot:
        S = C["roofStrip"]
        # Höchster Dachpunkt im Bereich der Leiste (Raycast nach unten) – die Leiste liegt knapp darüber
        top = 0.0
        for xx in (S["x0"], S["x1"]):
            for yy in (S["y0"] - 0.45, S["y1"] + 0.45, 0.0):
                ok, loc, *_ = bpy.context.scene.ray_cast(dg, V(xx, yy, 40), Vector((0.0, 0.0, -1.0)))
                if ok:
                    top = max(top, loc.z)
        print("ROOFHIT", round(top, 3))
        z = top + 0.05
        rbox(S["x0"] - 0.45, S["y0"] - 0.45, z - 1.0, S["x1"] - S["x0"] + 0.9, S["y1"] - S["y0"] + 0.9, 1.0, dark,
             bevel=0.25, name="roofslot")
        rbox(S["x0"], S["y0"], z + 0.01, S["x1"] - S["x0"], S["y1"] - S["y0"], 0.03, holdout(), bevel=0,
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
    rbox(x0, y0, -0.3, ex - x0, ex - y0, 0.32, conc, bevel=0.15, name="gfloor")
    rbox(x0, y0 + wt, 0.3, wt, ex - y0 - wt, h, wall, bevel=0.2, name="wallA", top=cap)
    rbox(x0, y0, 0.3, ex - x0, wt, h, wall2, bevel=0.2, name="wallB", top=cap)
    beam = mat("gbeam", "#8f99a4", rough=0.45, metal=0.3)
    rbox(ex - 1.2, y0, 0.3, 1.2, 1.2, h, beam, bevel=0.2, name="post")
    rbox(x0, ex - 1.2, 0.3, 1.2, 1.2, h, beam, bevel=0.2, name="post2")
    rbox(x0, y0, h - 0.3, ex - x0, 1.2, 1.2, beam, bevel=0.2, name="beamB")
    rbox(x0, y0, h - 0.3, 1.2, ex - y0, 1.2, beam, bevel=0.2, name="beamA")
    rbox(-18, y0 + wt, h - 3.0, 30, 0.5, 0.7, mat("walllight", "#ffffff", rough=0.3, emit="#fff6e5",
                                                  emit_strength=2.5), bevel=0.2, name="lightbar")
    # Regal mit Kisten an der hinteren Wand rechts
    shelf = mat("shelf", "#9a7650", rough=0.6)
    rbox(8, y0 + wt, 12, 14, 3.4, 0.5, shelf, bevel=0.1, name="shelf")
    for i, (bx, col) in enumerate(((9, "#5b8fd1"), (13.4, "#e7a33b"), (17.4, "#7a8794"))):
        rbox(bx, y0 + wt + 0.3, 12.5, 3.4, 2.8, 2.6 + (i % 2) * 0.8, mat(f"crate{i}", col, rough=0.6), bevel=0.25,
             name="crate")
    line = mat("floorline", "#f3c64b", rough=0.6)
    oy = L["car"]["o"][1]
    for yy in (oy - 11.2, oy + 11.2):
        rbox(-22, yy - 0.35, 0.02, 44, 0.7, 0.03, line, bevel=0, name="line")


def wallbox():
    """Wallbox an der linken Garagenwand (Ebene x = const, Front zeigt nach +x)."""
    B = L["wallbox"]
    white = mat("wbwhite", "#f6f7f9", rough=0.25, coat=0.5)
    dark = mat("wbdark", "#161a20", rough=0.2)
    x0, d, y0, w, z0, h = B["x0"], B["d"], B["y0"], B["w"], B["z0"], B["h"]
    rbox(x0, y0, z0, d, w, h, white, bevel=0.9, segs=6, name="wb")
    D = B["disp"]
    rbox(x0 + d - 0.1, D["y0"], D["z0"], 0.22, D["y1"] - D["y0"], D["z1"] - D["z0"], dark, bevel=0.15, name="wbdisp")
    rbox(x0 + d - 0.1, y0 + w / 2 - 0.9, z0 + h - 2.0, 0.2, 1.8, 0.35,
         mat("wbled", "#9be7b0", rough=0.3, emit="#5fd37a", emit_strength=1.0), bevel=0.1, name="wbled")
    rbox(x0 + d - 0.7, y0 + w / 2 - 0.9, z0 - 0.5, 0.9, 1.8, 0.8, dark, bevel=0.3, name="wbgland")


def scene_car(variant: str):
    plate()
    garage()
    wallbox()
    cable = mat("cable", "#20242a", rough=0.55)
    B = L["wallbox"]
    if variant != "empty":
        car(lights_on=variant == "on")
        bezier(L["carCable"], 0.42, cable, name="cable")
        # Ladestecker: Griff am Kabelende, Kopf steckt in der Ladedose
        e = L["carCable"][-1]
        plug = mat("plug", "#2a2f36", rough=0.35)
        cyl_axis("y", (e[0], e[2]), L["car"]["_porty"] - 0.2, 0.55, e[1] - L["car"]["_porty"] + 0.25, plug,
                 bevel=0.15, verts=32, name="plughead")
        rbox(e[0] - 0.5, e[1] - 0.1, e[2] - 0.45, 1.0, 1.4, 0.9, plug, bevel=0.35, name="plugbody")
    else:
        bezier([[B["x0"] + 1.8, B["y0"] + B["w"] / 2, B["z0"] - 0.2], [B["x0"] + 3.4, B["y0"] + 2.5, 2.5],
                [B["x0"] + 3.6, B["y0"] + 7.0, 2.5], [B["x0"] + 2.2, B["y0"] + B["w"] + 0.4, B["z0"] + 0.6]],
               0.42, cable, name="cable")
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


def solar_panel(a, b, c, d, cols, rows, frame_m, cell_m, thick=1.2, rim=0.45, gap=0.18):
    """Modul: schmaler, runder Alu-Rahmen, dunkle Rückseite und gleich große
    Zellen mit gleich breiten Fugen (Maße in Weltkoordinaten, nicht in
    Bruchteilen der Kante – sonst werden Ränder und Fugen ungleich)."""
    A, B, Dd = Vector(a), Vector(b), Vector(d)
    eu, ev = B - A, Dd - A
    lu, lv = eu.length, ev.length
    # Normale wie früher im Blender-Raum bestimmen (zeigt nach oben/vorn), dann zurück
    nb = (V(*b) - V(*a)).cross(V(*d) - V(*a)).normalized()
    nrm = Vector((nb.y, nb.x, nb.z))
    # Rückseite/Fugen: dunkelgrau, damit die Fugen fein wirken statt weiß
    back = mat("pvback", "#2a3444", rough=0.5)
    quad_mesh([a, b, c, d], back, name="panelback", thick=thick)
    # Rahmen: Rohr knapp innerhalb der Kante, leicht erhaben
    r = rim * 0.5
    def W(u, v, h=0.0):
        p = A + eu * (u / lu) + ev * (v / lv) + nrm * h
        return p
    ring = [W(r, r, r * 0.6), W(lu - r, r, r * 0.6), W(lu - r, lv - r, r * 0.6), W(r, lv - r, r * 0.6)]
    tube([tuple(q) for q in ring], r, frame_m, cyclic=True, name="panelrim")
    cw = (lu - 2 * rim - (cols - 1) * gap) / cols
    ch = (lv - 2 * rim - (rows - 1) * gap) / rows
    bm = bmesh.new()
    for i in range(cols):
        for j in range(rows):
            u0 = rim + i * (cw + gap); v0 = rim + j * (ch + gap)
            q = [W(u0, v0, 0.05), W(u0 + cw, v0, 0.05), W(u0 + cw, v0 + ch, 0.05), W(u0, v0 + ch, 0.05)]
            bm.faces.new([bm.verts.new(V(*x)) for x in q])
    obj_from_bm(bm, "cells", [cell_m], smooth=False, closed=False)


def icon_pv():
    plate()
    steel = mat("leg", "#9aa3ad", rough=0.4, metal=0.6)
    for (x, y, h) in ((-14, -10, 23), (14, -10, 23), (-14, 11, 7), (14, 11, 7)):
        cyl_z(x, y, 0, 0.7, h, steel, bevel=0.2, verts=24, name="leg")
    a, b, c, d = (-17, 13, 6), (17, 13, 6), (17, -12, 25), (-17, -12, 25)
    solar_panel(a, b, c, d, 6, 4, mat("pvframe", "#f1f4f8", rough=0.4, coat=0.3),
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
    a, b, c, d = [(p[0], p[1] + 0.5, p[2] + 1.6) for p in (a, b, c, d)]
    solar_panel(a, b, c, d, 6, 2, mat("pvframe", "#f1f4f8", rough=0.4, coat=0.3),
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
        before = set(bpy.data.objects)
        car(lights_on=True, roof_slot=False)
        k = L["icons"]["carScale"]
        piv = bpy.data.objects.new("carpivot", None)
        bpy.context.scene.collection.objects.link(piv)
        for o in set(bpy.data.objects) - before:
            if o.parent is None and o is not piv:
                o.parent = piv
        piv.scale = (k, k, k)
        # Kabel nicht skaliert: vom Wallbox-Stecker zur (skalierten) Nase
        bezier([(15.5, -16.0, 13.5), (20, -12, 0.5), (23.5 * k, -4 * k, 0.5), (19.9 * k, -3.0 * k, 5.2 * k)], 0.6,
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
    bezier([(x0, y0 + 4, z0 + 9), (x0 - 4, y0 + 4, z0 + 9), (x0 - 5.5, y0 + 4, 3), (x0 - 5.5, y0 + 4, -0.5)], 0.8, hot,
           name="hot")
    bezier([(x0, y0 + 9, z0 + 5), (x0 - 3, y0 + 9, z0 + 5), (x0 - 4, y0 + 9, 2), (x0 - 4, y0 + 9, -0.5)], 0.8,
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
    rbox(-22, wy0, 0, 44, wy1 - wy0, 40, mat("cwall", "#f1e8da", rough=0.85), bevel=0.4, name="wall",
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
