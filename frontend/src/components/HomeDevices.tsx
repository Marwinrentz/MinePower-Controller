/** Geräteliste der Handy-Übersicht: ein Eintrag je Gerät mit Bild, Zustand,
 *  Leistung, Füllstand und dem Handgriff, der am häufigsten gebraucht wird.
 *  Details liegen einen Tipp entfernt auf der Geräteseite. */
import { useMemo, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useI18n, type T } from "../i18n";
import { post } from "../lib/api";
import { carSentence, carState, heatSentence, withoutName } from "../lib/explain";
import { fmtDuration, fmtPct, fmtTemp, fmtW } from "../lib/format";
import { HEAT_LABEL, HEAT_TONE, devPower, devTemp, heatKind } from "../lib/heat";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { useDeviceCommand } from "../lib/useCommand";
import { boostPlan, boostTooHot, confirmBoost, confirmFast } from "../lib/deviceActions";
import { toast } from "../store/toast";
import { BatteryArt, CarArt, ClimateArt, HeatPumpArt, WaterArt } from "./FlowArt";
import { Icon } from "./icons";
import { ActionButton, AnimatedValue, Button, Segment, useCountdown } from "./ui";

function Row({ cls, tone, art, title, link, status, statusTone, watts, level, mark, meta, offline, children }: {
  cls: string; tone: string; art: ReactNode; title: string; link: string; status: string; statusTone?: string;
  watts: number; level?: number | null; mark?: number | null; meta?: string; offline?: boolean; children?: ReactNode;
}) {
  const pct = (v: number) => `${Math.max(0, Math.min(100, v))}%`;
  return (
    <li className={`hd ${cls} tone-${tone} ${watts > 20 ? "on" : ""} ${offline ? "offline" : ""}`}>
      <Link to={link} className="hd-top">
        <span className="hd-art" aria-hidden="true">{art}</span>
        <span className="hd-text">
          <span className="hd-title">{title}</span>
          <span className={`hd-status tone-${statusTone ?? "idle"}`}>{status}</span>
        </span>
        <span className="hd-side">
          <AnimatedValue className="hd-value" value={watts} format={fmtW} />
          {meta && <span className="hd-meta num">{meta}</span>}
        </span>
        <Icon name="chevron" size={16} />
      </Link>
      {level != null && (
        <span className="hd-bar" aria-hidden="true">
          <span className="hd-fill" style={{ width: pct(level) }} />
          {mark != null && <span className="hd-mark" style={{ left: pct(mark) }} />}
        </span>
      )}
      {children && <div className="hd-actions">{children}</div>}
    </li>
  );
}

function CarRow({ dev, t }: { dev: SnapshotDevice; t: T }) {
  const confirmed = useMemo(() => ({ override: dev.override ?? null }), [dev.override]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const override = cmd.shown<string | null>("override", confirmed.override);
  const s = carSentence(dev, t);
  const soc = typeof dev.data?.soc === "number" ? (dev.data.soc as number) : null;
  const value = override === "fast" ? "fast" : override === "stop" ? "stop" : "auto";
  const choose = async (v: string) => {
    if (v === "fast" && !(await confirmFast(t))) return;
    void cmd.send(v === "fast" ? "fast" : v === "stop" ? "stop" : "auto", undefined, { override: v === "auto" ? null : v });
  };
  return (
    <Row cls="quick-car" tone="car" title={dev.name} link={`/auto#dev-${dev.id}`} offline={!dev.online}
         art={<CarArt active={devPower(dev) > 20} present={carState(dev) !== "away"} />}
         status={withoutName(s.text, dev.name, t("dash.car"))} statusTone={s.tone} watts={devPower(dev)}
         level={soc} mark={dev.charge_limit_soc} meta={soc != null ? fmtPct(soc) : undefined}>
      <Segment size="md" ariaLabel={t("car.mode")} value={value} onChange={(v) => void choose(v)}
               pending={cmd.pending("override") ? value : null}
               options={[
                 { value: "auto", label: t("home.carAuto"), icon: "sun" },
                 { value: "fast", label: t("modes.car.fast"), icon: "bolt" },
                 { value: "stop", label: t("modes.car.off"), icon: "stop" },
               ]} />
    </Row>
  );
}

function HeatRow({ dev, t }: { dev: SnapshotDevice; t: T }) {
  const confirmed = useMemo(() => ({ boost: dev.boost === true }), [dev.boost]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const boost = cmd.shown("boost", confirmed.boost);
  const left = useCountdown(dev.boost ? dev.boost_state?.remaining_s : null);
  const kind = heatKind(dev);
  const temp = devTemp(dev), watts = devPower(dev), on = watts > 20;
  const s = heatSentence(dev, t);
  const self = dev.self_regulating === true;
  // Skala: Speicher 15–80 °C, Raum 10–35 °C
  const [lo, hi] = kind === "climate" ? [10, 35] : [15, 80];
  const pos = (v: number | null | undefined) => (v == null ? null : ((v - lo) / (hi - lo)) * 100);
  const byTime = self || (dev.boost_end_mode ?? "both") !== "temp";
  const toggle = async () => {
    if (!boost && !(await confirmBoost(dev, t))) return;
    void cmd.send(boost ? "boost_off" : "boost", undefined, { boost: !boost });
  };
  return (
    <Row cls="quick-water" tone={HEAT_TONE[kind]} title={dev.name || t(HEAT_LABEL[kind])} link={`/warmwasser#dev-${dev.id}`}
         offline={!dev.online}
         art={kind === "climate" ? <ClimateArt active={on} /> : kind === "water" ? <WaterArt active={on} temp={temp} />
           : <HeatPumpArt active={on} temp={temp} />}
         status={withoutName(s.text, dev.name, t(HEAT_LABEL[kind]))} statusTone={s.tone} watts={watts}
         level={pos(temp)} mark={self ? null : pos(dev.target_temp_c)} meta={temp != null ? fmtTemp(temp) : undefined}>
      <Button variant={boost ? "danger" : "primary"} block onClick={toggle} loading={cmd.pending("boost")}
              disabled={!boost && (!dev.online || boostTooHot(dev))}>
        <Icon name={boost ? "stop" : "boost"} size={18} />
        <span>{boost ? (self ? t("heat.releaseStop") : t("heat.boostStop")) : self ? t("heat.releaseStart") : t("heat.boostStart")}</span>
        <small className="num">
          {boost
            ? left != null && byTime ? t("heat.boostRemaining", { time: fmtDuration(left) })
              : t("heat.boostUntil", { temp: fmtTemp(dev.boost_state?.target_temp_c ?? dev.boost_temp_c) })
            : boostTooHot(dev) ? t("home.warmEnough") : boostPlan(dev, t)}
        </small>
      </Button>
    </Row>
  );
}

function BatteryRow({ snapshot, t }: { snapshot: Snapshot; t: T }) {
  const navigate = useNavigate();
  const manual = snapshot.battery_manual;
  const left = useCountdown(manual?.remaining_s);
  const bat = snapshot.battery!;
  const p = bat.power, plan = snapshot.battery_plan;
  const status = manual
    ? `${t(`bat.act.${manual.intent ?? (manual.mode === "force_charge" ? "charge" : "discharge")}`)} · ${t("bat.runningLeft", { time: fmtDuration(left) })}`
    : plan && plan.intent !== "auto" ? plan.reason
    : p > 30 ? t("flow.charging") : p < -30 ? t("flow.discharging") : t("flow.idle");
  const stop = async () => {
    try {
      await post("/api/battery/manual", { action: "auto" });
      toast.ok(t("bat.stopped"));
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <Row cls="quick-battery" tone="battery" title={t("bat.title")} link="/batterie" status={status}
         art={<BatteryArt soc={bat.soc} active={Math.abs(p) > 20} />}
         watts={Math.abs(p)} level={bat.soc} meta={fmtPct(bat.soc)}>
      {manual
        ? <ActionButton onClick={stop}><Icon name="auto" size={16} /> {t("bat.auto")}</ActionButton>
        : <Button block onClick={() => navigate("/batterie#manuell")}><Icon name="bolt" size={16} /> {t("bat.manualTitle")}</Button>}
    </Row>
  );
}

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
