/** Schnellzugriff im Blatt „Mehr“: Boost, Sofort laden, Auto aus. */
import { useMemo, useRef } from "react";
import { useI18n } from "../i18n";
import { boostTooHot, confirmBoost, confirmFast } from "../lib/deviceActions";
import { carState } from "../lib/explain";
import { fmtClock, fmtDuration, fmtTemp } from "../lib/format";
import type { Snapshot, SnapshotDevice } from "../lib/types";
import { useDeviceCommand } from "../lib/useCommand";
import { useLive } from "../store/live";
import { Icon } from "./icons";
import { Button, useCountdown } from "./ui";

/** Die drei Handgriffe, für die man die App am Handy öffnet – unten, im
 *  Daumenbereich, über der Tab-Leiste. Jeder Knopf zeigt sofort, was er
 *  bewirkt hat (optimistisch), und was gerade läuft (Restzeit). */
function ActionBar({ water, car }: { water?: SnapshotDevice; car?: SnapshotDevice }) {
  const { t } = useI18n();
  const wConfirmed = useMemo(() => ({ boost: water?.boost === true }), [water?.boost]);
  const wCmd = useDeviceCommand(water?.id ?? -1, wConfirmed);
  const boost = wCmd.shown("boost", wConfirmed.boost);
  const left = useCountdown(water?.boost ? water.boost_state?.remaining_s : null);
  const cConfirmed = useMemo(() => ({ override: car?.override ?? null }), [car?.override]);
  const cCmd = useDeviceCommand(car?.id ?? -1, cConfirmed);
  const override = cCmd.shown<string | null>("override", cConfirmed.override);
  const plugged = car ? ["charging", "waiting", "asleep", "complete"].includes(carState(car)) : false;
  if (!water && !car) return null;

  return (
    <nav className="action-bar" aria-label={t("home.quick")}>
      {water && (
        <Button className={`action ${boost ? "on" : ""}`} pressed={boost} loading={wCmd.pending("boost")}
                disabled={!water.online || (!boost && boostTooHot(water))}
                onClick={async () => {
                  if (!boost && !(await confirmBoost(water, t))) return;
                  void wCmd.send(boost ? "boost_off" : "boost", undefined, { boost: !boost });
                }}>
          <Icon name="boost" size={20} />
          <span className="action-text">
            <span>{boost ? t("home.actBoostOn") : t("home.actBoost")}</span>
            <small className="num">{boost && left != null ? fmtDuration(left) : fmtTemp(Number(water.data?.temperature_c ?? NaN))}</small>
          </span>
        </Button>
      )}
      {car && (
        <Button className={`action ${override === "fast" ? "on" : ""}`} pressed={override === "fast"}
                loading={cCmd.pending("override")} disabled={!car.online || (!plugged && override !== "fast")}
                onClick={async () => {
                  if (override !== "fast" && !(await confirmFast(t))) return;
                  void cCmd.send(override === "fast" ? "auto" : "fast", undefined,
                                 { override: override === "fast" ? null : "fast" });
                }}>
          <Icon name="bolt" size={20} />
          <span className="action-text">
            <span>{override === "fast" ? t("home.actFastOn") : t("home.actFast")}</span>
            <small>{t(`car.state.${carState(car)}`)}</small>
          </span>
        </Button>
      )}
      {car && (
        <Button className={`action ${override === "stop" ? "on" : ""}`} pressed={override === "stop"}
                loading={cCmd.pending("override")} disabled={!car.online}
                onClick={() => cCmd.send(override === "stop" ? "auto" : "stop", undefined,
                                         { override: override === "stop" ? null : "stop" })}>
          <Icon name={override === "stop" ? "play" : "power"} size={20} />
          <span className="action-text">
            <span>{override === "stop" ? t("home.actResume") : t("home.actStop")}</span>
            <small>{car.override_state?.until && override === "stop"
              ? t("home.actUntil", { time: fmtClock(car.override_state.until) }) : t("home.actStopHint")}</small>
          </span>
        </Button>
      )}
    </nav>
  );
}

/** Das Blatt wartet fertig aufgebaut unter dem Rand. Solange es zu ist
 *  (`live` aus), rechnet es bei neuen Messwerten nicht mit. */
export function QuickBar({ live }: { live: boolean }) {
  const last = useRef<Snapshot | null>(null);
  const snapshot = useLive((s) => (live || !last.current ? (last.current = s.snapshot) : last.current));
  if (!snapshot) return null;
  const devices = snapshot.devices.filter((d) => d.enabled);
  return <ActionBar water={devices.find((d) => d.category === "water_heater")}
                    car={devices.find((d) => d.category === "wallbox")} />;
}
