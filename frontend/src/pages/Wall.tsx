/** Wand-Ansicht (Kiosk) – für ein Tablet im Flur oder einen Monitor an der Wand.
 *
 *  Sie wird im Vorbeigehen gelesen, nicht bedient. Deshalb drei Ebenen:
 *   1. Ein Satz: was die Anlage gerade tut (und die Uhrzeit).
 *   2. Die Hausszene: woher der Strom kommt und wohin er fließt.
 *   3. Die Geräte mit Leistung und Füllstand, darunter die Tageswerte.
 *
 *  Störungen färben Punkt und Unterzeile. Der Bildschirm bleibt wach und wird
 *  nachts dunkler. Erreichbar unter /wall, damit ein Wandgerät genau diese
 *  eine Adresse öffnet.
 */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BalanceMeter } from "../components/BalanceMeter";
import { HomeScene, Sky, sceneNight } from "../components/HomeScene";
import { Icon, type IconName } from "../components/icons";
import { AnimatedValue } from "../components/ui";
import { useI18n } from "../i18n";
import { get } from "../lib/api";
import { carSentence, explain, heatSentence, wasteCauses, withoutName } from "../lib/explain";
import { fmtCt, fmtKwh, fmtPct, fmtTemp, fmtW } from "../lib/format";
import { HEAT_ICON, HEAT_LABEL, HEAT_TONE, devPower, devTemp, heatKind } from "../lib/heat";
import type { Snapshot, SnapshotDevice, Statistics } from "../lib/types";
import { useLive } from "../store/live";

/** Bildschirm wach halten, solange die Wand-Ansicht offen ist.
 *  Ohne das schaltet sich ein Tablet nach zwei Minuten ab – und ein
 *  Wand-Dashboard, das man erst aufwecken muss, ist keins. */
function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active) return;
    let sentinel: { release: () => Promise<void> } | null = null;
    let cancelled = false;

    const request = async () => {
      try {
        const nav = navigator as Navigator & {
          wakeLock?: { request: (type: "screen") => Promise<{ release: () => Promise<void> }> };
        };
        if (!nav.wakeLock) return;
        const lock = await nav.wakeLock.request("screen");
        if (cancelled) { void lock.release(); return; }
        sentinel = lock;
      } catch {
        /* Browser verweigert (kein HTTPS, kein Support) – dann eben nicht. */
      }
    };

    void request();
    // Nach Tab-Wechsel oder Standby geht der Lock verloren und muss zurück.
    const onVisible = () => { if (document.visibilityState === "visible") void request(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisible);
      void sentinel?.release().catch(() => {});
    };
  }, [active]);
}

/** Nachts dunkler: ein Wandgerät im Flur soll um 23 Uhr nicht blenden. */
function useNightMode(): boolean {
  const [night, setNight] = useState(() => {
    const h = new Date().getHours();
    return h >= 22 || h < 6;
  });
  useEffect(() => {
    const timer = window.setInterval(() => {
      const h = new Date().getHours();
      setNight(h >= 22 || h < 6);
    }, 60000);
    return () => window.clearInterval(timer);
  }, []);
  return night;
}

function useClock(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 5000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

/** Gesamtzustand → Rahmenfarbe und Kernaussage. Reihenfolge = Dringlichkeit. */
function overallState(s: Snapshot, t: (k: string, v?: Record<string, string | number>) => string) {
  const offline = s.devices.filter((d) => d.enabled && !d.online);
  const failed = s.devices.filter((d) => d.command_error);
  if (s.safety) return { tone: "err", headline: t("dash.stateSafety"), sub: s.safety };
  if (s.paused) return { tone: "warn", headline: t("dash.statePaused"), sub: t("dash.statePausedSub") };
  if (failed.length) return { tone: "err", headline: t("dash.commandFailed"), sub: failed.map((d) => d.name).join(", ") };
  if (offline.length) return { tone: "warn", headline: t("dash.deviceOffline"), sub: offline.map((d) => d.name).join(", ") };
  if (s.waste_w > 150) {
    // Kurz: nur der wichtigste Grund, in Alltagssprache (Details: Diagnose)
    const cause = s.waste_reason ? wasteCauses(s.waste_reason, t)[0] : null;
    return { tone: "waste", headline: t("dash.stateExporting"), sub: cause ?? t("dash.stateExportingSub") };
  }
  // Sonst dieselbe Kernaussage wie die Übersicht – Wand und Handy sollen
  // nie zwei verschiedene Geschichten erzählen.
  const ex = explain(s, t);
  const busy = s.wallbox_power > 50 || s.water_power > 50;
  return { tone: busy ? "ok" : "idle", headline: ex.headline, sub: ex.reasons[0]?.text ?? "" };
}

type T = (k: string, v?: Record<string, string | number>) => string;
type Row = { key: string; icon: IconName; tone: string; name: string; text: string; watts: number; meta: string; level: number | null };

function deviceRow(d: SnapshotDevice, t: T): Row {
  if (d.category === "wallbox") {
    const soc = typeof d.data?.soc === "number" ? (d.data.soc as number) : null;
    return { key: `d${d.id}`, icon: "car", tone: "car", name: d.name, text: withoutName(carSentence(d, t).text, d.name, t("dash.car")), watts: devPower(d),
             meta: soc != null ? fmtPct(soc) : "", level: soc };
  }
  const kind = heatKind(d), temp = devTemp(d);
  const [lo, hi] = kind === "climate" ? [10, 35] : [15, 80];
  return { key: `d${d.id}`, icon: HEAT_ICON[kind], tone: HEAT_TONE[kind], name: d.name, text: withoutName(heatSentence(d, t).text, d.name, t(HEAT_LABEL[kind])), watts: devPower(d),
           meta: temp != null ? fmtTemp(temp) : "", level: temp != null ? ((temp - lo) / (hi - lo)) * 100 : null };
}

function rows(s: Snapshot, t: T): Row[] {
  const devs = s.devices.filter((d) => d.enabled);
  const out: Row[] = [];
  if (s.battery) {
    const p = s.battery.power, plan = s.battery_plan;
    out.push({ key: "bat", icon: "battery", tone: "battery", name: t("flow.battery"), watts: Math.abs(p), meta: fmtPct(s.battery.soc),
               level: s.battery.soc,
               text: plan && plan.intent !== "auto" ? plan.reason : p > 30 ? t("flow.charging") : p < -30 ? t("flow.discharging") : t("flow.idle") });
  }
  return [...out, ...devs.filter((d) => d.category === "wallbox").map((d) => deviceRow(d, t)),
          ...devs.filter((d) => d.category === "water_heater").map((d) => deviceRow(d, t))].slice(0, 6);
}

export function Wall() {
  const { t, lang } = useI18n();
  const navigate = useNavigate();
  const snapshot = useLive((s) => s.snapshot);
  const connected = useLive((s) => s.connected);
  const { connect, disconnect } = useLive();
  const dim = useNightMode();
  const now = useClock();
  const [stats, setStats] = useState<Statistics | null>(null);
  useWakeLock(true);

  // Eigene Seite ohne App-Rahmen: Live-Verbindung selbst öffnen
  useEffect(() => {
    connect();
    return () => disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    let alive = true;
    const load = () => { get<Statistics>("/api/statistics?range=24h").then((s) => alive && setStats(s)).catch(() => {}); };
    load();
    const timer = window.setInterval(load, 60000);
    return () => { alive = false; window.clearInterval(timer); };
  }, []);

  // Escape führt zurück – ein Wandgerät hat oft keine sichtbare Navigation.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") navigate("/"); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate]);

  const toggleFullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
    else void document.documentElement.requestFullscreen().catch(() => {});
  };

  if (!snapshot) return <div className="wall wall-idle"><span className="wall-headline">{t("common.loading")}</span></div>;

  const state = overallState(snapshot, t);
  const list = rows(snapshot, t);
  const facts: { label: string; value: string; tone?: string }[] = [
    { label: t("home.produced"), value: stats ? fmtKwh(stats.pv_kwh) : "–", tone: "pv" },
    { label: t("home.consumed"), value: stats ? fmtKwh(stats.consumption_kwh) : "–" },
    { label: t("stats.autarky"), value: stats ? fmtPct(stats.autarky_pct) : "–" },
    { label: t("home.wasted"), value: stats ? fmtKwh(stats.wasted_kwh) : "–", tone: snapshot.waste_w > 150 ? "waste" : undefined },
    ...(snapshot.price_ct != null
      ? [{ label: t("home.price"), value: fmtCt(snapshot.price_ct), tone: snapshot.price_cheap ? "pv" : undefined }] : []),
  ];

  return (
    <div className={`wall tone-${state.tone} ${dim ? "dim" : ""}`} data-theme={sceneNight(snapshot) ? "dark" : undefined}>
      <Sky night={sceneNight(snapshot)} />
      <header className="wall-head">
        <div className="wall-say">
          <h1 className="wall-headline">{state.headline}</h1>
          <p className="wall-sub">{state.sub}</p>
        </div>
        <div className="wall-time">
          <span className="wall-clock num">{now.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" })}</span>
          <span className="wall-date">{now.toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long" })}</span>
        </div>
      </header>

      <main className="wall-main">
        <div className="wall-left">
          <div className="wall-stage"><HomeScene snapshot={snapshot} links={false} /></div>
          <BalanceMeter snapshot={snapshot} />
        </div>
        <ul className={`wall-list ${list.length > 4 ? "dense" : ""}`}>
          {list.map((r) => (
            <li key={r.key} className={`wall-row tone-${r.tone} ${r.watts > 20 ? "on" : ""}`}>
              <Icon name={r.icon} size={28} filled />
              <div className="wall-row-text"><strong>{r.name}</strong><span>{r.text}</span></div>
              <div className="wall-row-side"><AnimatedValue value={r.watts} format={fmtW} /><span className="num">{r.meta}</span></div>
              {r.level != null && <span className="hd-bar"><span className="hd-fill" style={{ width: `${Math.max(0, Math.min(100, r.level))}%` }} /></span>}
            </li>
          ))}
        </ul>
      </main>

      <footer className="wall-foot">
        <span className="wall-foot-title">{t("home.last24")}</span>
        <dl>{facts.map((f) => <div key={f.label}><dt>{f.label}</dt><dd className={`num ${f.tone ? `t-${f.tone}` : ""}`}>{f.value}</dd></div>)}</dl>
        <div className="wall-actions">
          {!connected && <span className="wall-warn"><Icon name="warning" size={16} /> {t("dash.disconnected")}</span>}
          <button type="button" className="wall-btn" onClick={toggleFullscreen} aria-label={t("wall.fullscreen")} title={t("wall.fullscreen")}><Icon name="fullscreen" size={18} /></button>
          <button type="button" className="wall-btn" onClick={() => navigate("/")} aria-label={t("wall.exit")} title={t("wall.exit")}><Icon name="close" size={18} /></button>
        </div>
      </footer>
    </div>
  );
}
