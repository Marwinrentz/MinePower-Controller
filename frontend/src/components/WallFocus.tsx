/** Fokus der Wand-Ansicht: aus fünf Metern lesbar.
 *
 *  Dieselbe Geschichte wie die Hausszene, nur näher heran: links die Sonne,
 *  rechts das Netz, in der Mitte das Haus. Eine dicke Leitung zeigt, woher der
 *  Strom gerade kommt. Darunter die Füllstände. Keine Beschriftung, weil sie
 *  aus der Ferne niemand liest; Screenreader bekommen sie trotzdem.
 *
 *  Maß: Aus 5 m braucht eine Ziffer rund 15 mm Höhe. Auf einem 11-Zoll-Tablet
 *  sind das etwa 75 px, die Größen in home.css (--f) halten das ein.
 */
import { useLayoutEffect, useRef, useState } from "react";
import { useI18n } from "../i18n";
import { carState } from "../lib/explain";
import { fmtNum } from "../lib/format";
import { HEAT_ICON, HEAT_TONE, devPower, devTemp, heatKind } from "../lib/heat";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { GridArt, PvArt } from "./FlowArt";
import { FlowCanvas } from "./FlowCanvas";
import { FlowPath, type FlowDir } from "./FlowPath";
import { HomeScene } from "./HomeScene";
import { Icon, type IconName } from "./icons";

type T = (k: string, v?: Record<string, string | number>) => string;

/** Weniger Stellen als sonst: Aus der Ferne zählt die Größenordnung. */
function short(watts: number): [string, string] {
  const w = Math.abs(watts);
  if (w < 20) return ["0", "W"];
  return w < 995 ? [fmtNum(Math.round(w / 10) * 10), "W"] : [fmtNum(w / 1000, 1), "kW"];
}

/** Ein bis drei Wörter. Reihenfolge = Dringlichkeit, wie in der Haus-Ansicht. */
export function focusState(s: Snapshot, connected: boolean, t: T): { tone: string; text: string } {
  const devices = s.devices.filter((d) => d.enabled);
  if (!connected) return { tone: "warn", text: t("wall.noLink") };
  if (s.safety || devices.some((d) => d.command_error)) return { tone: "err", text: t("wall.fault") };
  if (s.paused) return { tone: "warn", text: t("wall.paused") };
  if (devices.some((d) => !d.online)) return { tone: "warn", text: t("wall.offline") };
  const grid = s.grid_power ?? 0, battery = Math.max(0, -(s.battery?.power ?? 0));
  if (s.waste_w > 150 || grid < -150) return { tone: "", text: t("wall.surplus") };
  // Kleine Mengen zählen nicht: Beim Nachregeln fließt immer etwas hin und her
  const small = Math.max(100, 0.1 * (s.pv_power + battery + Math.max(0, grid)));
  if (grid <= small && battery <= small) return { tone: "", text: t(s.pv_power > 20 ? "wall.sun" : "wall.balanced") };
  const most = Math.max(s.pv_power, battery, grid);
  return { tone: "", text: t(most === grid ? "wall.fromGrid" : most === battery ? "wall.fromBattery" : "wall.mostlySun") };
}

type Store = { key: string; icon: IconName; tone: string; name: string; value: string; unit: string; level: number; trend: -1 | 0 | 1; away?: boolean };

function carStore(d: SnapshotDevice): Store {
  const soc = typeof d.data?.soc === "number" ? d.data.soc : null, watts = devPower(d), state = carState(d);
  const [value, unit] = soc != null ? [fmtNum(Math.round(soc)), "%"] : watts > 20 ? short(watts) : ["–", ""];
  return { key: `d${d.id}`, icon: "car", tone: "car", name: d.name, value, unit, level: soc ?? 0, trend: watts > 20 ? 1 : 0,
           away: !d.online || state === "away" || state === "unplugged" };
}

function heatStore(d: SnapshotDevice): Store {
  const kind = heatKind(d), temp = devTemp(d), watts = devPower(d);
  const [lo, hi] = kind === "climate" ? [10, 35] : [15, 80];
  const [value, unit] = temp != null ? [fmtNum(Math.round(temp)), "°C"] : watts > 20 ? short(watts) : ["–", ""];
  return { key: `d${d.id}`, icon: HEAT_ICON[kind], tone: HEAT_TONE[kind], name: d.name, value, unit,
           level: temp != null ? ((temp - lo) / (hi - lo)) * 100 : 0, trend: watts > 20 ? 1 : 0, away: !d.online };
}

/** Höchstens vier, sonst wird es zu klein für die Entfernung. Der Rest steht in der Haus-Ansicht. */
function stores(s: Snapshot, t: T): Store[] {
  const devs = s.devices.filter((d) => d.enabled), b = s.battery;
  return [
    ...(b ? [{ key: "bat", icon: "battery" as const, tone: "battery", name: t("flow.battery"), value: fmtNum(Math.round(b.soc)), unit: "%",
               level: b.soc, trend: (b.power > 30 ? 1 : b.power < -30 ? -1 : 0) as Store["trend"] }] : []),
    ...devs.filter((d) => d.category === "wallbox").map(carStore),
    ...devs.filter((d) => d.category === "water_heater").map(heatStore),
  ].slice(0, 4);
}

const VH = 120;                       // Höhe des Bildes in Zeicheneinheiten
const TILE = 120, HOUSE = 152;        // Breite von Kachel und Haus
const Y = 78;                         // Höhe der Leitungen

export function WallFocus({ snapshot, connected, clock, onHouse }: { snapshot: Snapshot; connected: boolean; clock: string; onHouse: () => void }) {
  const { t } = useI18n();
  const art = useRef<HTMLDivElement>(null);
  const [vw, setVw] = useState(500);
  useLayoutEffect(() => {
    const el = art.current;
    if (!el) return;
    const ro = new ResizeObserver(() => { if (el.clientHeight) setVw(Math.round((el.clientWidth / el.clientHeight) * VH)); });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const state = focusState(snapshot, connected, t);
  const list = stores(snapshot, t);
  const pv = snapshot.pv_power, grid = snapshot.grid_power ?? 0;
  const gridTone = grid < -20 ? "grid-export" : "grid-import";
  const from = TILE - 16, left = (vw - HOUSE) / 2 + 8, right = (vw + HOUSE) / 2 - 8, to = vw - TILE + 16;
  const flows: { key: string; d: string; len: number; dir: FlowDir; watts: number; tone: string }[] = [
    { key: "pv", d: `M ${from} ${Y} L ${left} ${Y}`, len: left - from, dir: pv > 20 ? "fwd" : "none", watts: pv, tone: "pv" },
    { key: "grid", d: `M ${to} ${Y} L ${right} ${Y}`, len: to - right, dir: grid > 20 ? "fwd" : grid < -20 ? "rev" : "none", watts: Math.abs(grid), tone: gridTone },
  ];
  // Stärke nach Anteil: Man sieht auf einen Blick, wer gerade am meisten liefert
  const most = Math.max(500, pv, Math.abs(grid));
  const thick = (watts: number) => 3 + 6 * Math.min(1, watts / most);
  const streams = [
    { key: "pv", name: t("flow.pv"), watts: pv }, { key: "house", name: t("flow.house"), watts: snapshot.house_power },
    { key: "grid", name: Math.abs(grid) < 20 ? t("flow.grid") : t(grid < 0 ? "flow.exporting" : "flow.importing"), watts: grid },
  ];

  return (
    <div className="wf">
      <header className={`wf-head tone-${state.tone}`}>
        <h1>{state.text}</h1>
        <span className="num">{clock}</span>
      </header>

      <section className="wf-flow">
        <div className="wf-art" ref={art}>
          <svg className="wf-lines" viewBox={`0 0 ${vw} ${VH}`} aria-hidden="true">
            {flows.map((f) => <FlowPath key={f.key} d={f.d} len={f.len} dir={f.dir} watts={f.watts} color={`var(--c-${f.tone})`} width={thick(f.watts)} still />)}
          </svg>
          <FlowCanvas className="wf-lines" box={[0, 0, vw, VH]} flows={flows.map(({ tone, ...f }) => ({ ...f, color: `--c-${tone}`, width: thick(f.watts), tail: f.len * 0.7 }))} />
          <div className={`wf-tile ${pv > 20 ? "" : "rest"}`}><PvArt active={false} /></div>
          <button type="button" className="wf-house" onClick={onHouse} aria-label={t("wall.showHouse")}><HomeScene snapshot={snapshot} bare /></button>
          <div className={`wf-tile end ${Math.abs(grid) > 20 ? "" : "rest"}`}><GridArt /></div>
        </div>
        <dl className={`wf-streams ${streams.some((s) => short(s.watts)[0].length > 3) ? "long" : ""}`}>
          {streams.map((s) => {
            const [value, unit] = short(s.watts);
            return <div key={s.key}><dt className="sr-only">{s.name}</dt><dd className="num">{value}<small>{unit}</small></dd></div>;
          })}
        </dl>
      </section>

      {list.length > 0 && (
        <dl className={`wf-stores n${list.length} ${list.some((s) => s.value.length > 2) ? "long" : ""}`}>
          {list.map((s) => (
            <div key={s.key} className={`wf-store tone-${s.tone} ${s.away ? "away" : ""}`}>
              <dt><Icon name={s.icon} size={64} filled /><span className="sr-only">{s.name}</span></dt>
              <dd className="num">
                {s.value}
                <span className="wf-unit">
                  {s.trend !== 0 && (
                    <svg className={s.trend < 0 ? "down" : ""} viewBox="0 0 10 10" role="img" aria-label={t(s.trend < 0 ? "flow.discharging" : "wall.active")}><path d="M5 1 9.6 9H.4z" /></svg>
                  )}
                  <small>{s.unit}</small>
                </span>
              </dd>
              <span className="wf-bar" aria-hidden="true"><i style={{ transform: `scaleX(${Math.max(0, Math.min(1, s.level / 100))})` }} /></span>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
