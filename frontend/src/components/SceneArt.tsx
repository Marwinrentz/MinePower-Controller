/** Große Gerätebilder für die Detailseiten (Auto, Warmwasser, Wärmepumpe,
 *  Klima, Speicher) – seit 3.6, einheitlich überarbeitet in 3.7.
 *
 *  Jedes Gerät steht auf derselben blau-grünen Platte und ist in Blender
 *  vorgerendert (tools/render/scenes.py, Maße aus assets/scenes/layout.json).
 *  Der Zustand kommt live dazu, in derselben isometrischen Projektion:
 *
 *  - UNTER dem Bild (`under`): Alles, was man durch eine Öffnung im Gerät
 *    sieht. Diese Flächen sind im Rendering durchsichtig (Holdout), Rahmen,
 *    Gitter und Verdeckung kommen deshalb immer passend aus dem Bild:
 *    Wasser im Sichtfenster mit Bläschen und Heizstab, Ladestandsleiste im
 *    Schweller, Akku-Leiste, Lüfterrad hinter dem Gitter.
 *  - ÜBER dem Bild (`over`): Strom im Kabel, Strömung in den Rohren,
 *    Anzeigen und LEDs – jeweils genau auf den gerenderten Kurven/Flächen.
 *
 *  Projektion: (x, y, z) → (60 + (x − y)·0.866, 58 + (x + y)·0.5 − z) im
 *  viewBox 120 × 100 – dieselbe wie im Render-Skript und im Energiefluss.
 */
import { useId, type ReactNode } from "react";
import { fmtNum } from "../lib/format";
import { Mesh, iso, planeMatrix, pts, waterColor, windOut, type Face, type V3 } from "./scene3d";
import { FlowPath } from "./FlowPath";
import LAYOUT from "../assets/scenes/layout.json";
import carOn from "../assets/scenes/car_on.webp";
import carSleep from "../assets/scenes/car_sleep.webp";
import carEmpty from "../assets/scenes/car_empty.webp";
import waterImg from "../assets/scenes/water.webp";
import heatpumpImg from "../assets/scenes/heatpump.webp";
import climateImg from "../assets/scenes/climate.webp";
import batteryImg from "../assets/scenes/battery.webp";
import gridImg from "../assets/icons/grid.webp";

const L = LAYOUT;
const FULL = "0 0 120 100";
const P = (p: V3) => iso(p).map((v) => v.toFixed(2)).join(" ");
const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const v3 = (a: number[]): V3 => [a[0], a[1], a[2]];
/** Kubische Bézierkurve wie im Render-Skript (Start, c1, c2, Ende). */
const bez = (c: number[][]) => `M ${P(v3(c[0]))} C ${P(v3(c[1]))} ${P(v3(c[2]))} ${P(v3(c[3]))}`;
/** Viereck auf einer Ebene y = const (linke Front) bzw. x = const (rechte Front). */
const quadY = (y: number, x0: number, x1: number, z0: number, z1: number) =>
  pts([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]]);
const socColor = (lvl: number) => (lvl < 0.15 ? "#f0525a" : lvl < 0.3 ? "#f5a524" : "#5fd37a");

/** Bühne: live-Ebenen unter und über dem gerenderten Bild. */
function Stage({ img, viewBox, className, under, children, full = false }: {
  img: string; viewBox: string; className: string; under?: ReactNode; children?: ReactNode; full?: boolean;
}) {
  // full: ganze Platte (0 0 120 100) – so groß wie die übrigen Bilder im Energiefluss
  return (
    <svg className={`fa sa ${className}`} viewBox={full ? FULL : viewBox} aria-hidden="true" focusable="false">
      {under}
      <image href={img} x={0} y={0} width={120} height={100} preserveAspectRatio="none" />
      {children}
    </svg>
  );
}

function Led({ at, r = 0.6 }: { at: V3; r?: number }) {
  const [x, y] = iso(at);
  return <circle className="sa-led" cx={x} cy={y} r={r} />;
}

/* =================================================================== Auto */

export type CarState = "charging" | "waiting" | "asleep" | "away" | "unknown";

export function CarScene({ state, soc }: { state: CarState; soc: number | null }) {
  const present = state === "charging" || state === "waiting" || state === "asleep";
  const active = state === "charging";
  const plugged = state === "charging" || state === "waiting";
  const lvl = soc == null ? 0 : clamp(soc / 100);
  const color = socColor(lvl);
  const img = !present ? carEmpty : state === "asleep" ? carSleep : carOn;
  const C = L.car, [ox, oy] = C.o;
  // Ladestand als Leiste auf dem Dach (wie in der Übersicht), von hinten nach vorn
  const S = C.roofStrip;
  const sx0 = S.x0 + ox, sx1 = S.x1 + ox, sy0 = S.y0 + oy, sy1 = S.y1 + oy, sz = S.z + 0.1;
  const quadZ = (x0: number, x1: number) => pts([[x0, sy0, sz], [x1, sy0, sz], [x1, sy1, sz], [x0, sy1, sz]]);
  const port: V3 = [C.port[0] + ox + 0.15, C.port[1] + oy, C.port[2]];
  const B = L.wallbox;
  const under = present && (
    <g>
      <polygon points={quadZ(sx0 - 0.3, sx1 + 0.3)} fill="#161b21" />
      {soc != null && (
        <polygon className={`sa-socstrip ${active ? "on" : ""}`} fill={color}
                 points={quadZ(sx0, sx0 + (sx1 - sx0) * Math.max(0.03, lvl))} />
      )}
    </g>
  );
  return (
    <Stage img={img} viewBox="8 4 104 91" under={under}
           className={`sa-car ${active ? "on" : ""} ${state === "asleep" ? "asleep" : ""} ${plugged ? "plugged" : ""}`}>
      {active && <FlowPath d={bez(L.carCable)} dir="fwd" color="#4ade80" width={0.55} len={30} tail={10} />}
      {present && <circle className="sa-port" cx={iso(port)[0]} cy={iso(port)[1]} r={0.6} />}
      {/* Anzeige der Wallbox (rechte Front, Ebene x = const) */}
      <g transform={planeMatrix("x", [B.x0 + B.d + 0.15, B.disp.y1, B.disp.z1])}>
        <rect x={0.3} y={0.3} width={(B.disp.y1 - B.disp.y0 - 0.6) * (soc == null || !plugged ? 0 : Math.max(0.05, lvl))}
              height={B.disp.z1 - B.disp.z0 - 0.6} rx={0.25} fill={color} className="sa-boxsoc" />
      </g>
    </Stage>
  );
}

/* ============================================================ Speicher-Fenster */

const T_MIN = 15;
const T_MAX = 80;

export type TankMark = { temp: number; kind: "target" | "boost" | "buffer" };

/** Inhalt des Sichtfensters (liegt UNTER dem Bild): Wasser, Heizstab,
 *  Bläschen, Markierungen. Der Rahmen kommt aus dem Rendering. */
function TankInside({ temp, heating, power01, marks = [] }: {
  temp: number | null; heating: boolean; power01: number; marks?: TankMark[];
}) {
  const W = L.water, [cx, cy] = W.c, win = W.win;
  const a0 = win.a - win.half - 0.04, a1 = win.a + win.half + 0.04, n = 16;
  const z0 = win.z0 - 0.3, z1 = win.z1 + 0.3;
  const rr = W.r + 0.02;
  const at = (a: number, z: number, rad = rr): V3 => [cx + rad * Math.cos(a), cy + rad * Math.sin(a), z];
  const fill = temp == null ? 0 : clamp((temp - T_MIN) / (T_MAX - T_MIN), 0.06, 1);
  const zl = win.z0 + (win.z1 - win.z0) * fill;
  const faces: Face[] = [];
  const slices = 12;
  for (let i = 0; i < n; i++) {
    const a = a0 + ((a1 - a0) * i) / n, b = a0 + ((a1 - a0) * (i + 1)) / n;
    // leerer Teil: dunkles Glas
    faces.push({ p: windOut([at(a, zl), at(b, zl), at(b, z1), at(a, z1)], [cx, cy, zl]), c: "#232b35", flat: true });
    for (let j = 0; j < slices; j++) {
      const za = z0 + ((zl - z0) * j) / slices, zb = z0 + ((zl - z0) * (j + 1)) / slices;
      const tt = temp == null ? null : temp - (1 - (j + 0.5) / slices) * 8;
      faces.push({ p: windOut([at(a, za), at(b, za), at(b, zb), at(a, zb)], [cx, cy, za]), c: waterColor(tt), gloss: 0.35 });
    }
  }
  const surf: string[] = [];
  for (let i = 0; i <= n; i++) surf.push(P(at(a0 + ((a1 - a0) * i) / n, zl)));
  const zr = win.z0 + 1.4;
  const rodA = iso(at(a0 + 0.12, zr)), rodB = iso(at(a1 - 0.12, zr));
  const bubbles = heating ? Math.max(4, Math.round(4 + power01 * 8)) : 0;
  const zFor = (t: number) => win.z0 + (win.z1 - win.z0) * clamp((t - T_MIN) / (T_MAX - T_MIN));
  return (
    <g className={`sa-tank ${heating ? "heating" : ""}`}>
      <Mesh faces={faces} />
      {heating && <line x1={rodA[0]} y1={rodA[1]} x2={rodB[0]} y2={rodB[1]} className="sa-rod-glow" />}
      <line x1={rodA[0]} y1={rodA[1]} x2={rodB[0]} y2={rodB[1]} className="sa-rod" />
      {Array.from({ length: bubbles }, (_, i) => {
        const a = a0 + 0.15 + ((a1 - a0 - 0.3) * ((i * 0.618) % 1));
        const [bx, by] = iso(at(a, zr + 0.8));
        return <circle key={i} className="sa-bubble" cx={bx} cy={by} r={0.35 + ((i * 37) % 5) * 0.07}
                       style={{ ["--rise" as string]: `${-(zl - zr - 1.6)}px`, animationDelay: `${(i * 0.37) % 2.2}s` }} />;
      })}
      <polyline points={surf.join(" ")} className="sa-surface" />
      {marks.map((m) => {
        const z = zFor(m.temp);
        const l = iso(at(a0, z)), r2 = iso(at(a1, z));
        return <line key={m.kind} x1={l[0]} y1={l[1]} x2={r2[0]} y2={r2[1]} className={`sa-mark ${m.kind}`} />;
      })}
    </g>
  );
}

/** Text auf einer rechten Front (Ebene x = const), z. B. Temperaturanzeige. */
function ReadoutX({ x, y0, y1, z0, z1, text }: { x: number; y0: number; y1: number; z0: number; z1: number; text: string }) {
  const w = y1 - y0, h = z1 - z0;
  return (
    <g transform={planeMatrix("x", [x, y1, z1])}>
      <text x={w / 2} y={h * 0.74} textAnchor="middle" className="sa-display" style={{ fontSize: h * 0.6 }}>{text}</text>
    </g>
  );
}

/** Text auf einer linken Front (Ebene y = const). */
function ReadoutY({ y, x0, x1, z0, z1, text, dark = false }: {
  y: number; x0: number; x1: number; z0: number; z1: number; text: string; dark?: boolean;
}) {
  const w = x1 - x0, h = z1 - z0;
  return (
    <g transform={planeMatrix("y", [x0, y, z1])}>
      <text x={w / 2} y={h * 0.76} textAnchor="middle" className={`sa-display ${dark ? "dark" : ""}`}
            style={{ fontSize: h * 0.66 }}>{text}</text>
    </g>
  );
}

const tempText = (t: number | null) => (t != null ? `${fmtNum(t, 0)}°` : "–");

/* ============================================================ Warmwasser */

export function WaterScene({ temp, power, maxPower, own = false, marks = [], full = false }: {
  temp: number | null; power: number; maxPower: number; own?: boolean; marks?: TankMark[]; full?: boolean;
}) {
  const heating = power > 50;
  const p01 = clamp(power / Math.max(500, maxPower));
  const C = L.water.ctrl;
  return (
    <Stage full={full} img={waterImg} viewBox="10 16 100 79" className={`sa-water ${heating ? "on" : ""} ${own ? "own" : ""}`}
           under={<TankInside temp={temp} heating={heating} power01={p01} marks={marks} />}>
      <ReadoutX x={C.x1 + 0.12} y0={C.y0 + 0.8} y1={C.y1 - 0.8} z0={C.z1 - 4.4} z1={C.z1 - 1.2} text={tempText(temp)} />
      <Led at={[C.x1 + 0.12, (C.y0 + C.y1) / 2, C.z0 + 2]} />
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
      <circle r={r + 0.6} fill="#151a20" />
      <g className={`sa-fan ${spin ? "spin" : ""}`}>{[0, 1, 2].map(blade)}</g>
      <circle r={1.3} fill="#8b95a1" />
    </g>
  );
}

export function HeatPumpScene({ temp, power, maxPower: _max, full = false }: { temp: number | null; power: number; maxPower: number; full?: boolean }) {
  const on = power > 50;
  const H = L.hp;
  return (
    <Stage full={full} img={heatpumpImg} viewBox="10 22 100 73" className={`sa-hp ${on ? "on" : ""}`}
           under={<Fan center={[H.fan.x, H.y1 - 0.3, H.fan.z]} r={H.fan.r} spin={on} />}>
      {on && (
        <g>
          <FlowPath d={bez(H.hot)} dir="fwd" color="#ffd9d2" width={0.6} len={16} tail={7} />
          <FlowPath d={bez(H.cold)} dir="fwd" color="#d6e8ff" width={0.6} len={16} tail={7} />
        </g>
      )}
      <ReadoutY y={H.y1 + 0.2} x0={H.disp.x0 + 0.3} x1={H.disp.x1 - 0.3} z0={H.disp.z0 + 0.3} z1={H.disp.z1 - 0.3}
                text={tempText(temp)} />
      <Led at={[H.disp.x1 - 0.6, H.y1 + 0.2, H.disp.z0 - 2.9]} r={0.5} />
    </Stage>
  );
}

/* ================================================================= Klima */

export function ClimateScene({ temp, target, power, cooling, full = false }: {
  temp: number | null; target: number | null; power: number; cooling: boolean; full?: boolean;
}) {
  const id = useId().replace(/:/g, "");
  const on = power > 50;
  const A = L.ac;
  const air = on ? [-7, -2.3, 2.3, 7].map((x, i) => {
    const [ax, ay] = iso([x, A.y1 + 0.4, A.z0 + 0.8]);
    return <path key={i} className={`sa-air ${cooling ? "cool" : "warm"}`} style={{ animationDelay: `${i * 0.3}s` }}
                 d={`M ${ax} ${ay} q -2.2 4.5 -5.6 7.5 q -3.4 3 -6 7.5`} />;
  }) : null;
  const tint = !on ? null : cooling ? "#38bdf8" : "#fb923c";
  return (
    <Stage full={full} img={climateImg} viewBox="10 1 100 94" className={`sa-clima ${on ? "on" : ""} ${cooling ? "cooling" : "heating"}`}>
      <defs>
        <radialGradient id={`rg${id}`} cx="0.5" cy="0.4" r="0.6">
          <stop offset="0" stopColor={tint ?? "#000"} stopOpacity={0.22} />
          <stop offset="1" stopColor={tint ?? "#000"} stopOpacity={0} />
        </radialGradient>
      </defs>
      {tint && <polygon points={pts([[-24, A.wallY, 0.4], [24, A.wallY, 0.4], [24, 24, 0.4], [-24, 24, 0.4]])}
                        fill={`url(#rg${id})`} className="sa-tint" />}
      {air}
      <ReadoutY y={A.y1 + 0.1} x0={A.disp.x0 + 0.3} x1={A.disp.x1 - 0.3} z0={A.disp.z0 + 0.25} z1={A.disp.z1 - 0.25}
                text={tempText(temp)} />
      {target != null && (
        <g transform={planeMatrix("y", [A.disp.x0 - 6.4, A.y1 + 0.1, A.disp.z1 - 0.2])}>
          <text x={0} y={1.7} className="sa-display dark" style={{ fontSize: 1.6 }}>{`→ ${fmtNum(target, 0)}°`}</text>
        </g>
      )}
      <Led at={[A.disp.x1 + 0.9, A.y1 + 0.1, A.disp.z0 + 0.4]} r={0.45} />
    </Stage>
  );
}

/* =============================================================== Speicher */

export function BatteryScene({ soc, power, full = false }: { soc: number | null; power: number; full?: boolean }) {
  const charging = power > 50, discharging = power < -50;
  const lvl = soc == null ? 0 : clamp(soc / 100);
  const B = L.bat, R = B.bar;
  const color = socColor(lvl);
  const y = B.y1 + 0.2;
  const zt = R.z0 + (R.z1 - R.z0) * Math.max(0.02, lvl);
  const under = (
    <g>
      <polygon points={quadY(y, R.x0 - 0.3, R.x1 + 0.3, R.z0 - 0.3, R.z1 + 0.3)} fill="#161b21" />
      {soc != null && (
        <polygon className={`sa-batfill ${charging || discharging ? "edge" : ""}`} fill={color}
                 points={quadY(y, R.x0, R.x1, R.z0, zt)} />
      )}
    </g>
  );
  return (
    <Stage full={full} img={batteryImg} viewBox="10 15 100 80" under={under}
           className={`sa-bat ${charging ? "on charging" : ""} ${discharging ? "on discharging" : ""}`}>
      {(charging || discharging) && <FlowPath d={bez(B.cable)} dir={discharging ? "fwd" : "rev"} color={discharging ? "#fbbf24" : "#4ade80"} width={0.6} len={16} tail={7} />}
      <ReadoutY y={B.y1 + 0.2} x0={R.x0 - 3} x1={R.x1 + 3} z0={R.z1 + 1.2} z1={R.z1 + 3.4} dark
                text={soc != null ? `${Math.round(soc)} %` : "–"} />
      <Led at={[B.x1 - 2, B.y1 + 0.2, B.z1 - 3.4]} r={0.5} />
    </Stage>
  );
}

/* ================================================================ Netz/Tarif */

/** Strommast (dasselbe Modell wie im Energiefluss) für die Tarif-Seite. */
export function GridScene({ cheap }: { cheap: boolean | null }) {
  return (
    <Stage full img={gridImg} viewBox="0 0 120 100"
           className={`sa-grid ${cheap === true ? "cheap" : cheap === false ? "expensive" : ""}`} />
  );
}
