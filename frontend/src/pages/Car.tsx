/** Auto – Ladepunkt im Detail.
 *
 *  Oben das Auto aus dem Energiefluss, groß und mit Details, daneben der
 *  Ladestand und die Zahlen, auf die es beim Laden ankommt. Dann EINE Auswahl für die Betriebsart: Früher gab es eine
 *  Modus-Auswahl und daneben drei Knöpfe 'Jetzt laden / Stopp / Automatik",
 *  die dasselbe Thema anders regelten. Jetzt sind 'Sofort voll" und 'Aus"
 *  einfach zwei weitere Betriebsarten – was gewählt ist, gilt.
 */
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CarSceneArt } from "../components/FlowArt";
import { Icon } from "../components/icons";
import {
  ActionButton, Badge, Button, Callout, Card, CardHead, Disclosure, Empty, Field, NumberInput, PageHead,
  Figure, Segment, Slider, ToggleRow,
} from "../components/ui";
import { useI18n } from "../i18n";
import { confirmTouch } from "../components/Confirm";
import { get } from "../lib/api";
import { carSentence, carState, shortError, startIn } from "../lib/explain";
import { fmtAgo, fmtClock, fmtCt, fmtKwh, fmtPct, fmtW, fmtNum } from "../lib/format";
import type { SnapshotDevice } from "../lib/types";
import { useDeviceCommand } from "../lib/useCommand";
import { useDevices } from "../lib/useDevices";
import { useDraft } from "../lib/useDraft";
import { useLive } from "../store/live";
import { toast } from "../store/toast";
import { useDeviceAnchor } from "./Water";

type ModeKey = "off" | "pv_only" | "min_pv" | "pv_price" | "target" | "fast";
const MODES: ModeKey[] = ["pv_only", "min_pv", "pv_price", "target", "fast", "off"];
const MODE_ICON = { off: "stop", pv_only: "sun", min_pv: "plug", pv_price: "price", target: "clock", fast: "bolt" } as const;

/** Gespeicherte Einstellung als Zahl/Text, sonst die Vorgabe des Backends. */
function numSetting(v: unknown, dflt: number): number {
  const n = typeof v === "number" ? v : typeof v === "string" ? Number(v) : NaN;
  return Number.isFinite(n) ? n : dflt;
}
function strSetting(v: unknown, dflt: string): string {
  return typeof v === "string" && v ? v : dflt;
}

/** Alter des Messwerts; unter 10 s einfach 'gerade eben'. */
function ago(iso: string, t: (k: string) => string): string {
  return Date.now() - new Date(iso).getTime() < 10_000 ? t("car.justNow") : fmtAgo(iso);
}

type Session = { id: number; device_id: number; started_at: string; energy_kwh: number; solar_kwh: number };

/* ------------------------------------------------------------ Ladevorgänge */

function Cycles({ deviceId }: { deviceId: number }) {
  const { t } = useI18n();
  const [rows, setRows] = useState<Session[] | null>(null);
  useEffect(() => {
    get<Session[]>("/api/sessions?limit=40")
      .then((r) => setRows(r.filter((x) => x.device_id === deviceId)))
      .catch(() => setRows([]));
  }, [deviceId]);
  const max = useMemo(() => Math.max(1, ...(rows ?? []).map((r) => r.energy_kwh)), [rows]);
  if (!rows || rows.length === 0) return null;
  return (
    <Card>
      <CardHead title={t("car.cycles")} sub={t("car.cyclesHelp")} />
      <ul className="cycles">
        {rows.map((r) => {
          const solar = r.energy_kwh > 0 ? r.solar_kwh / r.energy_kwh : 0;
          const d = new Date(r.started_at);
          return (
            <li key={r.id} className="cycle">
              <span className="cycle-when">
                <b>{d.toLocaleDateString(undefined, { day: "2-digit", month: "2-digit" })}</b>
                <span>{d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</span>
              </span>
              <span className="cycle-track">
                <span className="cycle-bar" style={{ width: `${(r.energy_kwh / max) * 100}%` }}>
                  <span className="cycle-solar" style={{ width: `${solar * 100}%` }} />
                </span>
              </span>
              <span className="cycle-nums">
                <b className="num">{fmtKwh(r.energy_kwh)}</b>
                <span className="num">{t("car.cycleSolar", { pct: Math.round(solar * 100) })}</span>
              </span>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

/* ------------------------------------------------------------ Erweitert */

function CarAdvanced({ dev, saved, onSave, globalLimit }: {
  dev: SnapshotDevice; saved: Record<string, unknown> | undefined;
  onSave: (s: Record<string, unknown>) => Promise<boolean>; globalLimit: number | null;
}) {
  const { t } = useI18n();
  const d = useDraft(saved);
  const detected = dev.phases_detected ?? null;
  const setPhases = d.str("phases_mode", "fixed1");
  const setN = setPhases === "fixed3" ? 3 : setPhases === "fixed1" ? 1 : null;
  const canSwitch = (dev.capabilities ?? []).includes("phase_switch");
  const minA = d.num("min_current", 6);
  const minPower = (detected ?? setN ?? 1) * minA * 230;

  return (
    <Disclosure title={t("car.advanced")} summary={t("car.advancedSummary")}>
      <div className="form-grid">
        <Field label={t("car.minCurrent")} help={t("car.minCurrentHelp")}>
          <NumberInput value={d.num("min_current", 6)} onChange={(v) => d.set("min_current", v)} min={1} max={32} unit="A" />
        </Field>
        <Field label={t("car.maxCurrent")} help={t("car.maxCurrentHelp")}>
          <NumberInput value={d.num("max_current", 16)} onChange={(v) => d.set("max_current", v)} min={1} max={63} unit="A" />
        </Field>
      </div>

      <Field label={t("car.phasesSet")} help={t("car.phasesHelp")}>
        <Segment
          size="lg"
          value={setPhases}
          onChange={(v) => d.set("phases_mode", v)}
          options={[
            { value: "fixed1", label: t("car.phase1") },
            { value: "fixed3", label: t("car.phase3") },
            ...(canSwitch ? [{ value: "auto", label: t("car.phaseAuto") }] : []),
          ]}
        />
      </Field>
      {detected != null && setN != null && detected !== setN ? (
        <Callout tone="warn" action={
          <Button size="sm" onClick={() => d.set("phases_mode", detected === 3 ? "fixed3" : "fixed1")}>
            {t(detected === 3 ? "car.phase3" : "car.phase1")}
          </Button>
        }>
          {t("car.phasesMismatch", { set: setN, n: detected })}
        </Callout>
      ) : detected != null ? (
        <p className="field-help">{t("car.phasesDetected", { n: detected, min: fmtW(detected * minA * 230) })}</p>
      ) : null}

      <div className="form-grid">
        <Field label={t("car.startThreshold")} help={t("car.startThresholdHelp")}>
          <NumberInput value={d.num("start_threshold_w", 1400)} onChange={(v) => d.set("start_threshold_w", v)}
                       min={0} step={100} unit="W" />
          {d.num("start_threshold_w", 1400) < minPower && (
            <small>{`= ${fmtW(minPower)}`}</small>
          )}
        </Field>
        <Field label={t("car.startDelay")} help={t("car.startDelayHelp")}>
          <NumberInput value={d.num("start_delay_s", 60)} onChange={(v) => d.set("start_delay_s", v)} min={0} step={10} unit="s" />
        </Field>
        <Field label={t("car.stopDelay")} help={t("car.stopDelayHelp")}>
          <NumberInput value={d.num("stop_delay_s", 180)} onChange={(v) => d.set("stop_delay_s", v)} min={0} step={10} unit="s" />
        </Field>
      </div>

      <div className="form-grid">
        <Field label={t("car.targetSoc")} help={t("car.targetHelp")}>
          <NumberInput value={d.num("target_soc", 80)} onChange={(v) => d.set("target_soc", v)} min={10} max={100} unit="%" />
        </Field>
        <Field label={t("car.targetTime")}>
          <input className="input" type="time" value={d.str("target_time", "07:00")}
                 onChange={(e) => d.set("target_time", e.target.value)} />
        </Field>
      </div>

      <p className="field-help">
        {t("car.priceOne", { limit: globalLimit != null ? fmtCt(globalLimit) : "–" })}
      </p>

      <ToggleRow label={t("car.gridMetered")} help={t("car.gridMeteredHelp")}
                 on={d.bool("grid_metered", true)} onChange={(v) => d.set("grid_metered", v)} />

      <div className="form-actions">
        {d.dirty && <Button variant="ghost" onClick={d.reset}>{t("set.discard")}</Button>}
        <ActionButton variant="primary" disabled={!d.dirty} onClick={() => onSave(d.draft)}>{t("set.save")}</ActionButton>
      </div>
    </Disclosure>
  );
}

/* ------------------------------------------------------------ Detail */

function CarDetail({ dev }: { dev: SnapshotDevice }) {
  const { t } = useI18n();
  const { devices, saveSettings } = useDevices();
  const snapshot = useLive((s) => s.snapshot);
  const caps = dev.capabilities ?? [];
  const state = carState(dev);
  const power = Number(dev.data?.power ?? 0);
  const soc = typeof dev.data?.soc === "number" ? (dev.data.soc as number) : null;
  const current = typeof dev.data?.current_set === "number" ? (dev.data.current_set as number) : null;
  const phases = typeof dev.data?.phases_active === "number" ? (dev.data.phases_active as number) : dev.phases_detected ?? null;
  const session = dev.session;
  const sessionKwh = typeof dev.data?.energy_session_kwh === "number"
    ? (dev.data.energy_session_kwh as number) : session?.energy_kwh ?? null;
  const solarShare = session && session.energy_kwh > 0.01 ? session.solar_kwh / session.energy_kwh : null;

  const confirmed = useMemo(() => ({
    mode: dev.mode ?? "pv_only",
    override: dev.override ?? null,
    limit: dev.charge_limit_soc == null ? null : Math.round(Number(dev.charge_limit_soc)),
  }), [dev.mode, dev.override, dev.charge_limit_soc]);
  const cmd = useDeviceCommand(dev.id, confirmed);
  const mode = cmd.shown<string>("mode", confirmed.mode);
  const override = cmd.shown<string | null>("override", confirmed.override);
  const limit = cmd.shown<number | null>("limit", confirmed.limit);
  const value: ModeKey = override === "stop" ? "off" : override === "fast" ? "fast" : (mode as ModeKey);
  const pendingMode = cmd.pending("mode") || cmd.pending("override") ? value : null;

  const choose = async (v: ModeKey) => {
    if (v === "off") return void cmd.send("stop", undefined, { override: "stop" });
    if (v === "fast") {
      if (!(await confirmTouch({ title: t("confirm.fastTitle"), icon: "bolt", confirmLabel: t("modes.car.fast"),
                                 text: t("confirm.fastText") }))) return;
      return void cmd.send("fast", undefined, { override: "fast" });
    }
    if (override) await cmd.send("auto", undefined, { override: null });
    if (mode !== v) await cmd.send("set_mode", v, { mode: v });
  };

  // Angesteckt (auch schlafend) = Auto auf dem Stellplatz; unterwegs = leer;
  // Proxy offline/unbekannt = leerer Stellplatz, blass.
  const gState: "charging" | "waiting" | "asleep" | "away" | "unknown" = state === "charging" ? "charging"
    : state === "asleep" ? "asleep"
    : state === "waiting" || state === "complete" ? "waiting"
    : state === "away" || state === "unplugged" ? "away" : "unknown";

  const err = dev.last_error ?? "";
  const addr = err.match(/https?:\/\/([\w.-]+(?::\d+)?)/)?.[1] ?? "";
  const ov = dev.override_state;
  const ovUntil = ov?.until ? fmtClock(ov.until) : null;
  const hint = state === "proxy" ? t("car.hintProxy", { addr: addr || "–" })
    : state === "offline" ? t("car.hintOffline", { error: shortError(err) || "–" })
    : state === "asleep" ? t("car.hintAsleep")
    : state === "away" ? t("car.hintAway")
    : state === "unknown" ? t("car.hintUnknown")
    : state === "unplugged" ? t("car.hintUnplugged")
    : state === "complete" ? t("car.hintComplete")
    : state === "waiting" && override === "stop" ? t("car.hintStopped")
    : state === "waiting" && /nicht ladebereit|keine Leistung/.test(String(dev.decision?.reason ?? "")) ? t("car.hintNotReady")
    : state === "waiting" && startIn(String(dev.decision?.reason ?? "")) != null
      ? t("car.hintStarting", { sec: startIn(String(dev.decision?.reason ?? "")) ?? 0 })
    : state === "waiting" && /Vorrang/.test(String(dev.decision?.reason ?? "")) ? t("explain.carBatteryFirst")
    : state === "waiting" ? t("car.hintWaiting", { min: fmtW(dev.start_threshold_w ?? dev.min_power_w ?? 1400) })
    : carSentence(dev, t).text;

  const helpText = t(`modes.carHelp.${value}`);
  const saved = devices?.find((d) => d.id === dev.id)?.settings;

  const wake = async () => {
    const ok = await cmd.send("wake");
    if (ok) toast.ok(t("car.woken"));
  };

  // Ziel: In der Zielladung gilt der Ziel-Ladestand aus den Einstellungen
  // (Vorgaben wie im Backend: 80 % bis 07:00), sonst die Ladegrenze im
  // Fahrzeug – falls das Gerät eine meldet.
  const isTarget = value === "target";
  const targetSoc = isTarget ? numSetting(saved?.target_soc, 80) : limit;
  const targetTime = isTarget ? strSetting(saved?.target_time, "07:00") : null;
  const sentence = carSentence(dev, t);
  const charging = state === "charging";
  // Woher der Strom gerade kommt: aus der Begründung des Reglers, bei
  // 'Sofort voll' aus dem Netzbezug am Zähler.
  const gridImport = Math.max(0, snapshot?.grid_power ?? 0);
  const source = !charging ? null
    : sentence.tone === "import" ? "grid"
    : sentence.tone === "pv" ? "pv"
    : gridImport > 50 ? (gridImport >= power - 50 ? "grid" : "mixed") : "pv";
  const reachable = typeof dev.data?.vehicle_reachable === "boolean" ? (dev.data.vehicle_reachable as boolean) : null;
  const voltage = typeof dev.data?.voltage === "number" ? (dev.data.voltage as number) : null;
  const extra = Object.entries((dev.data?.extra ?? {}) as Record<string, unknown>)
    .filter(([, v]) => v != null && v !== "" && typeof v !== "object");
  const sessionSolar = session ? Math.min(session.solar_kwh, session.energy_kwh) : null;
  const showCost = session != null && (session.active || session.cost_eur > 0);
  const ends = ov?.until
    ? { value: fmtClock(ov.until), hint: t(ov.kind === "stop" ? "car.endsStop" : "car.endsFast") }
    : isTarget ? { value: targetTime ?? "–", hint: t("car.endsTarget", { soc: fmtPct(targetSoc) }) }
    : null;
  const stateTone = charging ? "ok" : state === "offline" || state === "proxy" ? "err" : state === "asleep" ? "warn" : "info";

  return (
    <>
      <Card className={`car-hero state-${state}`}>
        <div className="quick-head">
          <span className="quick-icon tone-car"><Icon name="car" size={22} /></span>
          <div className="quick-title">
            <h2>{dev.name}</h2>
            <span className="quick-meta num">
              {dev.last_seen ? t("car.updated", { time: fmtClock(dev.last_seen), ago: ago(dev.last_seen, t) }) : t(`car.state.${state}`)}
            </span>
          </div>
          <div className="car-badges">
            <Badge tone={stateTone}>{t(`car.state.${state}`)}</Badge>
            {ov && (
              <Badge tone="accent" title={t("car.overrideEnds")}>
                {t(ov.kind === "stop" ? "car.overrideStop" : "car.overrideFast", { until: ovUntil ?? "–" })}
              </Badge>
            )}
            {dev.uncontrolled && <Badge tone="warn">{t("home.commandFailed")}</Badge>}
          </div>
        </div>

        <div className="car-hero-body">
          <figure className="car-stage">
            <CarSceneArt state={gState} soc={soc} />
          </figure>

          <div className="car-hero-info">
            <div className="car-soc">
              <span className="car-soc-label">{t("car.soc")}</span>
              <span className="car-soc-row">
                <span className="car-soc-value num">{soc != null ? <>{fmtNum(soc)}<small>%</small></> : "–"}</span>
                {targetSoc != null && (
                  <span className="car-soc-target num">
                    {t(isTarget ? "car.targetShort" : "car.limitShort", { soc: fmtPct(targetSoc) })}
                    {targetTime ? ` · ${t("car.by", { time: targetTime })}` : ""}
                  </span>
                )}
              </span>
              <div className="car-socbar" role="progressbar" aria-label={t("car.soc")}
                   aria-valuenow={soc != null ? Math.round(soc) : undefined} aria-valuemin={0} aria-valuemax={100}>
                <div className={`car-socbar-fill ${charging ? "on" : ""}`}
                     style={{ width: `${soc != null ? Math.max(2, Math.min(100, soc)) : 0}%` }} />
                {targetSoc != null && (
                  <span className="car-socbar-target" style={{ left: `${Math.max(0, Math.min(100, targetSoc))}%` }} />
                )}
              </div>
            </div>
            <p className={`car-hint quick-status tone-${sentence.tone}`}>{hint}</p>
            {dev.wake_note && state === "asleep" && <p className="field-help">{dev.wake_note}</p>}

            <dl className="car-spec" aria-label={t("car.figures")}>
              <div>
                <dt>{t("car.power")}</dt>
                <dd className="num">
                  <span className={charging ? "tone-car-text" : ""}>{fmtW(power)}</span>
                  {charging && current != null && (
                    <small>{fmtNum(current)} A{phases != null ? ` · ${t("car.phasesN", { n: phases })}` : ""}</small>
                  )}
                </dd>
              </div>
              {sessionKwh != null && sessionKwh > 0.005 && (
                <div>
                  <dt>{t("car.charged")}</dt>
                  <dd className="num">
                    {fmtKwh(sessionKwh)}
                    {session && sessionSolar != null && session.energy_kwh > 0.01 && (
                      <small>{t("car.split", { pv: fmtKwh(sessionSolar), grid: fmtKwh(session.energy_kwh - sessionSolar) })}</small>
                    )}
                  </dd>
                </div>
              )}
              {solarShare != null && (
                <div>
                  <dt>{t("car.solar")}</dt>
                  <dd className="num">
                    <span className="car-spec-bar" aria-hidden="true">
                      <span style={{ width: `${Math.round(solarShare * 100)}%` }} />
                    </span>
                    {fmtPct(solarShare * 100)}
                  </dd>
                </div>
              )}
              {showCost && session && (
                <div><dt>{t("car.cost")}</dt><dd className="num">{fmtNum(session.cost_eur, 2)} €</dd></div>
              )}
              {ends && (
                <div><dt>{t("car.ends")}</dt><dd className="num">{ends.value}<small>{ends.hint}</small></dd></div>
              )}
              <div>
                <dt>{t("car.wallbox")}</dt>
                <dd><span className={`dot ${dev.online ? "online" : "offline"}`} aria-hidden="true" />
                  {dev.online ? t("car.connected") : t("car.state.offline")}</dd>
              </div>
              {reachable != null && (
                <div>
                  <dt>{t("car.vehicle")}</dt>
                  <dd><span className={`dot ${reachable ? "online" : "offline"}`} aria-hidden="true" />
                    {reachable ? t("car.reachable") : t("car.unreachable")}</dd>
                </div>
              )}
              {voltage != null && (
                <div><dt>{t("car.voltage")}</dt><dd className="num">{fmtNum(voltage)} V</dd></div>
              )}
              {extra.map(([k, v]) => (
                <div key={k}><dt>{k}</dt><dd className="num">{String(v)}</dd></div>
              ))}
            </dl>
          </div>
        </div>
      </Card>

      <Card>
        <CardHead title={t("car.mode")} />
        <Segment<ModeKey>
          size="lg"
          ariaLabel={t("car.mode")}
          value={value}
          onChange={(v) => void choose(v)}
          pending={pendingMode}
          options={MODES.map((m) => ({ value: m, label: t(`modes.car.${m}`), icon: MODE_ICON[m] }))}
        />
        <p className="mode-help" aria-live="polite">{helpText}</p>
        {caps.includes("wake") && (
          <div className="row wrap">
            <ActionButton variant="ghost" onClick={wake} title={t("car.wakeHelp")}>
              <Icon name="power" size={16} /> {t("car.wake")}
            </ActionButton>
          </div>
        )}
      </Card>

      {caps.includes("charge_limit") && (
        <Card>
          <Slider
            label={t("car.limit")}
            help={t("car.limitHelp")}
            value={limit ?? 80}
            min={50}
            max={100}
            step={1}
            tone="car"
            format={(v) => `${v} %`}
            marks={[{ value: 50, label: "50 %" }, { value: 80, label: "80 %" }, { value: 100, label: "100 %" }]}
            onCommit={(v) => void cmd.send("set_charge_limit", v, { limit: v })}
          />
        </Card>
      )}

      <Card>
        <CarAdvanced dev={dev} saved={saved} onSave={(s) => saveSettings(dev.id, s)}
                     globalLimit={snapshot?.price_limit_ct ?? null} />
      </Card>

      <Cycles deviceId={dev.id} />
    </>
  );
}

export function Car() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const snapshot = useLive((s) => s.snapshot);
  const cars = snapshot?.devices.filter((d) => d.category === "wallbox" && d.enabled) ?? [];
  useDeviceAnchor(cars.length > 0);

  if (!snapshot) return <div className="page"><div className="skeleton" style={{ height: 300 }} /></div>;
  const priority = snapshot.priority ?? [];
  const multi = cars.length > 1;

  return (
    <div className="page">
      <PageHead title={t("car.title")} sub={t("car.sub")} />
      {!cars.length ? (
        <Card>
          <Empty icon={<Icon name="car" size={32} />} title={t("car.none")}
                 action={<Button variant="primary" onClick={() => navigate("/einstellungen?tab=devices")}>{t("car.addDevice")}</Button>}>
            {t("car.noneSub")}
          </Empty>
        </Card>
      ) : (
        <>
          {multi && (
            <section className="heat-overview" aria-label={t("car.title")}>
              {cars.map((c) => {
                const s = carSentence(c, t);
                const soc = typeof c.data?.soc === "number" ? (c.data.soc as number) : null;
                const pos = priority.indexOf(c.id);
                return (
                  <a key={c.id} href={`#dev-${c.id}`} className={`card heat-tile tone-car ${Number(c.data?.power ?? 0) > 50 ? "on" : ""}`}
                     onClick={(e) => { e.preventDefault(); document.getElementById(`dev-${c.id}`)?.scrollIntoView({ behavior: "smooth" }); }}>
                    <span className="quick-icon tone-car"><Icon name="car" size={22} /></span>
                    <span className="heat-tile-main">
                      <strong>{c.name}</strong>
                      <small>{t(`car.state.${carState(c)}`)}{pos >= 0 ? ` · ${t("heat.priority", { n: pos + 1 })}` : ""}</small>
                      <span className={`heat-tile-status tone-${s.tone}`}>{s.text}</span>
                    </span>
                    <span className="heat-tile-values num">
                      <b>{fmtW(Number(c.data?.power ?? 0))}</b>
                      {soc != null && <small>{fmtPct(soc)}</small>}
                    </span>
                  </a>
                );
              })}
            </section>
          )}
          {cars.map((c) => (
            <section key={c.id} id={`dev-${c.id}`} className="device-section">
              {multi && (
                <h2 className="device-section-head">
                  <span className="quick-icon tone-car"><Icon name="car" size={20} /></span>
                  {c.name}
                </h2>
              )}
              <CarDetail dev={c} />
            </section>
          ))}
        </>
      )}
    </div>
  );
}
