/** Gemeinsames zu Boost und Sofort-Laden: Beschreibung und Rückfrage am Touchscreen. */
import { confirmTouch } from "../components/Confirm";
import { fmtDuration, fmtTemp } from "./format";
import type { SnapshotDevice } from "./types";

export function boostPlan(dev: SnapshotDevice, t: (k: string, v?: Record<string, string | number>) => string): string {
  const endMode = dev.boost_end_mode ?? "both";
  const time = fmtDuration((dev.boost_duration_min ?? 60) * 60);
  const temp = fmtTemp(dev.boost_temp_c);
  // Wärmepumpe/Klima: Freigabe von Hand endet nach Zeit
  if (dev.self_regulating) return t("heat.releasePlan", { time });
  if (endMode === "time") return t("heat.boostPlanTime", { time });
  if (endMode === "temp") return t("heat.boostPlanTemp", { temp });
  return t("heat.boostPlan", { time, temp });
}

/** Boost wäre wirkungslos: Das Wasser ist schon wärmer als das Boost-Ziel und
 *  der Boost endet nach Temperatur (bei 'nur Zeit" heizt er trotzdem). */
export function boostTooHot(dev: SnapshotDevice): boolean {
  if (dev.self_regulating) return false;
  const temp = typeof dev.data?.temperature_c === "number" ? (dev.data.temperature_c as number) : null;
  return !dev.boost && temp != null && dev.boost_temp_c != null && temp >= dev.boost_temp_c
    && (dev.boost_end_mode ?? "both") !== "time";
}

/** Am Touchscreen kurz nachfragen (mit Maus sofort): Ein Tipp am Rand
 *  beim Scrollen soll keinen Boost und keine Volllast auslösen. */
export function confirmBoost(dev: SnapshotDevice, t: (k: string, v?: Record<string, string | number>) => string) {
  return confirmTouch({ title: t("confirm.boostTitle"), icon: "boost", confirmLabel: t("heat.boostStart"),
                        text: t("confirm.boostText", { plan: boostPlan(dev, t) }) });
}

export function confirmFast(t: (k: string) => string) {
  return confirmTouch({ title: t("confirm.fastTitle"), icon: "bolt", confirmLabel: t("modes.car.fast"),
                        text: t("confirm.fastText") });
}
