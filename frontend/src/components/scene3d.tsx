/** Kleine 3D-Grundlage für die großen Gerätebilder (seit 3.6).
 *
 *  Statt jede Fläche von Hand einzufärben, werden Körper als Netz aus
 *  Flächen beschrieben (Quader, Zylinder, Loft aus Querschnitten). Jede
 *  Fläche bekommt ihre Helligkeit aus dem Winkel zum Licht (Lambert), nicht
 *  sichtbare Rückseiten fallen weg, der Rest wird von hinten nach vorn
 *  gezeichnet. So wirken gewölbte Formen wie Motorhaube, Dach oder ein
 *  runder Speicher plastisch, ohne Bilddateien und ohne WebGL.
 *
 *  Die Projektion ist dieselbe wie in FlowArt (isometrisch, 120 × 100):
 *  x läuft nach rechts vorn, y nach links vorn, z nach oben. Der Betrachter
 *  schaut aus Richtung (1, 1, 1).
 */
import type { ReactNode } from "react";

export type V3 = [number, number, number];

export const CX = 60;
export const CY = 58;

export function iso([x, y, z]: V3): [number, number] {
  return [CX + (x - y) * 0.866, CY + (x + y) * 0.5 - z];
}

export function pts(p: V3[]): string {
  return p.map((q) => iso(q).map((v) => v.toFixed(2)).join(",")).join(" ");
}

export function mix(a: V3, b: V3, t: number): V3 {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

const sub = (a: V3, b: V3): V3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const norm = (a: V3): V3 => {
  const l = Math.hypot(a[0], a[1], a[2]) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};

const VIEW: V3 = norm([1, 1, 1]);
/** Licht von links oben vorn – die linke Front ist hell, die rechte im Schatten. */
const LIGHT: V3 = norm([-0.35, 0.75, 1]);

export type Face = {
  p: V3[];
  /** Grundfarbe als #rrggbb */
  c: string;
  /** zusätzliche CSS-Klasse (Animation, Zustand) */
  cls?: string;
  /** glänzend: stärkerer Glanzpunkt (Glas, Lack) */
  gloss?: number;
  /** ohne Licht (leuchtende Flächen, Anzeigen) */
  flat?: boolean;
  /** beidseitig sichtbar (dünne Flächen) */
  both?: boolean;
  opacity?: number;
  /** Zusätzliche Tiefe beim Sortieren (+ = weiter vorn) */
  bias?: number;
};

function hex(c: string): V3 {
  const n = parseInt(c.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function normalOf(p: V3[]): V3 {
  // Newell – robust auch für leicht verbogene Vielecke
  let nx = 0, ny = 0, nz = 0;
  for (let i = 0; i < p.length; i++) {
    const a = p[i], b = p[(i + 1) % p.length];
    nx += (a[1] - b[1]) * (a[2] + b[2]);
    ny += (a[2] - b[2]) * (a[0] + b[0]);
    nz += (a[0] - b[0]) * (a[1] + b[1]);
  }
  return norm([nx, ny, nz]);
}

function shade(f: Face, n: V3): string {
  const [r, g, b] = hex(f.c);
  if (f.flat) return f.c;
  const lam = Math.max(0, dot(n, LIGHT));
  const k = 0.7 + 0.38 * lam;
  // Glanz: Halbvektor zwischen Licht und Blick
  const h = norm([LIGHT[0] + VIEW[0], LIGHT[1] + VIEW[1], LIGHT[2] + VIEW[2]]);
  const spec = (f.gloss ?? 0.12) * Math.pow(Math.max(0, dot(n, h)), 18) * 255;
  const ch = (v: number) => Math.max(0, Math.min(255, Math.round(v * k + spec)));
  return `rgb(${ch(r)},${ch(g)},${ch(b)})`;
}

/** Flächen sortieren, Rückseiten weglassen, als Polygone ausgeben. */
export function Mesh({ faces, className }: { faces: Face[]; className?: string }) {
  const out: { d: number; el: ReactNode }[] = [];
  faces.forEach((f, i) => {
    if (f.p.length < 3) return;
    const n = normalOf(f.p);
    let facing = dot(n, VIEW);
    if (f.both && facing < 0) facing = -facing;
    if (facing <= 0.002) return;
    const nn: V3 = dot(n, VIEW) < 0 ? [-n[0], -n[1], -n[2]] : n;
    let d = 0;
    for (const q of f.p) d += q[0] + q[1] + q[2];
    d = d / f.p.length + (f.bias ?? 0);
    const fill = shade(f, nn);
    out.push({
      d,
      el: <polygon key={i} points={pts(f.p)} fill={fill} stroke={fill} strokeWidth={0.12} strokeLinejoin="round"
                   className={f.cls} opacity={f.opacity} />,
    });
  });
  out.sort((a, b) => a.d - b.d);
  return <g className={className}>{out.map((o) => o.el)}</g>;
}

/* ------------------------------------------------------------ Grundkörper */

export function box(x: number, y: number, z: number, dx: number, dy: number, dz: number, c: string,
                    extra: Partial<Face> = {}): Face[] {
  const X = x + dx, Y = y + dy, Z = z + dz;
  const f = (p: V3[]): Face => ({ p, c, ...extra });
  return [
    f([[x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]]),   // oben
    f([[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]]),   // vorn links (y max)
    f([[X, y, z], [X, y, Z], [X, Y, Z], [X, Y, z]]),   // vorn rechts (x max)
    f([[x, y, z], [x, y, Z], [X, y, Z], [X, y, z]]),   // hinten
    f([[x, y, z], [x, Y, z], [x, Y, Z], [x, y, Z]]),   // links hinten
    f([[x, y, z], [X, y, z], [X, Y, z], [x, Y, z]]),   // unten
  ].map((q) => ({ ...q, p: windOut(q.p, [x + dx / 2, y + dy / 2, z + dz / 2]) }));
}

/** Eckpunkte so drehen, dass die Normale vom Mittelpunkt weg zeigt. */
export function windOut(p: V3[], center: V3): V3[] {
  const n = normalOf(p);
  const c = p.reduce<V3>((a, q) => [a[0] + q[0] / p.length, a[1] + q[1] / p.length, a[2] + q[2] / p.length], [0, 0, 0]);
  return dot(n, sub(c, center)) < 0 ? [...p].reverse() : p;
}

/** Abgerundeter Quader (Kanten mit Fase), wirkt weicher als ein Kasten. */
export function softBox(x: number, y: number, z: number, dx: number, dy: number, dz: number, r: number, c: string,
                        extra: Partial<Face> = {}): Face[] {
  // Loft entlang x aus achteckigen Querschnitten (y/z), Enden als Deckel
  const ring = (xx: number, inset: number): V3[] => {
    const y0 = y + inset, y1 = y + dy - inset, z0 = z + inset, z1 = z + dz - inset, rr = Math.max(0, r - inset);
    return [
      [xx, y0 + rr, z0], [xx, y1 - rr, z0], [xx, y1, z0 + rr], [xx, y1, z1 - rr],
      [xx, y1 - rr, z1], [xx, y0 + rr, z1], [xx, y0, z1 - rr], [xx, y0, z0 + rr],
    ];
  };
  const a0 = ring(x, r * 0.6), a1 = ring(x + r * 0.6, 0), b1 = ring(x + dx - r * 0.6, 0), b0 = ring(x + dx, r * 0.6);
  const faces: Face[] = [...band(a0, a1, c, extra), ...band(a1, b1, c, extra), ...band(b1, b0, c, extra)];
  faces.push({ p: [...a0].reverse(), c, ...extra });
  faces.push({ p: b0, c, ...extra });
  const center: V3 = [x + dx / 2, y + dy / 2, z + dz / 2];
  return faces.map((f) => ({ ...f, p: windOut(f.p, center) }));
}

/** Flächen zwischen zwei gleich langen, geschlossenen Ringen. */
export function band(a: V3[], b: V3[], c: string | ((k: number, p: V3[]) => string | Partial<Face>),
                     extra: Partial<Face> = {}): Face[] {
  const out: Face[] = [];
  for (let k = 0; k < a.length; k++) {
    const k2 = (k + 1) % a.length;
    const p: V3[] = [a[k], a[k2], b[k2], b[k]];
    const r = typeof c === "function" ? c(k, p) : c;
    if (typeof r === "string") out.push({ p, c: r, ...extra });
    else out.push({ p, c: "#888888", ...extra, ...r });
  }
  return out;
}

/** Senkrechter Zylinder (Achse z). */
export function cylinder(cx: number, cy: number, z0: number, r: number, h: number, c: string, n = 32,
                         extra: Partial<Face> & { top?: string } = {}): Face[] {
  const ring = (z: number): V3[] => Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a), z] as V3;
  });
  const lo = ring(z0), hi = ring(z0 + h);
  const faces = band(lo, hi, c, extra).map((f) => ({ ...f, p: windOut(f.p, [cx, cy, z0 + h / 2]) }));
  faces.push({ p: windOut(hi, [cx, cy, z0]), c: extra.top ?? c, ...extra });
  return faces;
}

/** Zylinder mit Achse y (Räder, Ventilator von vorn). */
export function cylinderY(cx: number, y0: number, cz: number, r: number, w: number, c: string, n = 28,
                          extra: Partial<Face> & { cap?: string } = {}): Face[] {
  const ring = (y: number): V3[] => Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    return [cx + r * Math.cos(a), y, cz + r * Math.sin(a)] as V3;
  });
  const a = ring(y0), b = ring(y0 + w);
  const faces = band(a, b, c, extra).map((f) => ({ ...f, p: windOut(f.p, [cx, y0 + w / 2, cz]) }));
  faces.push({ p: windOut(b, [cx, y0, cz]), c: extra.cap ?? c, ...extra });
  faces.push({ p: windOut(a, [cx, y0 + w, cz]), c: extra.cap ?? c, ...extra });
  return faces;
}

/** Kreis als Fläche in der Ebene y = const. */
export function discY(cx: number, y: number, cz: number, r: number, c: string, n = 28, extra: Partial<Face> = {}): Face {
  const p: V3[] = Array.from({ length: n }, (_, i) => {
    const a = -(i / n) * Math.PI * 2;
    return [cx + r * Math.cos(a), y, cz + r * Math.sin(a)];
  });
  return { p, c, both: true, ...extra };
}

/** SVG-Transformation für flache Inhalte auf einer Ebene:
 *  "y" = linke Front (y const, u entlang x), "x" = rechte Front (x const,
 *  u entlang −y), "z" = Deckel. Lokale Einheit = 1, v zeigt nach unten. */
export function planeMatrix(plane: "x" | "y", origin: V3): string {
  const [ox, oy] = iso(origin);
  if (plane === "y") return `matrix(0.866 0.5 0 1 ${ox.toFixed(2)} ${oy.toFixed(2)})`;
  return `matrix(0.866 -0.5 0 1 ${ox.toFixed(2)} ${oy.toFixed(2)})`;
}

/** Weicher, runder Schatten auf dem Boden. */
export function GroundShadow({ x0, x1, y0, y1, id, opacity = 0.28 }: {
  x0: number; x1: number; y0: number; y1: number; id: string; opacity?: number;
}) {
  return (
    <g>
      <defs>
        <filter id={`gs${id}`} x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="1.6" />
        </filter>
      </defs>
      <polygon points={pts([[x0, y0, 0.1], [x1, y0, 0.1], [x1, y1, 0.1], [x0, y1, 0.1]])}
               fill="#0b1220" opacity={opacity} filter={`url(#gs${id})`} />
    </g>
  );
}

/** Farbe für eine Wassertemperatur: kalt blau, lauwarm violett, heiß rot-orange. */
export function waterColor(temp: number | null): string {
  if (temp == null) return "#9fb3c8";
  const stops: [number, V3][] = [[15, [70, 140, 230]], [35, [120, 120, 220]], [50, [232, 120, 90]], [65, [235, 80, 60]], [80, [220, 45, 45]]];
  let a = stops[0], b = stops[stops.length - 1];
  for (let i = 0; i < stops.length - 1; i++) {
    if (temp >= stops[i][0] && temp <= stops[i + 1][0]) { a = stops[i]; b = stops[i + 1]; break; }
  }
  if (temp < stops[0][0]) b = a;
  if (temp > b[0]) a = b;
  const t = b[0] === a[0] ? 0 : (temp - a[0]) / (b[0] - a[0]);
  const c = a[1].map((v, i) => Math.round(v + (b[1][i] - v) * t));
  return "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
}

export { sub, cross, dot, norm };
