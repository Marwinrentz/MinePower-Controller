/** Isometrische Bilder für den Energiefluss: jedes Gerät steht auf einer
 *  farbigen Kachel (Sonne, Netz, Speicher, Haus, Auto, Warmwasser).
 *
 *  Alles ist selbst gezeichnet und wird aus 3D-Koordinaten berechnet
 *  (`iso()`), damit die Perspektive überall exakt gleich ist und keine
 *  fremden Bilddateien nötig sind. Ein Bild ist 120 × 100 Einheiten groß;
 *  die Kachel liegt in der Mitte bei z = 0, x und y laufen von −28 bis 28.
 *
 *  Leichte Bewegung zeigt, was gerade passiert: die Wallbox-LED pulsiert beim
 *  Laden, der Heizstab glüht, der Speicher zeigt seinen Füllstand.
 */
import { useId, type ReactNode } from "react";
import LAYOUT from "../assets/scenes/layout.json";
import iconPv from "../assets/icons/pv.webp";
import iconGrid from "../assets/icons/grid.webp";
import iconBattery from "../assets/icons/battery.webp";
import iconHouse from "../assets/icons/house.webp";
import iconCar from "../assets/icons/car.webp";
import iconCarEmpty from "../assets/icons/car_empty.webp";
import iconWater from "../assets/icons/water.webp";
import iconHeatpump from "../assets/icons/heatpump.webp";
import iconClimate from "../assets/icons/climate.webp";

type P3 = [number, number, number];

const CX = 60;
const CY = 58;
const T = 28;   // halbe Kachelkante
const D = 7;    // Kacheldicke

function iso([x, y, z]: P3): [number, number] {
  return [CX + (x - y) * 0.866, CY + (x + y) * 0.5 - z];
}

function pts(...p: P3[]): string {
  return p.map((q) => iso(q).map((v) => v.toFixed(1)).join(",")).join(" ");
}

function lerp(a: P3, b: P3, t: number): P3 {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

function line(a: P3, b: P3, props: Record<string, unknown> = {}, key?: string | number) {
  const [x1, y1] = iso(a);
  const [x2, y2] = iso(b);
  return <line key={key} x1={x1} y1={y1} x2={x2} y2={y2} {...props} />;
}

/** Quader – sichtbar sind Deckel, linke Front (y max) und rechte Front (x max). */
function Box({ x, y, z, dx, dy, dz, top, left, right, stroke }: {
  x: number; y: number; z: number; dx: number; dy: number; dz: number;
  top: string; left: string; right: string; stroke?: string;
}) {
  const x1 = x + dx, y1 = y + dy, z1 = z + dz;
  const s = stroke ? { stroke, strokeWidth: 0.4, strokeLinejoin: "round" as const } : {};
  return (
    <g>
      <polygon points={pts([x, y1, z], [x1, y1, z], [x1, y1, z1], [x, y1, z1])} fill={left} {...s} />
      <polygon points={pts([x1, y, z], [x1, y1, z], [x1, y1, z1], [x1, y, z1])} fill={right} {...s} />
      <polygon points={pts([x, y, z1], [x1, y, z1], [x1, y1, z1], [x, y1, z1])} fill={top} {...s} />
    </g>
  );
}

/** Viereck auf einer Ebene, gegeben durch vier 3D-Ecken. */
function Quad({ p, fill, ...rest }: { p: [P3, P3, P3, P3]; fill: string } & Record<string, unknown>) {
  return <polygon points={pts(...p)} fill={fill} {...rest} />;
}

/** Solarmodul mit Zellraster auf einer beliebigen Fläche (a→b unten, d→c oben). */
function Panel({ a, b, c, d, cols, rows }: { a: P3; b: P3; c: P3; d: P3; cols: number; rows: number }) {
  const cells: ReactNode[] = [];
  for (let i = 1; i < cols; i++) cells.push(line(lerp(a, b, i / cols), lerp(d, c, i / cols), { className: "fa-cell" }, `c${i}`));
  for (let j = 1; j < rows; j++) cells.push(line(lerp(a, d, j / rows), lerp(b, c, j / rows), { className: "fa-cell" }, `r${j}`));
  return (
    <g>
      <Quad p={[a, b, c, d]} fill="#1d3a72" stroke="#e6ebf1" strokeWidth={1.1} strokeLinejoin="round" />
      {cells}
      <Quad p={[lerp(a, d, 0.55), lerp(b, c, 0.55), lerp(b, c, 0.95), lerp(a, d, 0.95)]} fill="#ffffff" opacity={0.08} />
    </g>
  );
}

const TILE_COLORS = {
  green: ["#a3cf3c", "#4f86c6", "#7ea42b", "#3c6aa6"],
  red: ["#ec4a63", "#6f82d6", "#c23a50", "#5266b4"],
} as const;

export function Tile({ tone }: { tone: keyof typeof TILE_COLORS }) {
  const id = useId().replace(/:/g, "");
  const [from, to, sideL, sideR] = TILE_COLORS[tone];
  return (
    <g className="fa-tile">
      <defs>
        <linearGradient id={`t${id}`} x1="0" y1="0.3" x2="1" y2="0.7">
          <stop offset="0.12" stopColor={from} />
          <stop offset="0.9" stopColor={to} />
        </linearGradient>
        <linearGradient id={`l${id}`} x1="0" x2="1">
          <stop offset="0" stopColor={sideL} />
          <stop offset="1" stopColor={tone === "red" ? "#9a4f86" : "#5f8f55"} />
        </linearGradient>
      </defs>
      <polygon points={pts([-T, T, 0], [T, T, 0], [T, T, -D], [-T, T, -D])} fill={`url(#l${id})`} />
      <polygon points={pts([T, -T, 0], [T, T, 0], [T, T, -D], [T, -T, -D])} fill={sideR} />
      <polygon points={pts([-T, -T, 0], [T, -T, 0], [T, T, 0], [-T, T, 0])} fill={`url(#t${id})`} />
    </g>
  );
}

export function Art({ children, className = "", viewBox = "0 0 120 100" }: { children: ReactNode; className?: string; viewBox?: string }) {
  return (
    <svg className={`fa ${className}`} viewBox={viewBox} aria-hidden="true" focusable="false">
      {children}
    </svg>
  );
}

/* ------------------------------------------------------------------ Bilder
 *
 * Seit 3.7 sind die Geräte in Blender gerendert (tools/render/scenes.py,
 * Szenen icon_*), im selben Design wie die frühere Zeichnung. Live kommt
 * nur dazu, was sich ändert: Füllstand, Thermometer, Lüfter, Luftstrom,
 * Strom im Ladekabel, LED. Öffnungen (Akku-Leiste, Thermometer, Lüfter) sind
 * im Bild durchsichtig; ihr Inhalt liegt UNTER dem Bild.
 */

function Rendered({ img, className = "", under, children }: {
  img: string; className?: string; under?: ReactNode; children?: ReactNode;
}) {
  return (
    <Art className={className}>
      {under}
      <image href={img} x={0} y={0} width={120} height={100} preserveAspectRatio="none" />
      {children}
    </Art>
  );
}

const I = LAYOUT.icons;

export function PvArt({ active }: { active: boolean }) {
  const d: P3 = [-17, -12, 25], c: P3 = [17, -12, 25];
  return (
    <Rendered img={iconPv} className={active ? "on" : ""}>
      {active && <circle className="fa-glint" cx={iso(lerp(d, c, 0.8))[0]} cy={iso(lerp(d, c, 0.8))[1] + 3} r={2.2} />}
    </Rendered>
  );
}

export function GridArt() {
  return <Rendered img={iconGrid} />;
}

export function BatteryArt({ soc, active }: { soc: number | null; active: boolean }) {
  const lvl = Math.max(0, Math.min(1, (soc ?? 0) / 100));
  const B = I.battery.bar, y = 11.3;
  const zt = B.z0 + (B.z1 - B.z0) * lvl;
  return (
    <Rendered img={iconBattery} className={active ? "on" : ""} under={
      <g>
        <Quad p={[[B.x0 - 0.3, y, B.z0 - 0.3], [B.x1 + 0.3, y, B.z0 - 0.3], [B.x1 + 0.3, y, B.z1 + 0.3], [B.x0 - 0.3, y, B.z1 + 0.3]]}
              fill="#dfe3e8" />
        {soc != null && (
          <Quad className="fa-soc" fill={lvl < 0.15 ? "#e5484d" : "#7cc243"}
                p={[[B.x0, y, B.z0], [B.x1, y, B.z0], [B.x1, y, zt], [B.x0, y, zt]]} />
        )}
      </g>
    } />
  );
}

export function HouseArt() {
  return <Rendered img={iconHouse} />;
}

export function CarArt({ active, present }: { active: boolean; present: boolean }) {
  const cable = `M ${iso([15.5, -16, 13.5]).join(" ")} C ${iso([20, -12, 0.5]).join(" ")} ${iso([23.5, -4, 0.5]).join(" ")} ${iso([19.9, -3, 5.2]).join(" ")}`;
  return (
    <Rendered img={present ? iconCar : iconCarEmpty} className={active ? "on" : ""}>
      {present && active && <path className="fa-current" d={cable} />}
      <circle className="fa-led" cx={iso([15.5, -15.8, 20.5])[0]} cy={iso([15.5, -15.8, 20.5])[1]} r={1.0} />
    </Rendered>
  );
}

/** Thermometer-Säule unter einer Öffnung (Ebene y = const). */
function ThermoFill({ y, t, temp, lo, hi }: { y: number; t: { x0: number; x1: number; z0: number; z1: number }; temp: number | null; lo: number; hi: number }) {
  const lvl = temp == null ? 0 : Math.max(0.08, Math.min(1, (temp - lo) / (hi - lo)));
  const zt = t.z0 + (t.z1 - t.z0) * lvl;
  return (
    <g>
      <Quad p={[[t.x0 - 0.3, y, t.z0 - 0.3], [t.x1 + 0.3, y, t.z0 - 0.3], [t.x1 + 0.3, y, t.z1 + 0.3], [t.x0 - 0.3, y, t.z1 + 0.3]]}
            fill="#f3f5f8" />
      {temp != null && <Quad className="fa-temp" fill="#e5484d" p={[[t.x0, y, t.z0], [t.x1, y, t.z0], [t.x1, y, zt], [t.x0, y, zt]]} />}
    </g>
  );
}

export function WaterArt({ active, temp }: { active: boolean; temp: number | null }) {
  return (
    <Rendered img={iconWater} className={active ? "on" : ""}
              under={<ThermoFill y={11.4} t={I.water.thermo} temp={temp} lo={30} hi={70} />}>
      <ellipse className="fa-heat" cx={iso([0, 0, 6])[0]} cy={iso([0, 0, 6])[1]} rx={11} ry={4} />
    </Rendered>
  );
}

/** Kreis in einer senkrechten Fläche y = const (Front links) als Vieleck. */
function ring(cx: number, y: number, cz: number, r: number, n = 28): string {
  const p: P3[] = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    p.push([cx + r * Math.cos(a), y, cz + r * Math.sin(a)]);
  }
  return pts(...p);
}

/** Wärmepumpe: Außengerät; die Flügel drehen sich im Betrieb, rechts
 *  zeigt ein kleines Thermometer die Temperatur. */
export function HeatPumpArt({ active, temp }: { active: boolean; temp: number | null }) {
  const F = I.heatpump.fan, fy = 8.3;
  const blades = (phase: number) => [0, 1, 2].map((k) => {
    const a = phase + (k * Math.PI * 2) / 3;
    const tip: P3 = [F.x + 8 * Math.cos(a), fy, F.z + 8 * Math.sin(a)];
    const side: P3 = [F.x + 6.5 * Math.cos(a + 0.55), fy, F.z + 6.5 * Math.sin(a + 0.55)];
    return <polygon key={k} className="fa-blade" points={pts([F.x, fy, F.z], tip, side)} />;
  });
  return (
    <Rendered img={iconHeatpump} className={active ? "on" : ""} under={
      <g>
        <polygon points={ring(F.x, fy, F.z, F.r + 0.4)} fill="#2b313a" />
        <g className="fa-fan a">{blades(0.3)}</g>
        <g className="fa-fan b">{blades(0.3 + Math.PI / 3)}</g>
        <polygon points={ring(F.x, fy, F.z, 1.6, 12)} fill="#9aa3ad" />
        <ThermoFill y={8.4} t={I.heatpump.thermo} temp={temp} lo={25} hi={60} />
      </g>
    }>
      <circle className="fa-led" cx={iso([11, 8.3, 25])[0]} cy={iso([11, 8.3, 25])[1]} r={0.9} />
    </Rendered>
  );
}

/** Klimaanlage: Innengerät an einem Wandstück, im Betrieb strömt Luft. */
export function ClimateArt({ active, cooling = false }: { active: boolean; cooling?: boolean }) {
  const fy = -3, z0 = 27;
  const air = [-9, 0, 9].map((x, i) => {
    const [ax, ay] = iso([x, fy + 1, z0 - 1]);
    return <path key={i} className={"fa-air " + (cooling ? "cool" : "warm")} style={{ animationDelay: `${i * 0.35}s` }}
      d={"M " + ax + " " + ay + " q -3 7 1 13 q 3 5 -1 10"} />;
  });
  const led = iso([12, fy, z0 + 6]);
  return (
    <Rendered img={iconClimate} className={active ? "on" : ""}>
      <circle className="fa-led" cx={led[0]} cy={led[1]} r={0.9} />
      {active && air}
    </Rendered>
  );
}
