/** Große Gerätebilder für die Detailseiten (Auto, Warmwasser, Wärmepumpe,
 *  Klima, Speicher) – seit 3.6.
 *
 *  Das Gerät selbst ist ein in Blender vorgerendertes Bild (tools/render,
 *  weiches Licht, echte Schatten). Darüber liegen live gezeichnete Ebenen in
 *  derselben isometrischen Projektion, damit man den Zustand sieht:
 *  - Auto: Ladestand als Leuchtleiste im Schweller und auf der Wallbox, beim
 *    Laden fließt Strom durchs Kabel und die Ladedose leuchtet grün.
 *  - Warmwasser: Sichtfenster in den Speicher, Füllhöhe und Farbe folgen der
 *    Temperatur, der Heizstab glüht und Bläschen steigen auf.
 *  - Wärmepumpe: Ventilator dreht, Vor- und Rücklauf strömen, der
 *    Pufferspeicher zeigt seine Temperatur.
 *  - Klima: warme oder kalte Luft strömt, Anzeige und Thermometer zeigen
 *    Raum- und Solltemperatur.
 *  - Speicher: Module füllen sich mit dem Ladestand, Strom fließt hinein
 *    oder heraus.
 *
 *  Die Projektion: (x, y, z) → (60 + (x − y)·0.866, 58 + (x + y)·0.5 − z) im
 *  viewBox 120 × 100 – dieselbe wie im Render-Skript und im Energiefluss.
 */
import { useId, type ReactNode } from "react";
import { fmtNum } from "../lib/format";
import { Mesh, iso, planeMatrix, pts, waterColor, windOut, type Face, type V3 } from "./scene3d";
import carOn from "../assets/scenes/car_on.webp";
import carSleep from "../assets/scenes/car_sleep.webp";
import carEmpty from "../assets/scenes/car_empty.webp";
import waterImg from "../assets/scenes/water.webp";
import heatpumpImg from "../assets/scenes/heatpump.webp";
import climateImg from "../assets/scenes/climate.webp";
import batteryImg from "../assets/scenes/battery.webp";

const P = (p: V3) => iso(p).map((v) => v.toFixed(2)).join(" ");
const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));

/** Bühne: gerendertes Bild + Ebenen, zugeschnitten auf viewBox. */
function Stage({ img, viewBox, className, children }: { img: string; viewBox: string; className: string; children?: ReactNode }) {
  return (
    <svg className={`fa sa ${className}`} viewBox={viewBox} aria-hidden="true" focusable="false">
      <image href={img} x={0} y={0} width={120} height={100} preserveAspectRatio="none" />
      {children}
    </svg>
  );
}

/** Konvexe Hülle (2D) – für Masken, die ein Gerät aus einer Ebene ausnehmen. */
function hull(points: [number, number][]): [number, number][] {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o: number[], a: number[], b: number[]) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lower: [number, number][] = [], upper: [number, number][] = [];
  for (const q of p) { while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], q) <= 0) lower.pop(); lower.push(q); }
  for (const q of [...p].reverse()) { while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], q) <= 0) upper.pop(); upper.push(q); }
  return [...lower.slice(0, -1), ...upper.slice(0, -1)];
}

function boxHull(x: number, y: number, z: number, dx: number, dy: number, dz: number): string {
  const c: [number, number][] = [];
  for (const a of [x, x + dx]) for (const b of [y, y + dy]) for (const d of [z, z + dz]) c.push(iso([a, b, d]));
  return hull(c).map((q) => q.join(",")).join(" ");
}

/* =================================================================== Auto */

export type CarState = "charging" | "waiting" | "asleep" | "away" | "unknown";

export function CarScene({ state, soc }: { state: CarState; soc: number | null }) {
  const present = state === "charging" || state === "waiting" || state === "asleep";
  const active = state === "charging";
  const plugged = state === "charging" || state === "waiting";
  const lvl = soc == null ? 0 : clamp(soc / 100);
  const color = lvl < 0.15 ? "#f0525a" : lvl < 0.3 ? "#f5a524" : "#5fd37a";
  const img = !present ? carEmpty : state === "asleep" ? carSleep : carOn;
  const port: V3 = [-19.6, 8.8, 8.95];
  const cable = `M ${P([-24.3, 12.8, 11.2])} C ${P([-23.4, 13.8, 1])} ${P([-20.2, 12.4, 0.6])} ${P([-19.6, 9.25, 8.95])}`;
  // Leiste im Schweller: x −8.4…8.6, Vorderseite y = 9.0, z 3.95…5.1
  const sx0 = -8.1, sx1 = 8.3, sy = 9.02, sz0 = 4.2, sz1 = 4.85;
  return (
    <Stage img={img} viewBox="6 14 108 80"
           className={`sa-car ${active ? "on" : ""} ${state === "asleep" ? "asleep" : ""} ${plugged ? "plugged" : ""}`}>
      {present && soc != null && (
        <polygon className={`sa-socstrip ${active ? "on" : ""}`} fill={color}
                 points={pts([[sx0, sy, sz0], [sx0 + (sx1 - sx0) * Math.max(0.03, lvl), sy, sz0],
                   [sx0 + (sx1 - sx0) * Math.max(0.03, lvl), sy, sz1], [sx0, sy, sz1]])} />
      )}
      {active && <path className="sa-current" d={cable} />}
      {present && <circle className="sa-port" cx={iso(port)[0]} cy={iso(port)[1]} r={0.75} />}
      {/* Anzeige auf der Wallbox */}
      <g transform={planeMatrix("x", [-23.83, 14.45, 16.85])}>
        <rect x={0.25} y={0.3} width={3.1 * (soc == null || !plugged ? 0 : Math.max(0.05, lvl))} height={0.9} rx={0.3}
              fill={color} className="sa-boxsoc" />
      </g>
      <circle className="sa-led" cx={iso([-24.0, 12.6, 13.2])[0]} cy={iso([-24.0, 12.6, 13.2])[1]} r={0.6} />
    </Stage>
  );
}

/* ============================================================ Speicher-Fenster */

const T_MIN = 15;
const T_MAX = 80;

export type TankMark = { temp: number; kind: "target" | "boost" | "buffer" };

/** Sichtfenster in einen stehenden Speicher: Füllhöhe und Farbe = Temperatur. */
function TankWindow({ cx, cy, r, z0, z1, temp, heating, power01, marks = [], id }: {
  cx: number; cy: number; r: number; z0: number; z1: number; temp: number | null; heating: boolean;
  power01: number; marks?: TankMark[]; id: string;
}) {
  const a0 = Math.PI / 4 - 0.58, a1 = Math.PI / 4 + 0.58, n = 14;
  const rr = r + 0.3;
  const at = (a: number, z: number, rad = rr): V3 => [cx + rad * Math.cos(a), cy + rad * Math.sin(a), z];
  const fill = temp == null ? 0 : clamp((temp - T_MIN) / (T_MAX - T_MIN), 0.05, 1);
  const zl = z0 + (z1 - z0) * fill;
  const faces: Face[] = [];
  const slices = 10;
  for (let i = 0; i < n; i++) {
    const a = a0 + ((a1 - a0) * i) / n, b = a0 + ((a1 - a0) * (i + 1)) / n;
    for (let j = 0; j < slices; j++) {
      const za = z0 + ((zl - z0) * j) / slices, zb = z0 + ((zl - z0) * (j + 1)) / slices;
      const tt = temp == null ? null : temp - (1 - (j + 0.5) / slices) * 8;
      faces.push({ p: windOut([at(a, za), at(b, za), at(b, zb), at(a, zb)], [cx, cy, za]), c: waterColor(tt), gloss: 0.35 });
    }
  }
  const outline: V3[] = [];
  for (let i = 0; i <= n; i++) outline.push(at(a0 + ((a1 - a0) * i) / n, z1));
  for (let i = n; i >= 0; i--) outline.push(at(a0 + ((a1 - a0) * i) / n, z0));
  const surf: string[] = [];
  for (let i = 0; i <= n; i++) surf.push(P(at(a0 + ((a1 - a0) * i) / n, zl, rr + 0.05)));
  const rodA = iso(at(a0 + 0.1, z0 + 2, rr)), rodB = iso(at(a1 - 0.1, z0 + 2, rr));
  const bubbles = heating ? Math.max(3, Math.round(3 + power01 * 6)) : 0;
  const zFor = (t: number) => z0 + (z1 - z0) * clamp((t - T_MIN) / (T_MAX - T_MIN));
  return (
    <g className={`sa-tank ${heating ? "heating" : ""}`}>
      <defs>
        <clipPath id={`tw${id}`}><polygon points={pts(outline)} /></clipPath>
        <linearGradient id={`gl${id}`} x1="0" x2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity={0} />
          <stop offset="0.3" stopColor="#ffffff" stopOpacity={0.28} />
          <stop offset="0.42" stopColor="#ffffff" stopOpacity={0} />
        </linearGradient>
      </defs>
      <g clipPath={`url(#tw${id})`}>
        <Mesh faces={faces} />
        {heating && <line x1={rodA[0]} y1={rodA[1]} x2={rodB[0]} y2={rodB[1]} className="sa-rod-glow" />}
        <line x1={rodA[0]} y1={rodA[1]} x2={rodB[0]} y2={rodB[1]} className="sa-rod" />
        {Array.from({ length: bubbles }, (_, i) => {
          const a = a0 + 0.12 + ((a1 - a0 - 0.24) * ((i * 0.618) % 1));
          const [bx, by] = iso(at(a, z0 + 2.4));
          return <circle key={i} className="sa-bubble" cx={bx} cy={by} r={0.4 + ((i * 37) % 5) * 0.07}
                         style={{ ["--rise" as string]: `${-(zl - z0 - 3)}px`, animationDelay: `${(i * 0.37) % 2.2}s` }} />;
        })}
        <polyline points={surf.join(" ")} className="sa-surface" />
        {marks.map((m) => {
          const z = zFor(m.temp);
          const l = iso(at(a0, z)), r2 = iso(at(a1, z));
          return <line key={m.kind} x1={l[0]} y1={l[1]} x2={r2[0]} y2={r2[1]} className={`sa-mark ${m.kind}`} />;
        })}
        {/* Glanz auf dem Glas */}
        <polygon points={pts(outline)} fill={`url(#gl${id})`} />
      </g>
    </g>
  );
}

/** Text auf einer rechten Front (Ebene x = const), z. B. Temperaturanzeige. */
function Readout({ at, w, h, text, dark = false }: { at: V3; w: number; h: number; text: string; dark?: boolean }) {
  return (
    <g transform={planeMatrix("x", at)}>
      <text x={w / 2} y={h * 0.7} textAnchor="middle" className={`sa-display ${dark ? "dark" : ""}`}
            style={{ fontSize: h * 0.62 }}>{text}</text>
    </g>
  );
}

/* ============================================================ Warmwasser */

export function WaterScene({ temp, power, maxPower, own = false, marks = [] }: {
  temp: number | null; power: number; maxPower: number; own?: boolean; marks?: TankMark[];
}) {
  const id = useId().replace(/:/g, "");
  const heating = power > 50;
  const p01 = clamp(power / Math.max(500, maxPower));
  return (
    <Stage img={waterImg} viewBox="8 0 104 98" className={`sa-water ${heating ? "on" : ""} ${own ? "own" : ""}`}>
      <TankWindow id={id} cx={-2} cy={-2} r={12} z0={8} z1={38} temp={temp} heating={heating} power01={p01} marks={marks} />
      <Readout at={[18.17, 3.4, 14.6]} w={6.8} h={5} text={temp != null ? `${fmtNum(temp, 0)}°` : "–"} />
      <circle className="sa-led" cx={iso([18.1, -1.6, 6.5])[0]} cy={iso([18.1, -1.6, 6.5])[1]} r={0.7} />
    </Stage>
  );
}

/* ============================================================ Wärmepumpe */

function Fan({ center, r, spin }: { center: V3; r: number; spin: boolean }) {
  const blade = (k: number) => {
    const a = (k * 2 * Math.PI) / 3;
    const c = Math.cos(a), s = Math.sin(a);
    const pt = (x: number, y: number) => `${(x * c - y * s).toFixed(2)} ${(x * s + y * c).toFixed(2)}`;
    return <path key={k} d={`M ${pt(0.8, -0.6)} C ${pt(r * 0.4, -r * 0.5)} ${pt(r * 0.95, -r * 0.4)} ${pt(r * 0.93, 0.1)} C ${pt(r * 0.7, r * 0.25)} ${pt(r * 0.3, r * 0.2)} ${pt(0.8, 0.6)} Z`} />;
  };
  return (
    <g transform={planeMatrix("y", center)}>
      <g className={`sa-fan ${spin ? "spin" : ""}`}>{[0, 1, 2].map(blade)}</g>
      <circle r={1.5} fill="#8b95a1" />
      {[0.38, 0.72].map((f) => <circle key={f} r={r * f + 0.3} fill="none" className="sa-grille" />)}
      {[0, 1, 2, 3].map((k) => (
        <line key={k} x1={-r * Math.cos((k * Math.PI) / 4)} y1={-r * Math.sin((k * Math.PI) / 4)}
              x2={r * Math.cos((k * Math.PI) / 4)} y2={r * Math.sin((k * Math.PI) / 4)} className="sa-grille" />
      ))}
    </g>
  );
}

export function HeatPumpScene({ temp, power, maxPower }: { temp: number | null; power: number; maxPower: number }) {
  const id = useId().replace(/:/g, "");
  const on = power > 50;
  const p01 = clamp(power / Math.max(500, maxPower));
  const ux = -2, uy = 5, uz = 3, ud = 25, uw = 11, uh = 20;
  const hot = `M ${P([ux, uy + 5, uz + 12])} C ${P([ux - 3, uy + 4, uz + 12])} ${P([-10, 1, 16])} ${P([-12.2, 0, 16])}`;
  const cold = `M ${P([-12.2, 0, 6])} C ${P([-10, 1, 6])} ${P([ux - 3, uy + 4, uz + 4])} ${P([ux, uy + 5, uz + 4])}`;
  return (
    <Stage img={heatpumpImg} viewBox="8 0 104 98" className={`sa-hp ${on ? "on" : ""}`}>
      <defs>
        {/* Strömung nur dort zeigen, wo die Rohre nicht hinter dem Gerät liegen */}
        <mask id={`hm${id}`} maskUnits="userSpaceOnUse" x={0} y={0} width={120} height={100}>
          <rect width={120} height={100} fill="#fff" />
          <polygon points={boxHull(ux, uy, uz, ud, uw, uh)} fill="#000" />
        </mask>
      </defs>
      <TankWindow id={id} cx={-18.5} cy={-3.5} r={7} z0={8} z1={33} temp={temp} heating={on} power01={p01} />
      {on && (
        <g mask={`url(#hm${id})`}>
          <path d={hot} className="sa-flow hot" />
          <path d={cold} className="sa-flow cold" />
        </g>
      )}
      <Fan center={[ux + 9.5, uy + uw - 1.0, uz + uh / 2]} r={7.6} spin={on} />
      <g transform={planeMatrix("y", [ux + ud - 6.5, uy + uw + 0.2, uz + uh - 0.6])}>
        <text x={2.3} y={1.75} textAnchor="middle" className="sa-display" style={{ fontSize: 1.7 }}>
          {temp != null ? `${fmtNum(temp, 0)}°` : "–"}
        </text>
      </g>
      <circle className="sa-led" cx={iso([ux + ud - 3, uy + uw + 0.2, uz + uh - 5])[0]} cy={iso([ux + ud - 3, uy + uw + 0.2, uz + uh - 5])[1]} r={0.6} />
    </Stage>
  );
}

/* ================================================================= Klima */

export function ClimateScene({ temp, target, power, cooling }: {
  temp: number | null; target: number | null; power: number; cooling: boolean;
}) {
  const id = useId().replace(/:/g, "");
  const on = power > 50;
  const T = 27;
  const u = { x0: -13, x1: 13, y1: -T + 6, z0: 19, z1: 26.5 };
  const air = on ? [-9, -3, 3, 9].map((x, i) => {
    const [ax, ay] = iso([x, u.y1 + 0.5, u.z0 + 0.6]);
    return <path key={i} className={`sa-air ${cooling ? "cool" : "warm"}`} style={{ animationDelay: `${i * 0.3}s` }}
                 d={`M ${ax} ${ay} q 2 6 7 9 q 5 3 8 9`} />;
  }) : null;
  const tint = !on ? null : cooling ? "#38bdf8" : "#fb923c";
  const tf = (v: number) => clamp((v - 10) / 25, 0.05, 1);
  return (
    <Stage img={climateImg} viewBox="0 0 120 100" className={`sa-clima ${on ? "on" : ""} ${cooling ? "cooling" : "heating"}`}>
      <defs>
        <radialGradient id={`rg${id}`} cx="0.5" cy="0.55" r="0.55">
          <stop offset="0" stopColor={tint ?? "#000"} stopOpacity={0.2} />
          <stop offset="1" stopColor={tint ?? "#000"} stopOpacity={0} />
        </radialGradient>
      </defs>
      {tint && <polygon points={pts([[-T, -T, 0.5], [T, -T, 0.5], [T, T, 0.5], [-T, T, 0.5]])} fill={`url(#rg${id})`} className="sa-tint" />}
      <g transform={planeMatrix("y", [u.x1 - 8.5, u.y1 + 0.1, u.z1 - 1.6])}>
        <text x={0} y={3.2} className="sa-display dark" style={{ fontSize: 2.8 }}>{temp != null ? `${fmtNum(temp, 0)}°` : "–"}</text>
      </g>
      <circle className="sa-led" cx={iso([u.x1 - 2.5, u.y1 + 0.1, u.z1 - 3])[0]} cy={iso([u.x1 - 2.5, u.y1 + 0.1, u.z1 - 3])[1]} r={0.55} />
      {air}
      {temp != null && (
        <g transform={planeMatrix("y", [18, -T + 0.1, 24])}>
          <rect x={0} y={0} width={2.6} height={16} rx={1.3} fill="#ffffff" stroke="#cfc6b8" strokeWidth={0.35} />
          <rect x={0.65} y={15.4 - 14.6 * tf(temp)} width={1.3} height={14.6 * tf(temp)} rx={0.65} fill={waterColor(18 + (temp - 16) * 2.4)} />
          {target != null && (
            <line x1={-0.8} x2={3.4} y1={15.4 - 14.6 * tf(target)} y2={15.4 - 14.6 * tf(target)} className="sa-mark target" />
          )}
        </g>
      )}
    </Stage>
  );
}

/* =============================================================== Speicher */

export function BatteryScene({ soc, power }: { soc: number | null; power: number }) {
  const charging = power > 50, discharging = power < -50;
  const lvl = soc == null ? 0 : clamp(soc / 100);
  const mods = 4;
  const x0 = -9, y0 = -7, w = 18, d = 11, base = 3, mh = 6.6;
  const color = lvl < 0.15 ? "#f0525a" : lvl < 0.3 ? "#f5a524" : "#5fd37a";
  const fy = y0 + d + 0.2;
  const barX = x0 + 3.3, barW = w - 6.6;
  const cable = `M ${P([x0 + w, y0 + d / 2, base + 4])} C ${P([x0 + w + 6, y0 + d / 2, 1])} ${P([18, -6, 0.4])} ${P([28, -10, 0.4])}`;
  const top = base + mods * mh;
  return (
    <Stage img={batteryImg} viewBox="14 4 92 90" className={`sa-bat ${charging ? "on charging" : ""} ${discharging ? "on discharging" : ""}`}>
      {(charging || discharging) && <path d={cable} className={`sa-current ${discharging ? "rev" : ""}`} />}
      {Array.from({ length: mods }, (_, i) => {
        // Jedes Modul ist ein Viertel: unten zuerst voll
        const f = clamp(lvl * mods - i);
        const za = base + i * mh + 1.7, zb = za + mh - 3.6;
        if (f <= 0) return null;
        return (
          <polygon key={i} className={`sa-batfill ${(charging || discharging) && f < 1 ? "edge" : ""}`} fill={color}
                   points={pts([[barX, fy, za], [barX + barW * f, fy, za], [barX + barW * f, fy, zb], [barX, fy, zb]])} />
        );
      })}
      <circle className="sa-led" cx={iso([x0 + w + 0.1, y0 + 2, top + 2.2])[0]} cy={iso([x0 + w + 0.1, y0 + 2, top + 2.2])[1]} r={0.6} />
    </Stage>
  );
}
