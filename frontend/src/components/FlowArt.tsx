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
import { BatteryScene, ClimateScene, HeatPumpScene, WaterScene } from "./SceneArt";
import iconPv from "../assets/icons/pv.webp";
import iconGrid from "../assets/icons/grid.webp";
import iconHouse from "../assets/icons/house.webp";
import iconCar from "../assets/icons/car.webp";
import iconCarEmpty from "../assets/icons/car_empty.webp";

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
/** Auto im Icon etwas größer als in der Garage (layout.json → icons.carScale) */
const CAR_S = I.carScale;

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

export function HouseArt() {
  return <Rendered img={iconHouse} />;
}

export function CarArt({ active, present }: { active: boolean; present: boolean }) {
  const cable = `M ${iso([15.5, -16, 13.5]).join(" ")} C ${iso([20, -12, 0.5]).join(" ")} ${iso([23.5, -4, 0.5]).join(" ")} ${iso([19.9 * CAR_S, -3 * CAR_S, 5.2 * CAR_S]).join(" ")}`;
  return (
    <Rendered img={present ? iconCar : iconCarEmpty} className={active ? "on" : ""}>
      {present && active && <path className="fa-current" d={cable} />}
      <circle className="fa-led" cx={iso([15.5, -15.8, 20.5])[0]} cy={iso([15.5, -15.8, 20.5])[1]} r={1.0} />
    </Rendered>
  );
}

/** Thermometer-Säule unter einer Öffnung (Ebene y = const). */

/** Kreis in einer senkrechten Fläche y = const (Front links) als Vieleck. */

/** Wärmepumpe: Außengerät; die Flügel drehen sich im Betrieb, rechts
 *  zeigt ein kleines Thermometer die Temperatur. */
/** Klimaanlage: Innengerät an einem Wandstück, im Betrieb strömt Luft. */

/* Seit 3.8: Akku, Warmwasser, Wärmepumpe und Klima zeigen im Energiefluss
 * dieselben Modelle wie die Detailseiten (SceneArt), auf der ganzen Platte. */
const ON_W = 1000;

export function BatteryArt({ soc, active }: { soc: number | null; active: boolean }) {
  return <BatteryScene full soc={soc} power={active ? ON_W : 0} />;
}

export function WaterArt({ active, temp }: { active: boolean; temp: number | null }) {
  return <WaterScene full temp={temp} power={active ? ON_W : 0} maxPower={2 * ON_W} />;
}

export function HeatPumpArt({ active, temp }: { active: boolean; temp: number | null }) {
  return <HeatPumpScene full temp={temp} power={active ? ON_W : 0} maxPower={2 * ON_W} />;
}

export function ClimateArt({ active, cooling = false }: { active: boolean; cooling?: boolean }) {
  return <ClimateScene full temp={null} target={null} power={active ? ON_W : 0} cooling={cooling} />;
}
