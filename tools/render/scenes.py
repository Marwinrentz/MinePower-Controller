"""Gerätebilder für MinePower in Blender rendern (seit 3.6, überarbeitet in 3.7).

    blender -b --factory-startup -P scenes.py -- <szene> <ausgabe.png> --layout layout.json [--samples N] [--size 1440]

Szenen: car_on, car_sleep, car_empty, water, heatpump, climate, battery, icon_*,
home_base_day, home_full_day, home_base_night, home_full_night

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
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carbody  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SCENE = ARGS[0] if ARGS else "car_on"
OUT = ARGS[1] if len(ARGS) > 1 else f"/tmp/{SCENE}.png"
SAMPLES = int(ARGS[ARGS.index("--samples") + 1]) if "--samples" in ARGS else 160
SIZE = int(ARGS[ARGS.index("--size") + 1]) if "--size" in ARGS else 1440
LAYOUT = ARGS[ARGS.index("--layout") + 1] if "--layout" in ARGS else "layout.json"
GPU = "--cpu" not in ARGS
L = json.load(open(LAYOUT))
T = L["T"]

#: Hausszene: Nachtbild, und Live-Öffnungen geschlossen (HOLD = False)
NIGHT = SCENE.endswith("_night")
HOLD = not SCENE.startswith("home")
HM = L["home"]
WATERGLASS = [False]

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

    if SCENE.startswith("home"):
        cam_data.ortho_scale = HM["vw"] / 1.224745
        cam_data.shift_y = (HM["cy"] - HM["vh"] / 2) / HM["vw"]
        sc.render.resolution_y = int(SIZE * HM["vh"] / HM["vw"])
    if NIGHT:
        studio_light(sc, sun_energy=0.62, sky=0.24, sun_color="#b9ceff", sky_color="#7d95c4", refl=0.22)
    else:
        studio_light(sc)


def studio_light(sc, sun_energy=3.0, sky=0.5, sun_color="#fff3e2", sky_color="#dfe8f5", refl=0.9):
    """Weiches Studiolicht. Spiegelungen sehen eine eigene Umgebung mit
    hellem Himmel, Horizontkante und Lichtbändern – erst dadurch wirken Lack,
    Glas und Metall wie Material und nicht wie Plastik."""
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    N, K = nt.nodes, nt.links
    amb = N["Background"]
    amb.inputs[0].default_value = hexcol(sky_color)
    amb.inputs[1].default_value = sky
    strength = refl
    refl = N.new("ShaderNodeBackground")
    refl.inputs[1].default_value = strength
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    K.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, hexcol("#3b4654")
    e[1].position, e[1].color = 1.0, hexcol("#b9cbe2")
    for pos, col in ((0.30, "#46525f"), (0.40, "#8fa3bb"), (0.56, "#eef4fb"), (0.72, "#ffffff"), (0.84, "#9fb4cd")):
        x = e.new(pos)
        x.color = hexcol(col)
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.6
    mr.inputs["From Max"].default_value = 1.0
    K.new(sep.outputs["Z"], mr.inputs["Value"])
    K.new(mr.outputs[0], ramp.inputs["Fac"])
    K.new(ramp.outputs["Color"], refl.inputs[0])
    lp = N.new("ShaderNodeLightPath")
    mix = N.new("ShaderNodeMixShader")
    K.new(lp.outputs["Is Glossy Ray"], mix.inputs[0])
    K.new(amb.outputs[0], mix.inputs[1])
    K.new(refl.outputs[0], mix.inputs[2])
    K.new(mix.outputs[0], N["World Output"].inputs["Surface"])

    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = sun_energy
    sun_d.color = hexcol(sun_color)[:3]
    sun_d.angle = math.radians(7)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    # Sonne von vorn links oben: Schatten fallen nach hinten rechts auf Boden und Wand
    d = Vector((1.0, 0.35, 1.3)).normalized()  # Blender (y, x, z) – Richtung ZUR Sonne
    sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    fill_d = bpy.data.lights.new("fill", "AREA")
    fill_d.energy = 2600 * sun_energy / 3.0
    fill_d.size = 140
    fill_d.color = hexcol("#dfeaff")[:3]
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


def calm_reflection(m, color="#76838f"):
    """In Spiegelungen neutral statt kräftig grün – sonst färbt der Boden
    Fenster und Lack."""
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    inp = b.inputs["Base Color"]
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs[7].default_value = hexcol(color)
    if inp.links:
        nt.links.new(inp.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = inp.default_value
    nt.links.new(lp.outputs["Is Glossy Ray"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], inp)
    return m


def holdout() -> bpy.types.Material:
    """Durchsichtig im PNG – hier zeichnet das Frontend live darunter."""
    if not HOLD:
        if WATERGLASS[0]:
            return mat("waterglass", "#27313b", rough=0.22, coat=0.6)  # dunkles Sichtfenster, leuchtet nicht
        return mat("nohold", "#11161d", rough=0.15, coat=0.8)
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


def pipe(points, r, m, bend=1.6, name="pipe", n=10):
    """Rohr mit rechtwinkligen Bögen (Radius bend) durch die Eckpunkte."""
    P = [Vector(p) for p in points]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b, c = P[i - 1], P[i], P[i + 1]
        k = min(bend, (a - b).length * 0.49, (c - b).length * 0.49)
        s0, s1 = b + (a - b).normalized() * k, b + (c - b).normalized() * k
        for j in range(n + 1):
            t = j / n
            out.append(s0 * (1 - t) ** 2 + b * 2 * t * (1 - t) + s1 * t * t)
    out.append(P[-1])
    return tube([tuple(q) for q in out], r, m, name=name)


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

def plate_mat(T=T):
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
    MATS["plate"] = calm_reflection(m)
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
# Karosserie: carbody.py (eine glatte Fläche, Details als Abstandsfelder).
# Hier kommen Räder, Spiegel, Unterboden und die Ladestands-Leiste dazu.

def wheel(wx, az, y_face, R, width, side):
    """Rad mit Reifenflanke, Felgenhorn und fünf Doppelspeichen."""
    tire = mat("tire", "#15171b", rough=0.75)
    rim = mat("rim", "#c9d0d8", rough=0.22, metal=0.9)
    well = mat("rimwell", "#15181d", rough=0.5, metal=0.3)
    y0 = y_face - width if side > 0 else -y_face
    cyl_axis("y", (wx, az), y0, R, width, tire, bevel=0.55, verts=128, name="tire")
    if side < 0:
        return
    rr = R * 0.76
    cyl_axis("y", (wx, az), y_face - 0.10, rr, 0.12, well, bevel=0.03, verts=96, name="rimwell")
    tube([(wx + rr * math.cos(t / 96 * 2 * math.pi), y_face + 0.02, az + rr * math.sin(t / 96 * 2 * math.pi))
          for t in range(96)], 0.13, rim, cyclic=True, name="rimlip")
    for k in range(5):
        for sg in (-1, 1):
            a0 = k / 5 * 2 * math.pi + 0.31
            a1, a2 = a0 + sg * 0.17, a0 + sg * 0.27
            w1, w2 = 0.17, 0.10
            bm = bmesh.new()
            ring = []
            for (ang, r, hw) in ((a0 + sg * 0.10, R * 0.12, w1), (a1, R * 0.45, w1), (a2, rr, w2)):
                cx, cz = math.cos(ang), math.sin(ang)
                ring.append([bm.verts.new(V(wx + cx * r - cz * hw * q, y_face + 0.10, az + cz * r + cx * hw * q))
                             for q in (-1, 1)])
            for i in range(2):
                bm.faces.new((ring[i][0], ring[i][1], ring[i + 1][1], ring[i + 1][0]))
            o = obj_from_bm(bm, "spoke", [rim], smooth=False, closed=False)
            add_mod(o, "SOLIDIFY", thickness=0.22, offset=0.0)
            add_mod(o, "BEVEL", width=0.05, segments=2)
    cyl_axis("y", (wx, az), y_face - 0.02, R * 0.17, 0.24, rim, bevel=0.08, verts=48, name="hub")


def mirror(side, w, paint, dark):
    """Außenspiegel: flaches, nach hinten auslaufendes Gehäuse auf kurzem Arm."""
    o = rbox(6.0, (w + 0.05) if side > 0 else (-w - 1.75), 9.02, 1.25, 1.7, 0.98, paint, bevel=0.42, segs=6, name="mirror")
    # vorn schmaler, außen abgerundet
    for v in o.data.vertices:
        if v.co.y - OFF[0] > 6.6:
            v.co.z -= 0.10 if v.co.z > 9.5 else -0.14
        if abs(v.co.x - OFF[1]) > w + 1:
            v.co.y -= 0.35
    y0 = w - 1.0 if side > 0 else -w - 0.3
    rbox(6.35, y0, 8.92, 0.6, 1.3, 0.3, dark, bevel=0.12, name="mstalk")


def car(lights_on: bool, roof_slot: bool = True):
    C = L["car"]
    OFF[:] = [C["o"][0], C["o"][1], 0]
    R, AR, az = C["wheelR"], C["archR"], C["wheelR"]
    rx, fx = C["wheels"]
    dark = mat("trim", "#15181d", rough=0.45)
    paint = mat("carpaint", "#e9edf2", rough=0.30, metal=0.12, coat=1.0)
    body = carbody.build(lights_on, (rx, fx), az, AR, C["port"], soc=C["roofStrip"] if roof_slot else None,
                         holdout=HOLD, off=(OFF[0], OFF[1]))
    w = carbody.HALF_W
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    # Unterboden und Radhäuser: dunkel, damit man nirgends hindurchsieht
    rbox(-17.2, -w + 1.2, 1.7, 34.4, 2 * w - 2.4, 0.4, dark, bevel=0.1, name="floor")
    for wx in (rx, fx):
        cyl_axis("y", (wx, az), -w + 1.3, AR + 0.1, 2 * w - 3.4, mat("arch", "#07080a", rough=0.95), bevel=0,
                 verts=96, name="liner")
        for sd in (1, -1):
            wheel(wx, az, w - 0.12, R, 2.3, sd)
    for sd in (1, -1):
        mirror(sd, w, paint, dark)
    px, pz = C["port"][0], C["port"][2]
    hit, loc, *_ = bpy.context.scene.ray_cast(dg, V(px, 30, pz), Vector((-1.0, 0.0, 0.0)))
    C["_porty"] = (loc.x - OFF[1]) if hit else w
    print("PORTHIT", round(C["_porty"], 3))
    OFF[:] = [0, 0, 0]
    return body


def garage():
    """Aufgeräumte, offene Garage: helle Wand mit der Wallbox, dahinter eine
    dunkle Wand mit Holzlamellen, Lichtlinie und Sideboard."""
    G = L["car"]["garage"]
    wt, h = G["wall"], G["h"]
    x0, y0 = G["x0"], G["y0"]
    ex = 26.0
    wall = mat("gwall", "#dfe3e8", rough=0.85)
    wall2 = mat("gwall2", "#39424e", rough=0.8)
    cap = mat("gcap", "#f4f6f8", rough=0.6)
    conc = mat("gfloor", "#aeb6bf", rough=0.32, coat=0.25)
    rbox(x0, y0, -0.3, ex - x0, ex - y0, 0.32, conc, bevel=0.15, name="gfloor")
    joint = mat("gjoint", "#949da7", rough=0.6)
    for k in (-9.3, 8.4):
        rbox(k, y0 + wt, 0.02, 0.14, ex - y0 - wt, 0.012, joint, bevel=0, name="joint")
        rbox(x0 + wt, k, 0.02, ex - x0 - wt, 0.14, 0.012, joint, bevel=0, name="joint")
    rbox(x0, y0 + wt, 0.0, wt, ex - y0 - wt, h, wall, bevel=0.2, name="wallA", top=cap)
    rbox(x0, y0, 0.0, ex - x0, wt, h, wall2, bevel=0.2, name="wallB", top=cap)
    # Sockelleisten
    skirt = mat("gskirt", "#2c333c", rough=0.6)
    rbox(x0 + wt - 0.02, y0 + wt, 0.0, 0.22, ex - y0 - wt, 0.9, skirt, bevel=0.05, name="skirt")
    # Holzlamellen auf der dunklen Wand
    wood = [mat(f"slat{i}", c, rough=0.55) for i, c in enumerate(("#b98a58", "#a97c4d", "#c29563"))]
    n = 26
    for i in range(n):
        x = -4.0 + i * 1.12
        rbox(x, y0 + wt - 0.02, 0.6, 0.62, 0.55, h - 4.6, wood[(i * 7) % 3], bevel=0.08, segs=2, name="slat")
    # Lichtlinie über die ganze Wand
    glow = mat("walllight", "#ffffff", rough=0.3, emit="#fff1d8", emit_strength=4.0)
    rbox(x0 + 2.5, y0 + wt - 0.02, h - 2.7, ex - x0 - 5.0, 0.35, 0.45, glow, bevel=0.12, name="lightbar")
    # Sideboard mit Holzplatte
    cab = mat("cab", "#e9edf1", rough=0.45, coat=0.2)
    rbox(2.0, y0 + wt + 0.5, 0.7, 20.0, 5.0, 6.2, cab, bevel=0.2, name="cab")
    rbox(1.7, y0 + wt + 0.45, 6.9, 20.6, 5.3, 0.55, wood[0], bevel=0.12, name="cabtop")
    gap = mat("cabgap", "#59636f", rough=0.7)
    for i in range(1, 4):
        rbox(2.0 + i * 5.0 - 0.06, y0 + wt + 5.44, 1.0, 0.12, 0.1, 5.6, gap, bevel=0, name="gap")
    for i in range(4):
        rbox(2.0 + i * 5.0 + 1.6, y0 + wt + 5.45, 6.0, 1.8, 0.14, 0.22, gap, bevel=0.04, name="handle")
    # zwei Reifenstapel links daneben
    tire = mat("tire", "#15171b", rough=0.75)
    for i in range(4):
        cyl_z(-15.0, y0 + wt + 4.6, 0.05 + i * 1.95, 3.3, 1.85, tire, bevel=0.5, verts=72, name="stack")
    cyl_z(-15.0, y0 + wt + 4.6, 7.86, 2.3, 0.06, mat("rim", "#c9d0d8", rough=0.22, metal=0.9), bevel=0.02, name="stackrim")
    # Stellplatz: feine helle Linien
    line = mat("floorline", "#eef2f5", rough=0.5)
    oy = L["car"]["o"][1]
    for yy in (oy - 11.2, oy + 11.2):
        rbox(-20, yy - 0.22, 0.02, 42, 0.44, 0.03, line, bevel=0, name="line")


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
    part_water()


def part_water():
    W = L["water"]
    cx, cy = W["c"]
    steel = mat("tankwhite", "#f4f6f9", rough=0.25, coat=0.6)
    frame = mat("frame", "#aab3bd", rough=0.25, metal=0.7)
    feet = mat("feet", "#5b636e", rough=0.6)
    cyl_z(cx, cy, 0, W["r"] * 0.8, W["z0"] + 0.2, feet, bevel=0.4, name="base")
    tank(cx, cy, W["r"], W["z0"], W["z1"], W["win"], steel, frame)
    # Anschlüsse oben (warm) und unten (kalt) nach hinten rechts in den Boden
    hot, cold = mat("hot", "#e0564f", rough=0.35, coat=0.3), mat("cold", "#3f86e8", rough=0.35, coat=0.3)
    brass = mat("brass", "#c9a56a", rough=0.3, metal=0.9)
    for z, m, dx in ((W["z1"] - 5.5, hot, 6.4), (W["z0"] + 4.0, cold, 3.4)):
        a = -0.62
        sx, sy = cx + (W["r"] - 0.3) * math.cos(a), cy + (W["r"] - 0.3) * math.sin(a)
        cyl_axis("x", (sy, z), sx - 0.6, 1.0, 1.7, brass, bevel=0.15, verts=32, name="fitting")
        pipe([(sx, sy, z), (sx + dx, sy, z), (sx + dx, sy, -0.5)], 0.62, m, bend=2.2)
        cyl_z(sx + dx, sy, 0.0, 1.0, 0.35, brass, bevel=0.1, verts=32, name="flange")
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
    part_heatpump()


def part_heatpump():
    P = L["hp"]
    x0, x1, y0, y1, z0, z1 = P["x0"], P["x1"], P["y0"], P["y1"], P["z0"], P["z1"]
    feet = mat("feet", "#4b5563", rough=0.6)
    for fx in (x0 + 2, x1 - 4.4):
        rbox(fx, y0 + 0.5, 0, 2.4, y1 - y0 - 1, z0 + 0.2, feet, bevel=0.35, name="foot")
    body = mat("unit", "#eef1f4", rough=0.32, coat=0.4)
    rbox(x0, y0, z0, x1 - x0, y1 - y0, z1 - z0, body, bevel=1.4, segs=6, name="unit")
    # Front in Anthrazit, bündig eingelassen
    rbox(x0 + 0.9, y1 - 0.4, z0 + 0.9, x1 - x0 - 1.8, 0.48, z1 - z0 - 1.8, mat("unitfront", "#39414c", rough=0.42, coat=0.2),
         bevel=0.9, segs=6, name="front")
    # dunkle Deckelkante oben (Design)
    rbox(x0 + 0.3, y0 + 0.3, z1 - 0.6, x1 - x0 - 0.6, y1 - y0 - 0.6, 1.2, mat("unittop", "#3a4048", rough=0.4),
         bevel=0.5, name="lid")
    F = P["fan"]
    cyl_axis("y", (F["x"], F["z"]), y1 - 0.02, F["r"] + 0.3, 0.16, holdout(), bevel=0, verts=128, name="fanhole")
    shroud = mat("shroud", "#8b96a3", rough=0.25, metal=0.7)
    tube([(F["x"] + (F["r"] + 0.6) * math.cos(t / 128 * 2 * math.pi), y1 + 0.12,
           F["z"] + (F["r"] + 0.6) * math.sin(t / 128 * 2 * math.pi)) for t in range(128)], 0.32, shroud, cyclic=True,
         name="shroud")
    # Lamellengitter vor dem Lüfter: feine waagrechte Stäbe, zum Rand kürzer
    grille = mat("grille", "#4a525d", rough=0.4, metal=0.5)
    gy = y1 + 0.62
    for k in range(-6, 7):
        dz = k * 1.08
        hw = math.sqrt(max(0.0, (F["r"] + 0.35) ** 2 - dz * dz))
        if hw > 0.6:
            tube([(F["x"] - hw, gy, F["z"] + dz), (F["x"] + hw, gy, F["z"] + dz)], 0.11, grille, name="fin")
    tube([(F["x"], gy - 0.12, F["z"] - F["r"] - 0.3), (F["x"], gy - 0.12, F["z"] + F["r"] + 0.3)], 0.16, grille, name="finv")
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
    part_battery()


def part_battery():
    B = L["bat"]
    x0, x1, y0, y1, z0, z1 = B["x0"], B["x1"], B["y0"], B["y1"], B["z0"], B["z1"]
    white = mat("bat", "#f4f6f9", rough=0.25, coat=0.5)
    dark = mat("batdark", "#1b2027", rough=0.3)
    rbox(x0 + 0.8, y0 + 0.8, 0, x1 - x0 - 1.6, y1 - y0 - 1.6, z0 + 0.3, mat("batfoot", "#4b5563", rough=0.6),
         bevel=0.3, name="foot")
    mods, gap = 3, 0.22
    mh = (z1 - z0 - 0.4) / mods
    rbox(x0 + 0.5, y0 + 0.5, z0 + 0.4, x1 - x0 - 1.0, y1 - y0 - 1.0, z1 - z0 - 1.0, dark, bevel=0.6, name="core")
    for i in range(mods):
        rbox(x0, y0, z0 + i * mh + gap / 2, x1 - x0, y1 - y0, mh - gap, white, bevel=0.55, segs=5, name="module")
    # Deckel in Dunkelgrau
    rbox(x0 + 0.2, y0 + 0.2, z1 - 0.4, x1 - x0 - 0.4, y1 - y0 - 0.4, 1.4, mat("battop", "#3a4048", rough=0.35),
         bevel=0.6, name="lid")
    # EINE Ladestands-Leiste
    R = B["bar"]
    rbox(R["x0"] - 0.7, y1 - 0.1, R["z0"] - 0.7, R["x1"] - R["x0"] + 1.4, 0.26, R["z1"] - R["z0"] + 1.4, dark,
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


def solar_array(a, b, c, d, nu, nv, cells=(3, 5), gap=0.5, **kw):
    """Feld aus nu × nv gleich großen Modulen mit feinem Alurahmen."""
    fm = mat("pvframe", "#c3ccd6", rough=0.3, metal=0.75)
    cm = mat("pvcell", "#10244c", rough=0.16, coat=1.0)
    A, eu, ev = Vector(a), Vector(b) - Vector(a), Vector(d) - Vector(a)
    lu, lv = eu.length, ev.length
    mw, mh = (lu - (nu - 1) * gap) / nu, (lv - (nv - 1) * gap) / nv
    for i in range(nu):
        for j in range(nv):
            u0, v0 = i * (mw + gap), j * (mh + gap)
            q = [tuple(A + eu * (u / lu) + ev * (v / lv)) for u, v in
                 ((u0, v0), (u0 + mw, v0), (u0 + mw, v0 + mh), (u0, v0 + mh))]
            solar_panel(*q, cells[0], cells[1], fm, cm, **kw)


def icon_pv():
    plate()
    steel = mat("leg", "#9aa3ad", rough=0.4, metal=0.6)
    for (x, y, h) in ((-14, -10, 23), (14, -10, 23), (-14, 11, 7), (14, 11, 7)):
        cyl_z(x, y, 0, 0.7, h, steel, bevel=0.2, verts=24, name="leg")
    a, b, c, d = (-17, 13, 6), (17, 13, 6), (17, -12, 25), (-17, -12, 25)
    solar_array(a, b, c, d, 3, 2, cells=(4, 6), thick=0.9, rim=0.32)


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
    group(lambda: home_house(pv=True), 0.86, (11.5, 17.5, 0))


def icon_car(present: bool):
    plate()
    I = L["icons"]["car"]
    px, py = I["post"]
    rbox(px - 1.4, py - 2.4, 0, 2.8, 4.8, 15.5, mat("post", "#2e353f", rough=0.4, metal=0.2), bevel=0.7, name="post")
    rbox(px + 1.3, py - 1.8, 7.6, 0.4, 3.6, 6.4, mat("wbwhite", "#f6f7f9", rough=0.25, coat=0.5), bevel=0.35, name="wbf")
    rbox(px + 1.6, py - 1.2, 11.8, 0.2, 2.4, 0.7, mat("wbled", "#9be7b0", emit="#3ddc84", emit_strength=3.0), bevel=0.08,
         name="wbled")
    if present:
        k, (ox, oy) = I["s"], I["o"]
        group(lambda: car(lights_on=True, roof_slot=False), k, (ox, oy, 0))
        e = I["cable"][-1]
        bezier(I["cable"], 0.5, mat("cable", "#15181d", rough=0.5), name="cable")
        cyl_axis("y", (e[0], e[2]), e[1] - 2.0, 0.62, 2.2, mat("plug", "#22272e", rough=0.35), bevel=0.18, verts=32,
                 name="plug")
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


# ================================================================ Hausszene
#
# Ein Grundstück mit allen Geräten – Kopfbild der Handy-Übersicht und der
# Wand-Ansicht. Gerendert werden vier Bilder: mit und ohne Geräte, bei Tag und
# bei Nacht. Das Frontend blendet jedes vorhandene Gerät aus dem vollen Bild
# ein (Ausschnitte in layout.json) und legt die Leitungen darüber.

def group(fn, scale, pos):
    """Baugruppe erzeugen, skalieren und in der Szene platzieren."""
    before = set(bpy.data.objects)
    fn()
    piv = bpy.data.objects.new("pivot", None)
    bpy.context.scene.collection.objects.link(piv)
    for o in set(bpy.data.objects) - before:
        if o.parent is None and o is not piv:
            o.parent = piv
    piv.scale = (scale, scale, scale)
    piv.location = V(*pos)
    return piv


def warm(name, day="#1c2530", strength=3.2):
    """Fensterglas: tags dunkel spiegelnd, nachts warm erleuchtet."""
    if NIGHT:
        return mat(name + "_n", "#7a5a34", rough=0.25, coat=0.6, emit="#ffb45c", emit_strength=strength * 0.42)
    return mat(name, day, rough=0.05, coat=1.0)


def window_y(x0, x1, z0, z1, y, bars=1, glow=3.0):
    fr = mat("winframe", "#2a3038", rough=0.5)
    rbox(x0 - 0.35, y - 0.3, z0 - 0.35, x1 - x0 + 0.7, 0.45, z1 - z0 + 0.7, fr, bevel=0.1, name="wf")
    n = bars + 1
    w = (x1 - x0 - 0.3 * bars) / n
    for i in range(n):
        rbox(x0 + i * (w + 0.3), y, z0, w, 0.22, z1 - z0, warm("glassY", strength=glow), bevel=0.04, name="wg")
    rbox(x0 - 0.6, y, z0 - 0.75, x1 - x0 + 1.2, 0.8, 0.35, mat("sillstone", "#c9cfd6", rough=0.6), bevel=0.08, name="wsill")


def window_x(y0, y1, z0, z1, x, bars=1, glow=3.0):
    fr = mat("winframe", "#2a3038", rough=0.5)
    rbox(x - 0.3, y0 - 0.35, z0 - 0.35, 0.45, y1 - y0 + 0.7, z1 - z0 + 0.7, fr, bevel=0.1, name="wf")
    n = bars + 1
    w = (y1 - y0 - 0.3 * bars) / n
    for i in range(n):
        rbox(x, y0 + i * (w + 0.3), z0, 0.22, w, z1 - z0, warm("glassX", strength=glow), bevel=0.04, name="wg")


def home_house(pv=True):
    H = HM["house"]
    x0, x1, y0, y1, h, R = H["x0"], H["x1"], H["y0"], H["y1"], H["h"], H["ridge"]
    ym = (y0 + y1) / 2
    plaster = mat("plaster", "#eceff2", rough=0.85)
    plinth = mat("plinth", "#4a525c", rough=0.8)
    # Baukörper mit Giebel als ein Prisma
    bm = bmesh.new()
    prof = [(y0, 0), (y1, 0), (y1, h), (ym, R), (y0, h)]
    A = [bm.verts.new(V(x0, y, z)) for y, z in prof]
    B = [bm.verts.new(V(x1, y, z)) for y, z in prof]
    bm.faces.new(A)
    bm.faces.new(list(reversed(B)))
    for i in range(5):
        j = (i + 1) % 5
        bm.faces.new((A[i], A[j], B[j], B[i]))
    o = obj_from_bm(bm, "house", [plaster], smooth=False)
    add_mod(o, "BEVEL", width=0.15, segments=2)
    rbox(x0 - 0.12, y0 - 0.12, 0, x1 - x0 + 0.24, y1 - y0 + 0.24, 1.5, plinth, bevel=0.1, name="plinth")
    # Holzverschalung an der Giebelseite oben
    wood = [mat(f"slat{i}", c, rough=0.6) for i, c in enumerate(("#b98a58", "#a97c4d", "#c29563"))]
    n = 23
    span = y1 - y0 - 0.6
    for i in range(n):
        yy = y0 + 0.3 + i * span / n
        yc = yy + span / n / 2
        ztop = R - (R - h) * abs(yc - ym) / ((y1 - y0) / 2) - 1.0
        rbox(x1 - 0.05, yy + 0.04, h - 3.0, 0.4, span / n - 0.08, ztop - h + 3.9, wood[(i * 5) % 3], bevel=0.06, segs=2,
             name="clad")
    # Dach: zwei Platten mit Überstand, Stehfalz
    roof = mat("roof", "#343b45", rough=0.55, metal=0.2)
    seam = mat("roofseam", "#3f4752", rough=0.5, metal=0.2)
    ov, sl = 2.0, (R - h) / ((y1 - y0) / 2)
    X0, X1 = x0 - 1.4, x1 + 1.4
    lift = 0.75
    def roofpt(x, dy, sg, up=0.0):
        """Punkt auf der Dachfläche: dy = Abstand vom First."""
        nl = math.hypot(1, sl)
        return (x, ym + sg * (dy + up * sl / nl), R + lift - dy * sl + up / nl)
    D = (y1 - y0) / 2 + ov
    for sg in (1, -1):
        bm = bmesh.new()
        top = [roofpt(X0, 0, sg, 0.5), roofpt(X1, 0, sg, 0.5), roofpt(X1, D, sg, 0.5), roofpt(X0, D, sg, 0.5)]
        bot = [roofpt(X0, 0, sg, -0.4), roofpt(X1, 0, sg, -0.4), roofpt(X1, D, sg, -0.4), roofpt(X0, D, sg, -0.4)]
        t, b = [bm.verts.new(V(*p)) for p in top], [bm.verts.new(V(*p)) for p in bot]
        bm.faces.new(t)
        bm.faces.new(list(reversed(b)))
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((t[i], b[i], b[j], t[j]))
        o = obj_from_bm(bm, "roof", [roof], smooth=False)
        add_mod(o, "BEVEL", width=0.12, segments=2)
    k = 0
    xx = X0 + 1.2
    while xx < X1 - 0.6:
        tube([roofpt(xx, 0.3, 1, 0.55), roofpt(xx, D - 0.1, 1, 0.55)], 0.11, seam, name="fold")
        xx += 2.05
        k += 1
    tube([roofpt(X0, 0, 1, 0.55), roofpt(X1, 0, 1, 0.55)], 0.42, roof, name="ridge")
    # Dachrinne und Fallrohr
    zinc = mat("zinc", "#8a95a1", rough=0.35, metal=0.8)
    g = roofpt(0, D, 1, -0.1)
    tube([(X0, g[1] + 0.35, g[2]), (X1, g[1] + 0.35, g[2])], 0.48, zinc, name="gutter")
    pipe([(x0 + 0.9, g[1] + 0.3, g[2]), (x0 + 0.9, y1 + 0.5, g[2] - 1.6), (x0 + 0.9, y1 + 0.5, 0)], 0.3, zinc, bend=0.8)
    # Solarfeld: 6 × 2 Module, parallel zum Dach
    if pv:
        a, b = roofpt(x0 + 2.0, D - 2.6, 1, 1.0), roofpt(x1 - 2.0, D - 2.6, 1, 1.0)
        c, d = roofpt(x1 - 2.0, 2.2, 1, 1.0), roofpt(x0 + 2.0, 2.2, 1, 1.0)
        solar_array(a, b, c, d, 6, 2, cells=(3, 4), gap=0.4, thick=0.35, rim=0.26)
    # Fassade vorn: Fenster, Haustür mit Vordach und Licht
    window_y(-31.0, -23.0, 6.5, 14.5, y1)
    window_y(-19.5, -11.5, 6.5, 14.5, y1, glow=2.2)
    rbox(-7.6, y1 - 0.3, 0.2, 6.2, 0.5, 14.2, mat("doorframe", "#2a3038", rough=0.5), bevel=0.1, name="doorframe")
    rbox(-7.1, y1 - 0.1, 0.4, 3.8, 0.45, 13.5, wood[1], bevel=0.1, name="door")
    rbox(-3.0, y1 - 0.1, 0.4, 1.2, 0.4, 13.5, warm("glassY", strength=2.6), bevel=0.05, name="doorlight")
    tube([(-3.9, y1 + 0.75, 5), (-3.9, y1 + 0.75, 9.5)], 0.14, zinc, name="doorhandle")
    rbox(-8.4, y1, 15.2, 7.8, 3.6, 0.5, mat("canopy", "#2a3038", rough=0.5), bevel=0.12, name="canopy")
    rbox(-8.2, y1, 0, 7.4, 3.4, 0.55, mat("step", "#b9c0c8", rough=0.75), bevel=0.12, name="step")
    # Giebelfenster oben
    window_x(ym - 4.0, ym + 4.0, h - 0.6, h + 7.0, x1 + 0.4, glow=2.6)
    # Hausanschluss/Wechselrichter an der Ecke
    hx, hy, hz = HM["hub"]
    rbox(hx - 1.7, y1 - 0.05, hz - 2.6, 3.4, 1.1, 5.2, mat("inv", "#f6f7f9", rough=0.3, coat=0.4), bevel=0.3, name="inv")
    rbox(hx - 1.0, y1 + 1.02, hz + 0.6, 2.0, 0.12, 1.0, mat("invd", "#11161d", rough=0.2), bevel=0.08, name="invd")
    rbox(hx - 0.35, y1 + 1.02, hz - 1.6, 0.7, 0.1, 0.18, mat("invled", "#7ee2a8", emit="#3ddc84", emit_strength=4), bevel=0.03,
         name="invled")


def home_annex():
    """Technikraum mit Glasfront und Flachdach (Dachkante, Kies)."""
    A = HM["annex"]
    x0, x1, y0, y1, h = A["x0"], A["x1"], A["y0"], A["y1"], A["h"]
    plaster = mat("plaster", "#eceff2", rough=0.85)
    fr = mat("winframe", "#2a3038", rough=0.5)
    inner = mat("inner", "#dfe4e9", rough=0.9)
    rbox(x0, y0, 0, x1 - x0, 0.8, h, plaster, bevel=0.1, name="aback")
    rbox(x0, y0, 0, x1 - x0, y1 - y0, 0.5, mat("afloor", "#9aa3ad", rough=0.5), bevel=0.1, name="afloor")
    rbox(x0 + 0.02, y0 + 0.8, 0.5, 0.2, y1 - y0 - 0.8, h - 0.5, inner, bevel=0, name="ainner")
    # Pfosten und Riegel
    for (x, y) in ((x0 + 0.1, y1 - 0.8), (x1 - 0.8, y1 - 0.8), (x1 - 0.8, y0)):
        rbox(x, y, 0, 0.8, 0.8, h, fr, bevel=0.08, name="apost")
    rbox(x0, y1 - 0.8, 0, x1 - x0, 0.8, 0.9, fr, bevel=0.08, name="asill")
    rbox(x1 - 0.8, y0, 0, 0.8, y1 - y0, 0.9, fr, bevel=0.08, name="asill2")
    # Flachdach mit umlaufender Kante
    roof = mat("aroof", "#343b45", rough=0.55, metal=0.2)
    ex = 1.2
    rbox(x0, y0, h, x1 - x0 + ex, y1 - y0 + ex, 1.5, roof, bevel=0.15, name="aroof")
    rbox(x0 + 0.2, y0 + 0.7, h + 1.3, x1 - x0 + ex - 1.0, y1 - y0 + ex - 1.4, 0.3, mat("gravel", "#9ea7b1", rough=0.95), bevel=0.05,
         name="gravel")
    # Lichtband unter der Decke
    rbox(x0 + 2, y0 + 1.4, h - 0.5, x1 - x0 - 4, 0.5, 0.3,
         mat("astrip", "#ffffff", emit="#ffe3b8", emit_strength=14.0 if NIGHT else 5.0), bevel=0.05, name="astrip")
    d = bpy.data.lights.new("annex", "AREA")
    d.energy = 1500 if NIGHT else 900
    d.color = hexcol("#ffd9a3" if NIGHT else "#fff6ea")[:3]
    d.size = 14
    o = bpy.data.objects.new("annex", d)
    bpy.context.scene.collection.objects.link(o)
    o.location = V((x0 + x1) / 2, (y0 + y1) / 2 + 3, h - 0.6)


def tree(x, y, h=15.0, r=5.0, seed=1):
    """Baum: schmaler Stamm, Krone aus verschmolzenen, verrauschten Kugeln."""
    import random
    rnd = random.Random(seed)
    cyl_z(x, y, 0, 0.55, h - r, mat("trunk", "#6d5441", rough=0.9), bevel=0.1, verts=20, name="trunk")
    leaf = mat(f"leaf{seed % 2}", "#4f8a4b" if seed % 2 else "#5f9a50", rough=0.8)
    bm = bmesh.new()
    for i in range(7):
        k = 1.0 if i == 0 else 0.62
        ox, oy, oz = (0, 0, 0) if i == 0 else (rnd.uniform(-.55, .55) * r, rnd.uniform(-.55, .55) * r, rnd.uniform(-.45, .6) * r)
        tmp = bmesh.ops.create_icosphere(bm, subdivisions=4, radius=r * k * rnd.uniform(0.85, 1.05))
        for v in tmp["verts"]:
            v.co = V(x + ox + v.co.y, y + oy + v.co.x, h - r * 0.4 + oz + v.co.z)
    o = obj_from_bm(bm, "crown", [leaf], smooth=True)
    add_mod(o, "REMESH", mode="VOXEL", voxel_size=0.32)
    tex = bpy.data.textures.new("lv", "CLOUDS")
    tex.noise_scale = 1.1
    dm = add_mod(o, "DISPLACE", strength=0.9, mid_level=0.5)
    dm.texture = tex


def hedge(x0, y0, x1, y1, h=4.5, w=2.6):
    o = rbox(x0, y0, 0, max(w, x1 - x0), max(w, y1 - y0), h, mat("hedge", "#4c7f49", rough=0.85), bevel=0.7, name="hedge")
    o.modifiers.clear()
    add_mod(o, "REMESH", mode="VOXEL", voxel_size=0.3)
    tex = bpy.data.textures.new("hv", "CLOUDS")
    tex.noise_scale = 0.9
    dm = add_mod(o, "DISPLACE", strength=0.8, mid_level=0.5)
    dm.texture = tex


def home_ground():
    T2 = HM["T"]
    rbox(-T2, -T2, -6, 2 * T2, 2 * T2, 6, plate_mat(T2), bevel=0.8, name="plate")
    lawn = calm_reflection(mat("lawn", "#86ad62", rough=0.95))
    rbox(-T2 + 1.6, -T2 + 1.6, -0.2, 2 * T2 - 3.2, 2 * T2 - 3.2, 0.32, lawn, bevel=0.3, name="lawn")
    pave = mat("pave", "#b7bec6", rough=0.7)
    joint = mat("pavejoint", "#98a1ab", rough=0.8)
    # Einfahrt bis zur Plattenkante, Weg zur Tür, Kiesbett für die Wärmepumpe
    rbox(-32, 8.5, 0.0, T2 + 30.4, 17.5, 0.3, pave, bevel=0.1, name="drive")
    for i in range(1, 14):
        rbox(-32 + i * 5.05, 8.7, 0.28, 0.12, 17.1, 0.03, joint, bevel=0, name="dj")
    rbox(-8.2, -2.8, 0.0, 7.4, 11.6, 0.3, pave, bevel=0.1, name="path")
    rbox(-31.8, 17.2, 0.28, T2 + 30.0, 0.12, 0.03, joint, bevel=0, name="dj2")


def home_pole():
    x, y = HM["pole"]
    wood = mat("pole", "#7a828c", rough=0.5, metal=0.5)
    cyl_z(x, y, 0, 0.55, 36, wood, bevel=0.1, verts=24, name="pole")
    ins = mat("insul", "#8fd3f4", rough=0.2, coat=0.6)
    wire = mat("wire", "#2d333b", rough=0.5)
    for z, w in ((33.5, 5.0), (29.0, 4.0)):
        rbox(x - w, y - 0.3, z, 2 * w, 0.6, 0.6, wood, bevel=0.1, name="arm")
        for sx in (-w + 0.5, w - 0.5):
            cyl_z(x + sx, y, z + 0.6, 0.42, 1.3, ins, bevel=0.12, verts=20, name="ins")
            bezier([(x + sx, y, z + 1.9), (x + sx, y - 14, z - 0.5), (x + sx, y - 26, z + 1.0), (x + sx, y - 44, z + 5.0)],
                   0.13, wire, name="w")


def home_car():
    C = HM["car"]
    k, (ox, oy) = C["s"], C["o"]
    group(lambda: car(lights_on=True, roof_slot=False), k, (ox, oy, 0.3))
    # Ladesäule links hinter dem Auto, Kabel zur Ladedose
    px, py = HM["post"]
    rbox(px - 0.9, py - 1.6, 0, 1.8, 3.2, 10.5, mat("post", "#2e353f", rough=0.4, metal=0.2), bevel=0.5, name="post")
    rbox(px + 0.8, py - 1.2, 5.2, 0.3, 2.4, 4.3, mat("wbwhite", "#f6f7f9", rough=0.25, coat=0.5), bevel=0.25, name="wbf")
    rbox(px + 1.0, py - 0.8, 7.9, 0.18, 1.6, 0.5, mat("wbled", "#9be7b0", emit="#3ddc84", emit_strength=3.0), bevel=0.05,
         name="wbled")
    P = L["car"]["port"]
    e = (ox + P[0] * k, oy + (carbody.HALF_W - 0.35) * k, P[2] * k + 0.3)
    cable = mat("cable", "#15181d", rough=0.5)
    bezier([(px + 1.0, py, 5.8), (px + 4.5, py + 1.5, 0.2), (e[0] - 0.4, e[1] + 6.5, 0.2), (e[0], e[1] + 1.0, e[2])], 0.32, cable,
           name="cable")
    cyl_axis("y", (e[0], e[2]), e[1] - 0.1, 0.42, 1.3, mat("plug", "#22272e", rough=0.35), bevel=0.12, verts=24, name="plug")


def home_ac():
    """Außengerät der Klimaanlage auf dem Flachdach."""
    x, y = HM["ac"]
    z = HM["annex"]["h"] + 1.6
    for dx in (1.0, 6.4):
        rbox(x + dx, y + 0.2, z, 0.8, 3.2, 0.9, mat("feet", "#4b5563", rough=0.6), bevel=0.1, name="acf")
    rbox(x, y, z + 0.8, 8.4, 3.6, 6.2, mat("unit", "#eef1f4", rough=0.32, coat=0.4), bevel=0.4, name="acu")
    cx, cz = x + 3.2, z + 3.9
    cyl_axis("y", (cx, cz), y + 3.5, 2.5, 0.16, mat("acfan", "#1a1f26", rough=0.5), bevel=0, verts=64, name="acfan")
    gr = mat("grille", "#4a525d", rough=0.4, metal=0.5)
    for k in range(-4, 5):
        hw = math.sqrt(max(0, 2.5 ** 2 - (k * 0.56) ** 2))
        tube([(cx - hw, y + 3.75, cz + k * 0.56), (cx + hw, y + 3.75, cz + k * 0.56)], 0.07, gr, name="acg")


def scene_home(full: bool):
    home_ground()
    home_house()
    home_annex()
    home_pole()
    tree(-36.0, 1.0, h=15, r=4.0, seed=3)
    tree(35.5, 33.0, h=12, r=3.8, seed=4)
    hedge(-24, 33.5, 22, 36)
    if full:
        home_car()
        W, B, P = HM["water"], HM["battery"], HM["hp"]
        WATERGLASS[0] = True
        group(part_water, W["s"], (*W["o"], 0.5))
        WATERGLASS[0] = False
        group(part_battery, B["s"], (*B["o"], 0.5))
        x, y = P["o"]
        rbox(x - 8, y - 4.5, 0, 16.5, 8.5, 0.35, mat("pebble", "#a7afb8", rough=0.95), bevel=0.1, name="hpbed")
        group(part_heatpump, P["s"], (x, y, 0.35))
        home_ac()
    if NIGHT:
        # Wandleuchte an der Tür
        d = bpy.data.lights.new("doorlamp", "POINT")
        d.energy, d.color, d.shadow_soft_size = 900, hexcol("#ffcf94")[:3], 0.8
        o = bpy.data.objects.new("doorlamp", d)
        bpy.context.scene.collection.objects.link(o)
        o.location = V(-4.5, -1.5, 13.5)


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
    elif SCENE.startswith("home_"):
        scene_home(full="_full" in SCENE)
    elif SCENE.startswith("icon_"):
        globals()[SCENE]()
    else:
        raise SystemExit(f"unbekannte Szene {SCENE}")
    render()


main()
