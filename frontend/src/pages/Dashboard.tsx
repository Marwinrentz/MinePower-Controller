/** Übersicht – der Zustand der Anlage auf einen Blick.
 *
 *  Ein Aufbau für alle Bildschirme: Haus (oder Energiefluss) mit Schalter,
 *  die Aussage mit Begründung, was nicht stimmt, je Gerät eine Karte mit
 *  Bedienung, dann Tageswerte und Verlauf. Am Handy untereinander, am Tablet
 *  hochkant mit zwei Karten nebeneinander, breit mit dem Haus links und den
 *  Karten rechts. Das regelt allein home.css.
 */
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PowerHistoryChart, type DeviceLine } from "../components/charts";
import { confirmTouch } from "../components/Confirm";
import { Icon } from "../components/icons";
import { HomeDevices } from "../components/HomeDevices";
import { Sky, sceneNight } from "../components/HomeScene";
import { ViewSwitch } from "../components/ViewSwitch";
import { HomeStage, StageBar, useStageGone, type StageView } from "../components/HomeStage";
import { ActionButton, Banner, Button, Card, CardHead, Empty, Segment } from "../components/ui";
import { useI18n } from "../i18n";
import { get, post } from "../lib/api";
import { explain, shortError } from "../lib/explain";
import { seriesTone } from "../lib/heat";
import { fmtCt, fmtKwh, fmtPct } from "../lib/format";
import type { Statistics } from "../lib/types";
import { useLive } from "../store/live";
import { toast } from "../store/toast";
import { st } from "../i18n/server";

const RANGES = ["6h", "24h", "7d"] as const;
type Forecast = { today_kwh?: number | null; active?: boolean };

/** Tageswerte. Eigene Komponente: rechnet nur bei neuen Zahlen, nicht mit jedem Messwert. */
const Today = memo(function Today({ price, cheap }: { price: number | null; cheap: boolean }) {
  const { t } = useI18n();
  const [stats, setStats] = useState<Statistics | null>(null);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => {
      get<Statistics>("/api/statistics?range=24h").then((s) => alive && setStats(s)).catch(() => {});
      get<Forecast>("/api/statistics/forecast").then((f) => alive && setForecast(f)).catch(() => {});
    };
    load();
    const timer = window.setInterval(load, 60000);
    return () => { alive = false; window.clearInterval(timer); };
  }, []);
  const rows: [string, string, string?][] = [
    [t("home.produced"), stats ? fmtKwh(stats.pv_kwh) : "–", "t-pv"],
    [t("home.consumed"), stats ? fmtKwh(stats.consumption_kwh) : "–"],
    [t("stats.autarky"), stats ? fmtPct(stats.autarky_pct) : "–"],
    [t("home.wasted"), stats ? fmtKwh(stats.wasted_kwh) : "–", stats && stats.wasted_kwh > 1 ? "t-waste" : ""],
  ];
  if (forecast?.today_kwh != null) rows.push([t("home.forecast"), fmtKwh(forecast.today_kwh)]);
  if (price != null) rows.push([t("home.price"), fmtCt(price), cheap ? "t-pv" : ""]);
  return (
    <Card className="hm-today">
      <CardHead title={t("home.last24")} />
      <dl>
        {rows.map(([label, value, tone]) => <div key={label}><dt>{label}</dt><dd className={`num ${tone ?? ""}`}>{value}</dd></div>)}
      </dl>
    </Card>
  );
});

const History = memo(function History({ lines }: { lines: DeviceLine[] }) {
  const { t } = useI18n();
  const [range, setRange] = useState<(typeof RANGES)[number]>("24h");
  return (
    <Card className="hm-history">
      <CardHead title={t("home.history")}>
        <Segment options={RANGES.map((r) => ({ value: r, label: r }))} value={range} onChange={setRange} />
      </CardHead>
      <PowerHistoryChart range={range} devices={lines} />
    </Card>
  );
});

export function Dashboard() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const root = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<StageView>("house");
  const snapshot = useLive((s) => s.snapshot);
  const [dismissed, setDismissed] = useState<string[]>([]);
  const hide = (key: string) => setDismissed((d) => [...d, key]);

  useStageGone(root, snapshot != null && snapshot.devices.some((d) => d.enabled), `${view}${snapshot != null && sceneNight(snapshot)}`);

  // Jedes Auto und jedes Wärmegerät als eigene Linie im Verlauf. Nur neu
  // bauen, wenn sich die Geräteliste ändert.
  const lineKey = JSON.stringify((snapshot?.devices ?? [])
    .filter((d) => d.enabled && (d.category === "wallbox" || d.category === "water_heater"))
    .map((d) => ({ id: d.id, name: d.name, field: d.category === "wallbox" ? "wallbox_power" : "water_power", tone: seriesTone(d) })));
  const lines = useMemo(() => JSON.parse(lineKey) as DeviceLine[], [lineKey]);

  if (!snapshot) {
    return (
      <div className="page">
        <div className="skeleton" style={{ height: 340 }} />
        <div className="skeleton" style={{ height: 180 }} />
      </div>
    );
  }

  const ex = explain(snapshot, t);
  const devices = snapshot.devices.filter((d) => d.enabled);
  const offline = devices.filter((d) => !d.online);
  const failing = devices.filter((d) => d.online && d.command_error);
  const warnings = snapshot.warnings ?? [];
  const offlineKey = `off:${offline.map((d) => d.id).join(",")}`;
  const failingKey = `cmd:${failing.map((d) => `${d.id}=${d.command_error}`).join("|")}`;
  const warnKey = `warn:${warnings.join("|")}`;

  const togglePause = async () => {
    if (!snapshot.paused && !(await confirmTouch({ title: t("confirm.pauseTitle"), icon: "pause", confirmLabel: t("confirm.pause"),
                                                   tone: "danger", text: t("confirm.pauseText") }))) return;
    try {
      await post(snapshot.paused ? "/api/status/resume" : "/api/status/pause");
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    }
  };

  if (devices.length === 0) {
    return (
      <div className="page">
        <Card>
          <Empty icon={<Icon name="devices" size={32} />} title={t("home.noDevices")}
                 action={<Button variant="primary" onClick={() => navigate("/wizard")}>{t("home.openWizard")}</Button>}>
            {t("home.noDevicesText")}
          </Empty>
        </Card>
      </div>
    );
  }

  // 1 – Was nicht stimmt
  const banners = (
    <>
      {snapshot.paused && (
        <Banner tone="warn" title={t("home.pausedTitle")}
                action={<ActionButton variant="primary" onClick={togglePause}><Icon name="play" size={14} /> {t("home.resume")}</ActionButton>}>
          {t("explain.paused")}
        </Banner>
      )}
      {!snapshot.paused && snapshot.safety && (
        <Banner tone="err" title={t("home.safetyTitle")}>{st(snapshot.safety)}</Banner>
      )}
      {offline.length > 0 && !dismissed.includes(offlineKey) && (
        <Banner tone="warn" title={t("home.deviceOffline")} onDismiss={() => hide(offlineKey)} dismissLabel={t("common.close")}>
          {offline.map((d) => d.name).join(", ")}{offline[0].last_error ? ` – ${shortError(offline[0].last_error)}` : ""}
        </Banner>
      )}
      {failing.length > 0 && !dismissed.includes(failingKey) && (
        <Banner tone="err" title={t("home.commandFailed")} onDismiss={() => hide(failingKey)} dismissLabel={t("common.close")}>
          {failing.map((d) => `${d.name}: ${st(d.command_error)}`).join(" · ")}
        </Banner>
      )}
      {warnings.length > 0 && !dismissed.includes(warnKey) && (
        <Banner tone="warn" title={t("home.warnings")} onDismiss={() => hide(warnKey)} dismissLabel={t("common.close")}>
          {warnings.map((w) => st(w)).join(" · ")}
        </Banner>
      )}
    </>
  );

  // Der Nachthimmel gehört zum Haus; der Energiefluss steht auf ruhigem Grund
  const nightSky = view === "house" && sceneNight(snapshot);
  const pause = snapshot.paused ? t("home.resume") : t("home.pause");
  return (
    <div ref={root} className={`page home hm ${nightSky ? "hm-night" : ""}`}>
      <Sky night={nightSky} />
      <i className="stage-mark" aria-hidden="true" />
      <i className="stage-cover" aria-hidden="true" />
      <StageBar snapshot={snapshot} />
      <div className="hm-left">
        <HomeStage snapshot={snapshot} view={view} onView={setView} />
        <ViewSwitch view={view} onChange={setView} options={[{ value: "house", label: t("home.viewHouse") }, { value: "flow", label: t("home.viewFlow") }]} />
      </div>
      <div className="hm-right">
        <header className={`card hm-head tone-${ex.tone}`}>
          <div>
            <h1 id="hero-title" className="hero-title">{ex.headline}</h1>
            <details className="why-fold">
              <summary>
                <span className="why-first">{ex.reasons[0]?.text ?? ""}</span>
                {ex.reasons.length > 1 && <span className="why-more">{t("home.whyMore", { n: ex.reasons.length - 1 })}</span>}
              </summary>
              <ul className="why-list">
                {ex.reasons.slice(1).map((r) => (
                  <li key={r.key} className={`why tone-${r.tone ?? "idle"}`}><Icon name={r.icon} size={18} /><span>{r.text}</span></li>
                ))}
              </ul>
            </details>
          </div>
          <Button className="hm-pause" icon variant={snapshot.paused ? "primary" : ""} onClick={() => void togglePause()} title={pause}>
            <Icon name={snapshot.paused ? "play" : "pause"} size={18} />
          </Button>
        </header>
        {banners}
        <HomeDevices snapshot={snapshot} />
      </div>
      <Today price={snapshot.price_ct ?? null} cheap={!!snapshot.price_cheap} />
      <History lines={lines} />
    </div>
  );
}
