/** Bedienung je Gerät als Auswahl – überall gleich gebaut (Handy-Übersicht und
 *  Schnellzugriff am Desktop): Auto und Wärmegeräte mit ihren Betriebsarten,
 *  dazu der Boost; die Batterie mit Normal, Laden und Halten. */
import { useEffect, useMemo, useState } from "react";
import type { T } from "../i18n";
import { post } from "../lib/api";
import { boostTooHot, confirmBoost, confirmFast } from "../lib/deviceActions";
import { fmtDuration } from "../lib/format";
import { HEAT_MODES, HEAT_MODE_ICON, type HeatMode } from "../lib/heat";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { useDeviceCommand } from "../lib/useCommand";
import { toast } from "../store/toast";
import { confirmTouch } from "./Confirm";
import { Icon, type IconName } from "./icons";
import { Button, Segment, type SegmentOption } from "./ui";

type CarMode = "pv_only" | "min_pv" | "pv_price" | "target" | "fast" | "off";
const CAR_ICON: Record<CarMode, IconName> = { pv_only: "sun", min_pv: "plug", pv_price: "price", target: "clock", fast: "bolt", off: "power" };

/** Auto: dieselben Betriebsarten wie auf der Detailseite. Platz ist für vier;
 *  läuft gerade eine der selteneren (Minimum, Zielladung), steht sie an
 *  zweiter Stelle. */
export function CarControl({ dev, t, size }: { dev: SnapshotDevice; t: T; size?: "md" | "lg" }) {
  const confirmed = useMemo(() => ({ mode: dev.mode ?? "pv_only", override: dev.override ?? null }), [dev.mode, dev.override]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const override = cmd.shown<string | null>("override", confirmed.override);
  const mode = cmd.shown<string>("mode", confirmed.mode) as CarMode;
  const value: CarMode = override === "fast" ? "fast" : override === "stop" ? "off" : mode;
  const choose = async (v: CarMode) => {
    if (v === "off") return void cmd.send("stop", undefined, { override: "stop" });
    if (v === "fast") {
      if (!(await confirmFast(t))) return;
      return void cmd.send("fast", undefined, { override: "fast" });
    }
    if (override) await cmd.send("auto", undefined, { override: null });
    if (mode !== v) await cmd.send("set_mode", v, { mode: v });
  };
  const second: CarMode = mode === "min_pv" || mode === "target" ? mode : "pv_price";
  return (
    <Segment<CarMode> size={size} ariaLabel={t("car.mode")} value={value} onChange={(v) => void choose(v)}
             pending={cmd.pending("mode") || cmd.pending("override") ? value : null}
             options={(["pv_only", second, "fast", "off"] as CarMode[]).map((m) => ({ value: m, label: t(`modes.car.${m}`), icon: CAR_ICON[m] }))} />
  );
}

/** Warmwasser, Wärmepumpe, Klima: dieselben Betriebsarten wie auf der
 *  Detailseite, darunter der Boost (bei Selbstreglern die Freigabe). */
export function HeatControl({ dev, t, size }: { dev: SnapshotDevice; t: T; size?: "md" | "lg" }) {
  const confirmed = useMemo(() => ({ mode: dev.mode ?? "pv_only", boost: dev.boost === true }), [dev.mode, dev.boost]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const mode = cmd.shown<string>("mode", confirmed.mode) as HeatMode;
  const boost = cmd.shown<boolean>("boost", confirmed.boost);
  const self = dev.self_regulating === true;
  const toggle = async () => {
    if (!boost && !(await confirmBoost(dev, t))) return;
    void cmd.send(boost ? "boost_off" : "boost", undefined, { boost: !boost });
  };
  return (
    <div className="heat-control">
      <Segment<HeatMode> size={size} ariaLabel={`${dev.name}: ${t("heat.mode")}`} value={mode}
               onChange={(v) => void cmd.send("set_mode", v, { mode: v })} pending={cmd.pending("mode") ? mode : null}
               options={HEAT_MODES.map((m) => ({ value: m, label: t(`modes.water.${m}`), icon: HEAT_MODE_ICON[m] }))} />
      <Button className={`heat-boost ${boost ? "on" : ""}`} pressed={boost} loading={cmd.pending("boost")} onClick={() => void toggle()}
              disabled={!boost && (!dev.online || boostTooHot(dev))}>
        <Icon name={boost ? "stop" : "boost"} size={18} />
        {t(boost ? (self ? "heat.releaseStop" : "heat.boostStop") : (self ? "heat.releaseStart" : "heat.boostStart"))}
      </Button>
    </div>
  );
}

/** Lässt sich der Speicher mit einem Tipp steuern? Bei mehreren Speichern oder
 *  fehlender Freigabe führt der Weg über die Batterie-Seite. */
export function batterySteerable(s: Snapshot): boolean {
  const bats = s.devices.filter((d) => d.enabled && d.category === "battery");
  return bats.length === 1 && bats[0].control_enabled !== false && bats[0].control_capable !== false;
}

export function BatteryControl({ snapshot, t, size }: { snapshot: Snapshot; t: T; size?: "md" | "lg" }) {
  const m = snapshot.battery_manual;
  const real = !m ? "auto" : m.intent ?? (m.mode === "force_charge" ? "charge" : m.mode === "force_discharge" ? "discharge" : "hold");
  const [want, setWant] = useState<string | null>(null);
  useEffect(() => { setWant(null); }, [real]);
  const value = want ?? real;
  const choose = async (v: string) => {
    if (want) return;                                              // kein Doppeltipp
    if (v !== "auto" && !(await confirmTouch({
      title: `${t(`bat.act.${v}`)}?`, confirmLabel: t(`bat.act.${v}`), icon: v === "charge" ? "bolt" : "shield",
      text: t("confirm.batteryText", { time: fmtDuration(3600) }),
    }))) return;
    setWant(v);
    // Bestätigt der Messwert den Wunsch nie, zeigt die Auswahl wieder die Wirklichkeit
    window.setTimeout(() => setWant((w) => (w === v ? null : w)), 25_000);
    try {
      await post("/api/battery/manual", v === "auto" ? { action: v } : { action: v, minutes: 60 });
      toast.ok(v === "auto" ? t("home.batNormalOn") : t("bat.started"));
    } catch (e) {
      setWant(null);
      toast.err(e instanceof Error ? e.message : String(e));
    }
  };
  // Läuft ein selteneres Kommando (Entladen, ganz sperren), steht es an dritter Stelle
  const third: SegmentOption<string> = value === "discharge" ? { value, label: t("bat.act.discharge"), icon: "arrowDown" }
    : value === "hold" ? { value, label: t("home.batLocked"), icon: "lock" }
    : { value: "no_discharge", label: t("home.batKeep"), icon: "shield", title: t("bat.act.no_discharge") };
  return (
    <Segment size={size} ariaLabel={t("bat.manualTitle")} value={value} onChange={(v) => void choose(v)} pending={want}
             options={[{ value: "auto", label: t("home.batNormal"), icon: "battery" },
                       { value: "charge", label: t("bat.act.charge"), icon: "bolt" }, third]} />
  );
}
