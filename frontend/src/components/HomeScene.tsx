/** Hausszene: das Grundstück mit allen eingerichteten Geräten (Blender) und
 *  den Leitungen darüber – Kopfbild der Handy-Übersicht und der Wand-Ansicht.
 *
 *  Grundbild und Geräte sind getrennte Ausschnitte desselben Renderings
 *  (layout.json → home.cuts). Zu sehen ist nur, was eingerichtet ist; das
 *  Auto nur, wenn es da ist. Tag und Nacht blenden weich ineinander.
 */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { carState } from "../lib/explain";
import { fmtPct, fmtW } from "../lib/format";
import { HEAT_TONE, devPower, heatKind } from "../lib/heat";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import LAYOUT from "../assets/scenes/layout.json";
import baseDay from "../assets/home/base_day.webp";
import baseNight from "../assets/home/base_night.webp";
import carDay from "../assets/home/car_day.webp";
import carNight from "../assets/home/car_night.webp";
import waterDay from "../assets/home/water_day.webp";
import waterNight from "../assets/home/water_night.webp";
import batteryDay from "../assets/home/battery_day.webp";
import batteryNight from "../assets/home/battery_night.webp";
import hpDay from "../assets/home/hp_day.webp";
import hpNight from "../assets/home/hp_night.webp";
import acDay from "../assets/home/ac_day.webp";
import acNight from "../assets/home/ac_night.webp";
import { FlowCanvas } from "./FlowCanvas";
import { FlowPath, type FlowDir } from "./FlowPath";
import { Icon, type IconName } from "./icons";

type P3 = [number, number, number];
type Part = "car" | "water" | "battery" | "hp" | "ac";
const H = LAYOUT.home;
const IMG: Record<Part, [string, string]> = {
  car: [carDay, carNight], water: [waterDay, waterNight], battery: [batteryDay, batteryNight],
  hp: [hpDay, hpNight], ac: [acDay, acNight],
};
/** Zeichenreihenfolge: hinten zuerst */
const ORDER: Part[] = ["ac", "battery", "water", "hp", "car"];
const CUTS = H.cuts as unknown as Record<Part, number[]>;

const iso = ([x, y, z]: P3): [number, number] => [H.cx + (x - y) * 0.866, H.cy + (x + y) * 0.5 - z];

/** Leitungszug durch 3D-Punkte mit weich gerundeten Ecken; dazu die Länge. */
function route(points: P3[], r = 2.4): { d: string; len: number } {
  const p = points.map(iso);
  const f = (v: number[]) => `${v[0].toFixed(2)} ${v[1].toFixed(2)}`;
  let d = `M ${f(p[0])}`, len = 0;
  for (let i = 1; i < p.length; i++) {
    const [a, b, c] = [p[i - 1], p[i], p[i + 1]];
    const ab = Math.hypot(b[0] - a[0], b[1] - a[1]);
    len += ab;
    if (!c) { d += ` L ${f(b)}`; break; }
    const bc = Math.hypot(c[0] - b[0], c[1] - b[1]);
    const k = Math.min(r, ab / 2, bc / 2);
    d += ` L ${f([b[0] + ((a[0] - b[0]) * k) / ab, b[1] + ((a[1] - b[1]) * k) / ab])}`
      + ` Q ${f(b)} ${f([b[0] + ((c[0] - b[0]) * k) / bc, b[1] + ((c[1] - b[1]) * k) / bc])}`;
  }
  return { d, len };
}

/* Leitungen laufen am Boden in verschachtelten Bahnen, damit sich nie zwei
   kreuzen. Alle beginnen am Hausanschluss (Kasten an der Hausecke). */
const g = 0.4;
const ROUTES = {
  pv: route([[7.4, -17, 35.6], [7.4, -3.9, 20.2], [7.4, -4.9, 17.5], [7.4, -4.9, 9.4], [6.9, -4.9, 9.4]]),
  battery: route([[6.4, -4.9, 6], [6.4, -4.6, g], [9.4, -4.6, g], [9.4, -10.9, g], [13.5, -10.9, g], [13.5, -14.6, 1.2]]),
  water: route([[5.6, -4.9, 6], [5.6, -3.6, g], [10.4, -3.6, g], [10.4, -9.3, g], [23.5, -9.3, g], [23.5, -14.4, 1.2]]),
  grid: route([[4.8, -4.9, 6], [4.8, -2.6, g], [11.4, -2.6, g], [11.4, -7.7, g], [36, -7.7, g], [36, -30.4, g], [36, -30.4, 26]]),
  hp: route([[4.0, -4.9, 6], [4.0, -1.6, g], [13.5, -1.6, g], [13.5, 9.5, g], [18.5, 9.5, 1.5]]),
  car: route([[3.6, -4.9, 6.4], [3.6, 6.6, g], [-34, 6.6, g], [-34, 23.2, g], [-34, 23.4, 5]]),
  ac: route([[7.0, -4.9, 7], [7.9, -5.2, 7], [8.5, -11.6, 9], [8.5, -11.7, 19.2], [24, -13.5, 19.3], [24, -19.8, 20.2]]),
};

/** Nacht im Bild: abends/morgens ohne Sonnenstrom. Mittags bleibt es Tag,
 *  auch wenn der Wechselrichter einmal nichts meldet. */
export function sceneNight(s: Snapshot): boolean {
  const h = (s.time ? new Date(s.time) : new Date()).getHours();
  return s.pv_power < 15 && (h >= 16 || h < 9);
}

type Slot = { part: Part; watts: number; tone: string; link: string; name: string };

function slots(s: Snapshot): Slot[] {
  const devs = s.devices.filter((d) => d.enabled);
  const sum = (l: SnapshotDevice[]) => l.reduce((a, d) => a + devPower(d), 0);
  const out: Slot[] = [];
  const cars = devs.filter((d) => d.category === "wallbox");
  const here = cars.filter((c) => carState(c) !== "away");
  if (here.length) out.push({ part: "car", watts: sum(here), tone: "car", link: "/auto", name: here[0].name });
  const heats = devs.filter((d) => d.category === "water_heater");
  const add = (part: Part, l: SnapshotDevice[]) => {
    if (l.length) out.push({ part, watts: sum(l), tone: HEAT_TONE[heatKind(l[0])], link: `/warmwasser#dev-${l[0].id}`, name: l[0].name });
  };
  add("water", heats.filter((d) => heatKind(d) === "water"));
  add("hp", heats.filter((d) => ["heat_pump", "heating"].includes(heatKind(d))));
  add("ac", heats.filter((d) => heatKind(d) === "climate"));
  return out;
}

const lineW = (w: number) => Math.max(0.5, Math.min(0.92, 0.5 + Math.log10(Math.max(w, 50) / 50) * 0.19));

/** Sichtbarer Ausschnitt der Szene in ihren Koordinaten. */
const VIEW: [number, number, number, number] = [5, 7, 151, 119];
const VIEWBOX = VIEW.join(" ");

/** Lage eines Bildes im Ausschnitt, in Prozent. */
const place = ([x, y, w, h]: number[]) => ({
  left: `${((x - VIEW[0]) / VIEW[2]) * 100}%`, top: `${((y - VIEW[1]) / VIEW[3]) * 100}%`,
  width: `${(w / VIEW[2]) * 100}%`, height: `${(h / VIEW[3]) * 100}%`,
});

/** Tag- und Nachtbild übereinander; das zweite wird erst geladen, wenn es
 *  gebraucht wird, danach bleibt es für das Überblenden da. */
function DayNight({ day, night, isNight, box }: { day: string; night: string; isNight: boolean; box: number[] }) {
  const [seen, setSeen] = useState({ day: !isNight, night: isNight });
  useEffect(() => { setSeen((p) => ({ day: p.day || !isNight, night: p.night || isNight })); }, [isNight]);
  const style = place(box);
  return (
    <>
      {(seen.day || !isNight) && <img className="hs-img" src={day} alt="" draggable={false} style={{ ...style, opacity: isNight ? 0 : 1 }} />}
      {(seen.night || isNight) && <img className="hs-img" src={night} alt="" draggable={false} style={{ ...style, opacity: isNight ? 1 : 0 }} />}
    </>
  );
}

const STARS: [number, number, number][] = [
  [58, -6, 0.42], [71, 3, 0.3], [83, -9, 0.34], [90, 14, 0.28], [116, -8, 0.4], [124, 20, 0.34], [111, 28, 0.26],
  [47, 20, 0.36], [36, 32, 0.28], [22, 24, 0.4], [14, 44, 0.3], [30, 50, 0.24], [142, 34, 0.32], [77, -14, 0.24],
];

/** Himmel hinter der Szene: Tag und Nacht blenden ineinander und laufen nach
 *  unten in den Seitengrund (hell oder dunkel) aus. */
export function Sky({ night }: { night: boolean }) {
  return <div className={`sky ${night ? "night" : ""}`} aria-hidden="true"><i className="sky-day" /><i className="sky-night" /></div>;
}

/** Mond und Sterne hinter dem Dach, nur nachts. */
function NightSky({ show }: { show: boolean }) {
  return (
    <svg className={`hs-layer hs-night ${show ? "in" : ""}`} viewBox={VIEWBOX} aria-hidden="true">
      <defs>
        <radialGradient id="hs-moon" cx="36%" cy="32%" r="78%">
          <stop offset="0" stopColor="#fbfaf4" /><stop offset="0.62" stopColor="#ebe7da" /><stop offset="1" stopColor="#c2c1bd" />
        </radialGradient>
        <radialGradient id="hs-halo">
          <stop offset="0.3" stopColor="#e6ecfa" stopOpacity="0.2" /><stop offset="0.55" stopColor="#e6ecfa" stopOpacity="0.08" /><stop offset="1" stopColor="#e6ecfa" stopOpacity="0" />
        </radialGradient>
      </defs>
      {STARS.map(([x, y, r]) => <circle key={`${x},${y}`} className={y < 1 ? "high" : undefined} cx={x} cy={y} r={r} fill="#eef2fb" opacity={0.35 + r} />)}
      <g className="hs-moon">
        <circle cx="100" cy="4" r="15" fill="url(#hs-halo)" />
        <circle cx="100" cy="4" r="5.4" fill="url(#hs-moon)" />
        <g fill="#a9a89f" opacity="0.32">
          <ellipse cx="98.2" cy="2.7" rx="1.5" ry="1.2" /><ellipse cx="101.6" cy="5.6" rx="1.7" ry="1.3" />
          <circle cx="101.4" cy="1.6" r="0.7" /><circle cx="98.6" cy="6.4" r="0.6" />
        </g>
      </g>
    </svg>
  );
}

function Tag({ pos, icon, label, watts, tone, sub, link, onSky = false }: {
  pos: string; icon: IconName; label: string; watts: number; tone: string; sub?: string; link?: string;
  /** steht auf dem Nachthimmel: helle Schrift, egal welches Design */
  onSky?: boolean;
}) {
  const inner = (
    <>
      <span className="hs-tag-label"><Icon name={icon} size={15} />{label}</span>
      <span className="hs-tag-value num">{fmtW(watts)}</span>
      {sub && <span className="hs-tag-sub">{sub}</span>}
    </>
  );
  const cls = `hs-tag ${pos} tone-${tone} ${watts > 20 ? "on" : ""}`;
  const theme = onSky ? "dark" : undefined;
  return link ? <Link to={link} className={cls} data-theme={theme}>{inner}</Link> : <div className={cls} data-theme={theme}>{inner}</div>;
}

export function HomeScene({ snapshot, className = "", links = true, bare = false, onHouse, tapLabel }: {
  snapshot: Snapshot; className?: string; links?: boolean; onHouse?: () => void; tapLabel?: string;
  /** nur das Bild: ohne Werte, Leitungen und Mond (Fokus der Wand-Ansicht) */
  bare?: boolean;
}) {
  const { t } = useI18n();
  const night = sceneNight(snapshot);
  const list = slots(snapshot);
  const grid = snapshot.grid_power ?? 0;
  const bat = snapshot.battery;
  const batP = bat?.power ?? 0;
  const pv = snapshot.pv_power;
  const parts = new Set<Part>(list.map((s) => s.part));
  if (bat) parts.add("battery");

  const flows: { key: keyof typeof ROUTES; watts: number; dir: FlowDir; tone: string }[] = [
    { key: "pv", watts: pv, dir: pv > 20 ? "fwd" : "none", tone: "pv" },
    { key: "grid", watts: Math.abs(grid), dir: grid > 20 ? "rev" : grid < -20 ? "fwd" : "none", tone: grid < -20 ? "grid-export" : "grid-import" },
    ...(bat ? [{ key: "battery" as const, watts: Math.abs(batP), dir: (batP > 20 ? "fwd" : batP < -20 ? "rev" : "none") as FlowDir, tone: "battery" }] : []),
    ...list.map((s) => ({ key: s.part as keyof typeof ROUTES, watts: s.watts, dir: (s.watts > 20 ? "fwd" : "none") as FlowDir, tone: s.tone })),
  ];
  const summary = [
    `${t("flow.pv")} ${fmtW(pv)}`, `${t("flow.house")} ${fmtW(snapshot.house_power)}`,
    `${grid < -20 ? t("flow.exporting") : t("flow.importing")} ${fmtW(Math.abs(grid))}`,
    ...(bat ? [`${t("flow.battery")} ${fmtPct(bat.soc)}`] : []),
    ...list.map((s) => `${s.name} ${fmtW(s.watts)}`),
  ].join(", ");

  return (
    <div className={`hs ${night ? "night" : "day"} ${className}`}>
      <div className="hs-art" data-theme={night ? "dark" : undefined} role="img" aria-label={`${t("flow.title")}: ${summary}`}>
        {!bare && <NightSky show={night} />}
        <DayNight day={baseDay} night={baseNight} isNight={night} box={[0, 0, H.vw, H.vh]} />
        {/* Ruhende Leitungen zuerst, aktive darüber; die Impulse malt FlowCanvas */}
        {!bare && <svg className="hs-layer" viewBox={VIEWBOX} aria-hidden="true">
          {[...flows].sort((a, b) => Number(a.dir !== "none") - Number(b.dir !== "none")).map((f) => (
            <FlowPath key={f.key} d={ROUTES[f.key].d} len={ROUTES[f.key].len} dir={f.dir} watts={f.watts}
                      color={`var(--c-${f.tone})`} width={lineW(f.watts)} casing still />
          ))}
        </svg>}
        {!bare && <FlowCanvas key={night ? "night" : "day"} className="hs-layer" box={VIEW} flows={flows.map((f) => ({
          key: f.key, d: ROUTES[f.key].d, len: ROUTES[f.key].len, dir: f.dir, watts: f.watts,
          color: `--c-${f.tone}`, width: lineW(f.watts), tail: 17 }))} />}
        {ORDER.map((p) => (
          <div key={p} className={`hs-part ${parts.has(p) ? "in" : ""}`}>
            {parts.has(p) && <DayNight day={IMG[p][0]} night={IMG[p][1]} isNight={night} box={CUTS[p]} />}
          </div>
        ))}
      </div>
      {onHouse && <button type="button" className="hs-tap" aria-label={tapLabel ?? t("home.showFlow")} onClick={onHouse} />}
      {!bare && <>
      <Tag pos="tl" icon="sun" label={t("flow.pv")} watts={pv} tone="pv" onSky={night} />
      <Tag pos="tr" onSky={night} icon="grid" label={t("flow.grid")} watts={Math.abs(grid)} link={links ? "/tarif" : undefined}
           tone={grid < -20 ? "grid-export" : "grid-import"}
           sub={grid > 20 ? t("flow.importing") : grid < -20 ? t("flow.exporting") : t("home.balanced")} />
      <Tag pos="bl" icon="house" label={t("flow.house")} watts={snapshot.house_power} tone="house" />
      {bat && <Tag pos="br" icon="battery" label={`${t("flow.battery")} ${fmtPct(bat.soc)}`} watts={Math.abs(batP)} tone="battery"
                   link={links ? "/batterie" : undefined}
                   sub={batP > 20 ? t("flow.charging") : batP < -20 ? t("flow.discharging") : t("flow.idle")} />}
      </>}
    </div>
  );
}
