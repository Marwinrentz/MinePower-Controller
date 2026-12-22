"""E-Auto (neutral, ohne Marke) als eine durchgehende, glatte Fläche.

Die Karosserie ist ein dichtes Loft: Für jede Station x (Bug = +x) beschreiben
wenige weich interpolierte Kurven den Querschnitt (Schweller, größte Breite,
Schulter, Dachkante, Dachmitte). Fenster, Lichter, Fugen und Radläufe sind
keine aufgesetzten Teile, sondern Abstandsfelder, die als Vertex-Attribute im
Netz liegen; der Shader schneidet daran kantenscharf um. So sitzt alles exakt
auf dem Blech, und nichts kann flimmern oder abstehen.

Maße in MinePower-Einheiten: Länge 40, Breite 16, Höhe rund 13,5.
"""
from __future__ import annotations

import math

import bpy
import numpy as np

HALF_W = 7.75
NOSE, TAIL = 20.2, -20.2


def curve(xs, ys):
    """Monotone kubische Interpolation (PCHIP) – überschwingt nie."""
    x, y = np.array(xs, float), np.array(ys, float)
    o = np.argsort(x)
    x, y = x[o], y[o]
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    m = np.zeros_like(y)
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]

    def f(q):
        q = np.clip(np.asarray(q, float), x[0], x[-1])
        i = np.clip(np.searchsorted(x, q) - 1, 0, len(x) - 2)
        t = (q - x[i]) / h[i]
        return ((2 * t**3 - 3 * t**2 + 1) * y[i] + (t**3 - 2 * t**2 + t) * h[i] * m[i]
                + (-2 * t**3 + 3 * t**2) * y[i + 1] + (t**3 - t**2) * h[i] * m[i + 1])
    return f


# Seitenlinie: Mitte oben (Haube → Scheibe → Dach → Heck)
Z_TOP = curve([20.2, 19.2, 17.5, 14.0, 10.6, 9.0, 6.0, 3.0, 0.0, -3.5, -7.0, -11.0, -15.0, -18.2, -19.6, -20.2],
              [6.9, 7.5, 8.0, 8.65, 9.15, 9.75, 11.55, 12.95, 13.5, 13.62, 13.4, 12.6, 11.2, 9.95, 9.5, 9.2])
# Schulterlinie (Unterkante Fenster)
Z_SH = curve([20.2, 18.0, 13.0, 7.0, 0.0, -8.0, -14.0, -18.0, -20.2],
             [6.4, 7.15, 7.95, 8.45, 8.75, 9.0, 9.15, 9.05, 8.7])
# Dachkante: Höhe unter der Dachmitte und halbe Breite
D_EDGE = curve([20.2, 14.0, 10.0, 7.0, 3.0, -4.0, -10.0, -15.0, -18.0, -20.2],
               [0.25, 0.32, 0.38, 0.62, 0.8, 0.85, 0.75, 0.55, 0.35, 0.3])
W_EDGE = curve([20.2, 14.0, 10.0, 7.0, 3.0, -4.0, -10.0, -15.0, -18.0, -20.2],
               [5.9, 6.1, 6.15, 5.85, 5.4, 5.25, 5.1, 5.2, 5.6, 5.9])
# Schweller steigt zu den Enden an
Z_SILL = curve([20.2, 17.0, 12.0, -12.0, -17.0, -20.2], [2.5, 2.05, 1.8, 1.8, 2.2, 3.0])

U_KEYS = np.array([0.0, 0.10, 0.24, 0.38, 0.46, 0.60, 0.74, 0.80, 0.90, 1.0])
U_SH, U_EDGE = 0.46, 0.74


def plan(x):
    """Draufsicht: gerade Flanken, stark gerundete Ecken (Superellipse)."""
    a = np.abs(x)
    n = 2.7
    t = np.clip((a - 14.6) / (20.2 - 14.6), 0, 1)
    end = (1 - t**n) ** (1 / n)
    waist = 1 - 0.022 * np.exp(-((x + 0.5) / 7.0) ** 2)
    return end * waist


def build(lights_on, wheels, wheel_z, arch_r, port, soc=None, holdout=True, name="carbody", off=(0, 0)):
    nx, nu = 560, 150
    # Stationen: an den Enden viel dichter
    s = np.linspace(-1, 1, nx)
    xs = np.sign(s) * (1 - (1 - np.abs(s)) ** 1.9) * 20.2
    us = np.linspace(0, 1, nu)
    X, U = np.meshgrid(xs, us, indexing="ij")
    P = plan(xs)
    zt, zs, zb = Z_TOP(xs), Z_SH(xs), Z_SILL(xs)
    ze, we = zt - D_EDGE(xs), W_EDGE(xs)
    Y, Z = np.zeros_like(X), np.zeros_like(X)
    for i in range(nx):
        W = HALF_W
        zm = zb[i] + (zs[i] - zb[i]) * 0.55
        gh = ze[i] - zs[i]
        k = np.clip(gh / 2.5, 0, 1)
        ysh = W - 0.42
        yk = np.array([W - 1.15, W - 0.42, W - 0.02, W - 0.10, ysh,
                       ysh + (we[i] - ysh) * (0.40 + 0.06 * k), we[i],
                       we[i] - 0.55 - 0.4 * k, we[i] * 0.52, 0.0])
        zk = np.array([zb[i], zb[i] + 0.75, zm, zs[i] - 0.62, zs[i],
                       zs[i] + gh * 0.52, ze[i],
                       ze[i] + (zt[i] - ze[i]) * 0.42, ze[i] + (zt[i] - ze[i]) * 0.84, zt[i]])
        zk = np.maximum.accumulate(zk + np.arange(10) * 1e-5)
        Y[i], Z[i] = curve(U_KEYS, yk)(us), curve(U_KEYS, zk)(us)
    # Ausgestellte Kotflügel um die Radläufe, Sicke in der Tür
    for wx in wheels:
        d = np.hypot(X - wx, Z - wheel_z)
        fl = 0.36 * np.exp(-((d - arch_r - 0.35) / 1.25) ** 2) * np.clip((U_SH - U) / 0.1, 0, 1)
        Y += fl
    mid = np.exp(-((Z - 4.1) / 0.85) ** 2) * np.exp(-((X + 0.1) / 6.8) ** 4) * (U < U_SH)
    Y -= 0.30 * mid
    Y *= P[:, None]
    # Bug und Heck: oben zurückgeneigt, unten eingezogen
    nose = np.clip((X - 13.5) / 6.7, 0, 1) ** 2
    tail = np.clip((-X - 13.5) / 6.7, 0, 1) ** 2
    Xd = X - nose * (0.10 * np.clip(Z - 5.2, 0, 9) ** 1.6 + 0.16 * np.clip(4.2 - Z, 0, 9) ** 1.5)
    Xd = Xd + tail * (0.05 * np.clip(Z - 7.5, 0, 9) ** 1.6 + 0.30 * np.clip(5.0 - Z, 0, 9) ** 1.35)

    X = Xd      # ab hier zählt die fertige Form (sonst säßen Radläufe versetzt)

    # Bogenlänge im Querschnitt ab Schulter bzw. Dachkante (für gleich breite Rahmen)
    ds = np.hypot(np.diff(Y, axis=1), np.diff(Z, axis=1))
    arc = np.concatenate([np.zeros((nx, 1)), np.cumsum(ds, axis=1)], axis=1)
    def at(u0):
        j = int(round(u0 * (nu - 1)))
        return arc[:, j:j + 1]
    s_sh, s_ed = arc - at(U_SH), arc - at(U_EDGE)

    def smin(*a, k=0.45):
        """Weiches Minimum: Schnitt von Halbräumen mit runden Ecken."""
        a = np.stack(np.broadcast_arrays(*a))
        return -k * np.log(np.sum(np.exp(-np.clip(a / k, -60, 60)), axis=0))

    m = {}
    # Seitenscheiben: vorn an der A-Säule spitz, hinten auslaufend
    side = smin(s_sh - 0.12, -s_ed - 0.42, 9.0 - X, X + 15.4, k=0.22)
    # Front-, Dach- und Heckscheibe in einem Zug (Glasdach) mit schmalen Stegen
    ws = smin(s_ed - 0.40, 9.35 - X - 0.028 * Y**2 * 0.8, X - 2.95, k=0.25)
    roof = smin(s_ed - 0.55, 2.45 - X, X + 9.0, k=0.25)
    rear = smin(s_ed - 0.55, -9.6 - X, X + 16.9 - 0.02 * Y**2, k=0.30)
    m["glass"] = np.maximum.reduce([side, ws, roof, rear])
    bp = 0.42 - np.abs(X + 3.0 + 0.16 * (Z - 9))
    m["pillar"] = np.minimum(bp, side)
    # Ladestand: schmale Öffnung im Glasdach, folgt genau der Wölbung
    if soc:
        cx, hx = (soc["x0"] + soc["x1"]) / 2, (soc["x1"] - soc["x0"]) / 2
        m["soc"] = smin(hx - np.abs(X - cx), soc["y1"] - np.abs(Y), k=0.12)
        m["socrim"] = m["soc"] + 0.22
    # Lichtband vorn, darunter die Scheinwerfer; Lufteinlass unten
    front = X > 12
    zl = 6.45 - 0.02 * (np.abs(Y) - 3) ** 2 * 0.3
    band = np.where(front, np.minimum(0.62 - np.abs(Z - zl), X - 16.2 + 0.0 * Y), -9)
    m["band"] = band
    drl = np.where(front, np.minimum(0.13 - np.abs(Z - zl - 0.26), X - 16.6), -9)
    proj = np.where(front, smin(0.30 - np.abs(Z - zl + 0.20), 0.95 - np.abs(np.abs(Y) - 5.55), k=0.08), -9)
    m["lamp"] = np.maximum(drl, proj)
    m["intake"] = np.where(front, smin(0.62 - np.abs(Z - 3.35), 4.7 - np.abs(Y), k=0.18), -9)
    # Rücklicht als schmales Band um die Ecke
    m["rear"] = np.where(X < -12, np.minimum(0.24 - np.abs(Z - 8.25), -X - 17.3), -9)
    # Fugen (Türen, Haube, Stoßfänger, Ladeklappe, Griffe)
    low = U < U_SH + 0.02
    def line(d, on):
        return np.where(on, 0.055 - np.abs(d), -9)
    zlo = Z > 2.95
    seam = [line(X - 6.3 + 0.05 * (Z - 6) ** 2 * 0.3, low & zlo), line(X + 3.1 + 0.02 * (Z - 6), low & zlo)]
    rear_door = X + 10.6 - 0.32 * np.clip(6.8 - Z, 0, 9) ** 1.25 * 0 - np.where(Z < 7.6, (7.6 - Z) * 0.62, 0) + 1.4
    seam.append(line(rear_door * 0.85, low & zlo & (X > -13)))
    seam.append(line(Z - 2.95, low & (X < 6.3) & (X > -8.0)))
    hood = smin(s_ed + 0.25, 16.9 - X - 0.03 * Y**2, X - 9.6, k=0.7)
    seam.append(line(hood, X > 9.4))
    seam.append(line(X - 16.1 - 0.12 * (Z - 5), low & (Z < 6.6) & (Z > 2.4)))
    px, pz = port[0], port[2]
    pq = 0.95 - ((np.abs(X - px) / 1.0) ** 4 + (np.abs(Z - pz) / 0.8) ** 4) ** 0.25
    seam.append(line(pq, low))
    for hx in (-8.6, 0.6):
        hq = smin(0.95 - np.abs(X - hx - 0.9), 0.17 - np.abs(Z - 7.55), k=0.05)
        seam.append(np.where(low, 0.05 - np.abs(hq), -9))
    m["seam"] = np.maximum.reduce(seam)
    # Radläufe (ausgeschnitten) mit schmaler dunkler Lippe, Schweller dunkel
    da = np.minimum.reduce([np.hypot(X - wx, Z - wheel_z) for wx in wheels])
    m["cut"] = np.where(low, arch_r - da, -9)
    m["lip"] = np.where(low, arch_r + 0.34 - da, -9)
    m["clad"] = np.where(low, (Z_SILL(X) + 0.62) - Z, -9)

    # --- Netz: linke und rechte Hälfte aneinander -------------------------
    def half(sg):
        return np.stack([Xd, sg * Y, Z], axis=-1)
    full = np.concatenate([half(1), half(-1)[:, ::-1][:, 1:]], axis=1)
    nv = full.shape[1]
    pts = full.reshape(-1, 3)
    co = np.empty_like(pts)
    co[:, 0], co[:, 1], co[:, 2] = pts[:, 1] + off[1], pts[:, 0] + off[0], pts[:, 2]
    i, j = np.meshgrid(np.arange(nx - 1), np.arange(nv - 1), indexing="ij")
    a = (i * nv + j).ravel()
    faces = np.stack([a, a + nv, a + nv + 1, a + 1], axis=1)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], faces.tolist())
    for k, v in m.items():
        vv = np.concatenate([v, v[:, ::-1][:, 1:]], axis=1).reshape(-1).astype(np.float32)
        at_ = me.attributes.new("m_" + k, "FLOAT", "POINT")
        at_.data.foreach_set("value", np.clip(vv, -5, 5))
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.update()
    o = bpy.data.objects.new(name, me)
    me.materials.append(paint_material(lights_on, bool(soc), holdout))
    bpy.context.scene.collection.objects.link(o)
    return o


def _hex(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c], 1)


def paint_material(lights_on, soc=False, holdout=True):
    """Ein Material, das anhand der Abstandsfelder umschaltet."""
    m = bpy.data.materials.new("carpaint_on" if lights_on else "carpaint_off")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, K = nt.nodes, nt.links

    def bsdf(color, rough, metal=0.0, coat=0.0, emit=None, strength=0.0):
        b = N.new("ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = _hex(color)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.03
        if emit:
            b.inputs["Emission Color"].default_value = _hex(emit)
            b.inputs["Emission Strength"].default_value = strength
        return b.outputs[0]

    def mask(key, soft=0.035):
        a = N.new("ShaderNodeAttribute")
        a.attribute_name = "m_" + key
        r = N.new("ShaderNodeMapRange")
        r.inputs["From Min"].default_value = -soft
        r.inputs["From Max"].default_value = soft
        K.new(a.outputs["Fac"], r.inputs["Value"])
        return r.outputs[0]

    def over(base, top, key, soft=0.035):
        x = N.new("ShaderNodeMixShader")
        K.new(mask(key, soft), x.inputs[0])
        K.new(base, x.inputs[1])
        K.new(top, x.inputs[2])
        return x.outputs[0]

    sh = bsdf("#e9edf2", 0.30, metal=0.12, coat=1.0)
    sh = over(sh, bsdf("#59626d", 0.6), "seam", 0.05)
    sh = over(sh, bsdf("#1a1e24", 0.55), "clad")
    sh = over(sh, bsdf("#1a1e24", 0.55), "lip")
    sh = over(sh, bsdf("#0d1117", 0.06, coat=1.0), "glass")
    sh = over(sh, bsdf("#05070a", 0.22, coat=0.6), "pillar")
    sh = over(sh, bsdf("#0c0f14", 0.12, coat=1.0), "band")
    sh = over(sh, bsdf("#0c0f14", 0.6), "intake")
    sh = over(sh, bsdf("#ffffff", 0.2, emit="#eef5ff", strength=5.0) if lights_on
              else bsdf("#c3cbd5", 0.12, metal=0.3, coat=1.0), "lamp")
    sh = over(sh, bsdf("#ff2f3a", 0.2, emit="#ff2430", strength=2.4) if lights_on
              else bsdf("#7d1f27", 0.15, coat=1.0), "rear")
    sh = over(sh, N.new("ShaderNodeBsdfTransparent").outputs[0], "cut", 0.02)
    if soc:
        sh = over(sh, bsdf("#2b333d", 0.3, metal=0.4), "socrim", 0.03)
        sh = over(sh, N.new("ShaderNodeHoldout").outputs[0] if holdout else bsdf("#0d1117", 0.1, coat=1.0), "soc", 0.02)
    out = N.new("ShaderNodeOutputMaterial")
    K.new(sh, out.inputs["Surface"])
    return m
