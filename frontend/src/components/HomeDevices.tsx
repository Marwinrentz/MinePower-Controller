/** Geräteliste der Handy-Übersicht: eine Karte je Gerät, alle gleich gebaut.
 *  Oben Gerät und Zustand, darunter Leistung links und Füllstand mit Ziel
 *  rechts, unten die Bedienung. Details liegen einen Tipp entfernt auf der Geräteseite. */
import { memo, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useI18n, type T } from "../i18n";
import { carSentence, heatSentence, shortSentence, withoutName } from "../lib/explain";
import { fmtDuration, fmtPct, fmtTemp, fmtW } from "../lib/format";
import { HEAT_ICON, HEAT_LABEL, HEAT_TONE, devPower, devTemp, heatKind } from "../lib/heat";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { BatteryControl, CarControl, HeatControl, batterySteerable } from "./DeviceControls";
import { Icon, type IconName } from "./icons";
import { useCountdown } from "./ui";
import { st } from "../i18n/server";

const line = (text: string) => text.replace(/\.$/, "");

/** Hat sich am Gerät etwas Sichtbares geändert? Der Zeitstempel der letzten
 *  Meldung ändert sich immer und zählt nicht. Verschachtelte Werte behalten
 *  ihre Referenz (lib/quiet.ts, share). */
function sameRow(a: { dev: SnapshotDevice; t: T }, b: { dev: SnapshotDevice; t: T }): boolean {
  if (a.t !== b.t) return false;
  const x = a.dev as Record<string, unknown>, y = b.dev as Record<string, unknown>;
  const keys = Object.keys(y);
  return keys.length === Object.keys(x).length && keys.every((k) => k === "last_seen" || Object.is(x[k], y[k]));
}

function Row({ cls, tone, icon, title, link, status, statusTone, watts, value, target, level, mark, offline, children }: {
  cls: string; tone: string; icon: IconName; title: string; link: string; status: string; statusTone?: string;
  watts: number; value?: string | null; target?: string | null; level?: number | null; mark?: number | null;
  offline?: boolean; children?: ReactNode;
}) {
  const pct = (v: number) => `${Math.max(0, Math.min(100, v))}%`;
  return (
    <li className={`hd ${cls} tone-${tone} ${watts > 20 ? "on" : ""} ${offline ? "offline" : ""}`}>
      <div className="hd-head">
        <Link to={link} className="hd-link">
          <span className="hd-icon"><Icon name={icon} filled size={22} /></span>
          <span className="hd-text">
            <span className="hd-title">{title}</span>
            <span className={`hd-status tone-${statusTone ?? "idle"}`}>{line(status)}</span>
          </span>
          <Icon name="chevron" size={16} className="hd-go" />
        </Link>
      </div>
      <div className="hd-figures">
        <span className="hd-value num">{fmtW(watts)}</span>
        <span className="hd-level num">
          {target && <span className="hd-target">{target}</span>}
          {value && <strong>{value}</strong>}
        </span>
      </div>
      {level != null && (
        <span className="hd-bar" aria-hidden="true">
          <span className="hd-fill" style={{ width: pct(level) }} />
          {mark != null && <span className="hd-mark" style={{ left: pct(mark) }} />}
        </span>
      )}
      {children}
    </li>
  );
}

const CarRow = memo(function CarRow({ dev, t }: { dev: SnapshotDevice; t: T }) {
  const s = carSentence(dev, shortSentence(t));
  const soc = typeof dev.data?.soc === "number" ? (dev.data.soc as number) : null;
  return (
    <Row cls="quick-car" tone="car" title={dev.name} link={`/auto#dev-${dev.id}`} offline={!dev.online} icon="car"
         status={withoutName(s.text, dev.name, t("dash.car"))} statusTone={s.tone} watts={devPower(dev)}
         level={soc} mark={dev.charge_limit_soc}
         value={soc != null ? fmtPct(soc) : null}
         target={soc != null && dev.charge_limit_soc != null ? t("tariff.limit", { limit: fmtPct(dev.charge_limit_soc) }) : null}>
      <CarControl dev={dev} t={t} />
    </Row>
  );
}, sameRow);

const HeatRow = memo(function HeatRow({ dev, t }: { dev: SnapshotDevice; t: T }) {
  const kind = heatKind(dev), temp = devTemp(dev), self = dev.self_regulating === true;
  const s = heatSentence(dev, shortSentence(t));
  // Leiste nur beim Speicher (15–80 °C): Wärmepumpe und Klima regeln selbst,
  // eine Raumtemperatur ist kein Füllstand.
  const pos = (v: number | null | undefined) => (self || v == null ? null : ((v - 15) / 65) * 100);
  return (
    <Row cls="quick-water" tone={HEAT_TONE[kind]} title={dev.name || t(HEAT_LABEL[kind])} link={`/warmwasser#dev-${dev.id}`}
         offline={!dev.online} icon={HEAT_ICON[kind]}
         status={withoutName(s.text, dev.name, t(HEAT_LABEL[kind]))} statusTone={s.tone} watts={devPower(dev)}
         level={pos(temp)} mark={pos(dev.target_temp_c)} value={temp != null ? fmtTemp(temp) : null}
         target={!self && dev.target_temp_c != null ? `${t("heat.target")} ${fmtTemp(dev.target_temp_c)}` : null}>
      <HeatControl dev={dev} t={t} />
    </Row>
  );
}, sameRow);

const BatteryRow = memo(function BatteryRow({ snapshot, t }: { snapshot: Snapshot; t: T }) {
  const manual = snapshot.battery_manual;
  const left = useCountdown(manual?.remaining_s);
  const bat = snapshot.battery!;
  const p = bat.power, plan = snapshot.battery_plan, reserve = snapshot.battery_reserve_soc;
  const status = manual
    ? `${t(`bat.act.${manual.intent ?? (manual.mode === "force_charge" ? "charge" : "discharge")}`)} · ${t("bat.runningLeft", { time: fmtDuration(left) })}`
    : plan && plan.intent !== "auto" ? st(plan.reason)
    : p > 30 ? t("home.sBatCharging") : p < -30 ? t("home.sBatDischarging") : t("home.sBatIdle");
  return (
    <Row cls="quick-battery" tone="battery" title={t("bat.title")} link="/batterie" status={status}
         icon="battery" watts={Math.abs(p)} level={bat.soc} value={fmtPct(bat.soc)}
         mark={reserve} target={reserve != null ? `${t("bat.reserve")} ${fmtPct(reserve)}` : null}>
      {batterySteerable(snapshot) && <BatteryControl snapshot={snapshot} t={t} />}
    </Row>
  );
}, (a, b) => a.t === b.t && (["battery", "battery_manual", "battery_plan", "battery_reserve_soc", "devices"] as const)
  .every((k) => Object.is(a.snapshot[k], b.snapshot[k])));

export function HomeDevices({ snapshot }: { snapshot: Snapshot }) {
  const { t } = useI18n();
  const devs = snapshot.devices.filter((d) => d.enabled);
  return (
    <section className="hd-section" aria-labelledby="hd-title">
      <h2 id="hd-title">{t("home.devices")}</h2>
      <ul className="hd-list">
        {devs.filter((d) => d.category === "wallbox").map((d) => <CarRow key={d.id} dev={d} t={t} />)}
        {devs.filter((d) => d.category === "water_heater").map((d) => <HeatRow key={d.id} dev={d} t={t} />)}
        {snapshot.battery && <BatteryRow snapshot={snapshot} t={t} />}
      </ul>
    </section>
  );
}
