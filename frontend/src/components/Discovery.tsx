/** Geräte im Heimnetz suchen (3.6): mDNS und Abfrage des eigenen Netzes.
 *  Ein Fund öffnet das Geräteformular mit Treiber und Adresse vorbelegt. */
import { useEffect, useState } from "react";
import { useI18n } from "../i18n";
import { get, post } from "../lib/api";
import type { DeviceCategory, DriverMeta } from "../lib/types";
import { Icon, CATEGORY_ICON } from "./icons";
import { Badge, Button, Card, CardHead, Field } from "./ui";
import { st } from "../i18n/server";
import { loadDrivers } from "../lib/drivers";

export type FoundDevice = {
  ip: string; name: string; driver_id: string | null; port: number | null;
  via: "mdns" | "scan"; detail: string; config: Record<string, unknown>; configured: boolean;
};

export type DevicePreset = { driver_id: string | null; config: Record<string, unknown>; name?: string };

const CATEGORIES: DeviceCategory[] = ["inverter", "meter", "battery", "wallbox", "water_heater"];

export function Discovery({ onPick }: { onPick: (category: DeviceCategory, preset: DevicePreset) => void }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ devices: FoundDevice[]; networks: string[]; mdns: boolean } | null>(null);
  const [network, setNetwork] = useState("");
  const [error, setError] = useState("");
  const [drivers, setDrivers] = useState<DriverMeta[]>([]);
  const [choosing, setChoosing] = useState<FoundDevice | null>(null);

  useEffect(() => {
    loadDrivers().then(setDrivers).catch(() => {});
  }, []);

  const search = async () => {
    setBusy(true);
    setError("");
    try {
      setResult(await post("/api/devices/discover", network.trim() ? { network: network.trim() } : {}));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const categoryOf = (driverId: string | null) => drivers.find((d) => d.id === driverId)?.category as DeviceCategory | undefined;

  const pick = (item: FoundDevice, category?: DeviceCategory) => {
    const cat = category ?? categoryOf(item.driver_id);
    if (!cat) {
      setChoosing(item);
      return;
    }
    setChoosing(null);
    onPick(cat, { driver_id: category ? null : item.driver_id, config: item.config, name: item.driver_id ? item.name : undefined });
  };

  return (
    <Card>
      <CardHead title={t("discover.title")} sub={t("discover.help")}>
        <Button onClick={search} disabled={busy} loading={busy}>
          <Icon name="refresh" size={16} /> {busy ? t("discover.running") : t("discover.search")}
        </Button>
      </CardHead>
      <Field label={t("discover.network")} help={t("discover.networkHelp")}>
        <input className="input num" value={network} placeholder="192.168.1.0/24" onChange={(e) => setNetwork(e.target.value)} />
      </Field>
      {error && <p className="field-help strong" role="alert">{error}</p>}
      {result && (
        <>
          <p className="field-help">
            {result.networks.length
              ? t("discover.searched", { nets: result.networks.join(", "), n: result.devices.length })
              : t("discover.noNetwork")}
            {!result.mdns && ` ${t("discover.noMdns")}`}
          </p>
          {result.devices.length > 0 && (
            <ul className="discover-list">
              {result.devices.map((d) => (
                <li key={`${d.ip}-${d.driver_id ?? d.name}`} className="discover-item">
                  <div className="discover-meta">
                    <strong>{d.name}</strong>
                    <span className="dim"><span className="num">{d.ip}{d.port && d.port !== 80 ? `:${d.port}` : ""}</span> · {st(d.detail)}</span>
                  </div>
                  {d.configured
                    ? <Badge tone="ok">{t("discover.configured")}</Badge>
                    : <Button variant="soft" onClick={() => pick(d)}>{t("discover.use")}</Button>}
                  {choosing === d && (
                    <div className="chip-row discover-cats">
                      <span className="field-help">{t("discover.whichKind")}</span>
                      {CATEGORIES.map((c) => (
                        <Button key={c} onClick={() => pick(d, c)}>
                          <Icon name={CATEGORY_ICON[c]} size={16} /> {t(`device.categories.${c}`)}
                        </Button>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  );
}
