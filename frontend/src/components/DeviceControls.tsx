/** Bedienung je Gerät als Auswahl – überall gleich gebaut (Handy-Übersicht und
 *  Schnellzugriff am Desktop): links Automatik, in der Mitte der Eingriff,
 *  rechts Aus bzw. Sperren. Was gerade gilt, ist markiert. */
import { useEffect, useMemo, useState } from "react";
import type { T } from "../i18n";
import { post } from "../lib/api";
import { boostTooHot, confirmBoost, confirmFast } from "../lib/deviceActions";
import { fmtDuration } from "../lib/format";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { useDeviceCommand } from "../lib/useCommand";
import { toast } from "../store/toast";
import { confirmTouch } from "./Confirm";
import { Segment, type SegmentOption } from "./ui";

export function CarControl({ dev, t, size }: { dev: SnapshotDevice; t: T; size?: "md" | "lg" }) {
  const confirmed = useMemo(() => ({ override: dev.override ?? null }), [dev.override]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const override = cmd.shown<string | null>("override", confirmed.override);
  const value = override === "fast" ? "fast" : override === "stop" ? "stop" : "auto";
  const choose = async (v: string) => {
    if (v === "fast" && !(await confirmFast(t))) return;
    void cmd.send(v, undefined, { override: v === "auto" ? null : v });
  };
  return (
    <Segment size={size} ariaLabel={t("car.mode")} value={value} onChange={(v) => void choose(v)}
             pending={cmd.pending("override") ? value : null}
             options={[
               { value: "auto", label: t("home.carAuto"), icon: "auto" },
               { value: "fast", label: t("modes.car.fast"), icon: "bolt" },
               { value: "stop", label: t("modes.car.off"), icon: "power" },
             ]} />
  );
}

/** Warmwasser, Wärmepumpe, Klima: Automatik, Boost (bzw. Freigabe), Aus. */
export function HeatControl({ dev, t, size }: { dev: SnapshotDevice; t: T; size?: "md" | "lg" }) {
  const real = dev.boost ? "boost" : dev.mode === "off" ? "off" : "auto";
  const confirmed = useMemo(() => ({ choice: real }), [real]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const value = cmd.shown<string>("choice", real);
  const self = dev.self_regulating === true;
  const choose = async (v: string) => {
    if (v === "boost") {
      if (await confirmBoost(dev, t)) void cmd.send("boost", undefined, { choice: v });
    } else if (v === "auto") {
      void cmd.send("auto", undefined, { choice: v });
    } else if (dev.mode === "off") {
      void cmd.send("boost_off", undefined, { choice: v });       // war schon aus, nur der Boost läuft
    } else {
      void cmd.send("set_mode", "off", { choice: v });
    }
  };
  return (
    <Segment size={size} ariaLabel={`${dev.name}: ${t("heat.mode")}`} value={value} onChange={(v) => void choose(v)}
             pending={cmd.pending("choice") ? value : null}
             options={[
               { value: "auto", label: t("home.carAuto"), icon: "auto" },
               { value: "boost", label: self ? t("home.release") : t("home.actBoost"), icon: "boost",
                 disabled: value !== "boost" && (!dev.online || boostTooHot(dev)) },
               { value: "off", label: t("modes.water.off"), icon: "power" },
             ]} />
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
      toast.ok(v === "auto" ? t("bat.stopped") : t("bat.started"));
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
             options={[{ value: "auto", label: t("bat.act.auto"), icon: "auto" },
                       { value: "charge", label: t("bat.act.charge"), icon: "bolt" }, third]} />
  );
}
