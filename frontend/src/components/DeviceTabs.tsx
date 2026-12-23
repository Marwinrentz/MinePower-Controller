/** Mehrere Geräte einer Art (Wärme, Autos): oben die Auswahl, darunter nur das
 *  gewählte Gerät. Vorher standen alle untereinander, mit Bildern und
 *  Diagrammen für jedes. Die Seite war lang und am Handy träge.
 *
 *  Die Adresse (#dev-12) wählt vor, so führen Links aus Übersicht und
 *  Energiefluss direkt zum richtigen Gerät.
 */
import { useLocation, useNavigate } from "react-router-dom";
import type { SnapshotDevice } from "../lib/types";
import { Icon, type IconName } from "./icons";

export type DeviceTab = { dev: SnapshotDevice; icon: IconName; tone: string; value: string; on: boolean };

export function useSelectedDevice(devices: SnapshotDevice[]): [SnapshotDevice | undefined, (id: number) => void] {
  const { hash, pathname } = useLocation();
  const navigate = useNavigate();
  const id = Number(/^#dev-(\d+)$/.exec(hash)?.[1]);
  return [devices.find((d) => d.id === id) ?? devices[0], (next) => navigate(`${pathname}#dev-${next}`, { replace: true })];
}

export function DeviceTabs({ tabs, selected, onSelect, label }: {
  tabs: DeviceTab[]; selected: number; onSelect: (id: number) => void; label: string;
}) {
  if (tabs.length < 2) return null;
  return (
    <div className="dev-tabs" role="radiogroup" aria-label={label}>
      {tabs.map((x) => (
        <button key={x.dev.id} type="button" role="radio" aria-checked={x.dev.id === selected} onClick={() => onSelect(x.dev.id)}
                className={`dev-tab tone-${x.tone} ${x.on ? "on" : ""} ${x.dev.id === selected ? "active" : ""}`}>
          <Icon name={x.icon} size={20} />
          <strong>{x.dev.name}</strong>
          <span className="num">{x.value}</span>
        </button>
      ))}
    </div>
  );
}
