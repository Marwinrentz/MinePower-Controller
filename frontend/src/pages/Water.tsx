/** Wärme – Warmwasser, Wärmepumpe, Klima.
 *
 *  Je Gerät: Zustand, Betriebsart und Boost (derselbe Baustein wie auf der
 *  Übersicht), darunter Regler, Tagesverlauf und Seltenes. Regler speichern
 *  beim Loslassen.
 */
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { type BoilerMark } from "../components/Boiler";
import { WaterDayChart } from "../components/charts";
import { ClimateScene, HeatPumpScene, WaterScene } from "../components/SceneArt";
import { HeatControl } from "../components/DeviceControls";
import { DeviceTabs, useSelectedDevice } from "../components/DeviceTabs";
import { ScheduleEditor } from "../components/ScheduleEditor";
import { HeroMeter } from "../components/HeroMeter";
import { Icon } from "../components/icons";
import {
  ActionButton, Badge, Button, Card, CardHead, Disclosure, Empty, Field, NumberInput, PageHead,
  Segment, Slider, ToggleRow, useCountdown,
} from "../components/ui";
import { useI18n } from "../i18n";
import { heatSentence, shortSentence, waterSentence } from "../lib/explain";
import { HEAT_ICON, HEAT_LABEL, HEAT_TONE, devPower, devTemp, heatKind, type HeatKind } from "../lib/heat";
import { fmtCt, fmtDuration, fmtTemp, fmtW } from "../lib/format";
import type { SnapshotDevice } from "../lib/types";
import { useDevices } from "../lib/useDevices";
import { useDraft } from "../lib/useDraft";
import { useLive } from "../store/live";
import { boostPlan, boostTooHot } from "../lib/deviceActions";

/** Klimaanlage im Kühlbetrieb? (Betriebsart aus den Gerätedaten) */
function isCooling(dev: SnapshotDevice): boolean {
  const extra = dev.data?.extra as Record<string, unknown> | undefined;
  const mode = String(extra?.["Betriebsart"] ?? dev.data?.operation_mode ?? "").toLowerCase();
  return mode === "kühlen" || mode === "cooling" || mode === "cool";
}


function WaterDetail({ dev }: { dev: SnapshotDevice }) {
  const { t } = useI18n();
  const { devices, saveSettings } = useDevices();
  const snapshot = useLive((s) => s.snapshot);
  const stored = devices?.find((d) => d.id === dev.id);
  const saved = stored?.settings;
  const temp = typeof dev.data?.temperature_c === "number" ? (dev.data.temperature_c as number) : null;
  const power = Number(dev.data?.power ?? 0);
  const own = typeof dev.data?.device_mode === "string" && dev.data.device_mode ? (dev.data.device_mode as string) : null;
  const target = dev.target_temp_c ?? 60;
  const boostTemp = dev.boost_temp_c ?? 65;
  const maxPower = dev.max_power_w ?? 3000;
  // Nennleistung des Geräts (Konfiguration) – die Obergrenze des Reglers.
  const rated = Number(stored?.config?.rated_power ?? 0) || Math.max(maxPower, 3000);
  const endMode = dev.boost_end_mode ?? "both";

  const mode = dev.mode ?? "pv_only";
  const boost = dev.boost === true;
  const remaining = useCountdown(dev.boost ? dev.boost_state?.remaining_s : null);
  const boostPointless = !boost && boostTooHot(dev);

  // Regler: Anzeige folgt dem Finger, gespeichert wird beim Loslassen.
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const saveOne = async (key: string, value: unknown) => {
    setSavingKey(key);
    await saveSettings(dev.id, { [key]: value });
    setSavingKey(null);
  };
  const surplus = dev.surplus_temp_c ?? null;

  const s = waterSentence(dev, shortSentence(t));
  const status = own ? "own" : !dev.online ? "offline" : boost ? "boost" : power > 50 ? "heating"
    : mode === "off" ? "off" : temp != null && temp >= target ? "hot" : "standby";

  const marks: BoilerMark[] = [{ temp: target, label: `${t("heat.target")} ${fmtTemp(target)}`, kind: "target" }];
  if (boost || endMode !== "time") marks.push({ temp: boostTemp, label: `Boost ${fmtTemp(boostTemp)}`, kind: "boost" });
  if (surplus) marks.push({ temp: surplus, label: `${t("heat.sunMark")} ${fmtTemp(surplus)}`, kind: "buffer" });

  const boostDraft = useDraft(saved);

  return (
    <>
      <Card className="heat-hero">
        <div className="heat-art">
          <figure className="scene-fig" role="img"
                  aria-label={`${t("heat.tank")}: ${temp != null ? fmtTemp(temp) : "–"}, ${marks.map((m) => m.label).join(", ")}`}>
            <WaterScene temp={temp} power={power} maxPower={maxPower} own={!!own}
                        marks={marks.map((m) => ({ temp: m.temp, kind: m.kind }))} />
            <figcaption className="scene-legend">
              {marks.map((m) => <span key={m.kind} className={`scene-mark ${m.kind}`}>{m.label}</span>)}
            </figcaption>
          </figure>
        </div>
        <div className="heat-main">
          <div className="row wrap tight">
            <Badge tone={status === "heating" || status === "boost" ? "ok" : status === "own" ? "warn" : status === "offline" ? "err" : "info"}>
              {t(`heat.state.${status}`)}
            </Badge>
            <span className="num heat-power">{fmtW(power)}</span>
          </div>
          <HeroMeter label={t("heat.meterTank")} value={temp} unit="°C" min={15} max={80} target={target}
                     targetText={t("heat.meterTarget", { temp: fmtTemp(target) })} active={power > 50} />
          {/* Läuft ein Boost, sagt die Boost-Karte darunter schon alles */}
          {!boost && <p className={`heat-status tone-${s.tone}`} aria-live="polite">{s.text}</p>}

          {/* Der große Boost-Knopf */}
          <HeatControl dev={dev} t={t} />
          <p className="field-help num" aria-live="polite">
            {dev.boost && remaining != null && endMode !== "temp" ? t("heat.boostRemaining", { time: fmtDuration(remaining) })
              : dev.boost ? t("heat.boostUntil", { temp: fmtTemp(dev.boost_state?.target_temp_c ?? boostTemp) })
              : boostPointless ? t("heat.boostTooHot", { temp: fmtTemp(boostTemp) }) : `Boost: ${boostPlan(dev, t)}`}
          </p>
        </div>
      </Card>

      {own && (
        <p className="note-line">
          <Icon name="info" size={18} />
          <span>{t("heat.ownShort", { power: fmtW(power) })}</span>
          <Link to={`/einstellungen?tab=devices&edit=${dev.id}`} className="note-link">{t("common.details")}</Link>
        </p>
      )}

      {dev.mode === "schedule" && <Card><CardHead title={t("modes.water.schedule")} /><ScheduleEditor deviceId={dev.id} /></Card>}

      <Card className="heat-sliders">
        <Slider
          label={t("heat.targetTemp")}
          help={t("heat.targetTempHelp")}
          value={target} min={35} max={75} step={1} tone="water"
          format={(v) => fmtTemp(v)}
          marks={[{ value: 40, label: "40" }, { value: 55, label: "55" }, { value: 60, label: "60" }, { value: 75, label: "75 °C" }]}
          disabled={savingKey === "target_temp_c"}
          onCommit={(v) => void saveOne("target_temp_c", v)}
        />
        <Slider
          label={t("heat.maxPower")}
          help={t("heat.maxPowerHelp")}
          value={Math.min(maxPower, rated)} min={300} max={rated} step={100} tone="water"
          format={(v) => fmtW(v)}
          disabled={savingKey === "max_power_w"}
          onCommit={(v) => void saveOne("max_power_w", v)}
        />
        <Slider
          label={t("heat.buffer")}
          help={t("heat.bufferHelp")}
          value={surplus ?? target} min={target} max={80} step={1} tone="pv"
          offLabel={t("heat.bufferOff")}
          format={(v) => fmtTemp(v)}
          disabled={savingKey === "surplus_temp_c"}
          onCommit={(v) => void saveOne("surplus_temp_c", v <= target ? null : v)}
        />
      </Card>

      <Card>
        <CardHead title={t("heat.day")} sub={t("heat.dayHelp")} />
        <WaterDayChart deviceId={dev.id} />
      </Card>

      <Card>
        <Disclosure title={t("heat.boostSettings")} summary={t("heat.boostSettingsSummary")}>
          <Field label={t("heat.boostEnd")}>
            <Segment
              size="lg"
              value={boostDraft.str("boost_end_mode", "both")}
              onChange={(v) => boostDraft.set("boost_end_mode", v)}
              options={[
                { value: "time", label: t("heat.endTime") },
                { value: "temp", label: t("heat.endTemp") },
                { value: "both", label: t("heat.endBoth") },
              ]}
            />
          </Field>
          <div className="form-grid">
            <Field label={t("heat.boostDuration")}>
              <NumberInput value={boostDraft.num("boost_duration_min", 60)} onChange={(v) => boostDraft.set("boost_duration_min", v)}
                           min={5} max={360} step={5} unit="min" />
            </Field>
            <Field label={t("heat.boostTemp")}>
              <NumberInput value={boostDraft.num("boost_temp_c", 65)} onChange={(v) => boostDraft.set("boost_temp_c", v)}
                           min={30} max={80} unit="°C" disabled={boostDraft.str("boost_end_mode", "both") === "time"} />
            </Field>
          </div>
          <p className="field-help">{t("heat.boostEndHelp")}</p>
          <div className="form-actions">
            {boostDraft.dirty && <Button variant="ghost" onClick={boostDraft.reset}>{t("set.discard")}</Button>}
            <ActionButton variant="primary" disabled={!boostDraft.dirty}
                          onClick={() => saveSettings(dev.id, {
                            boost_end_mode: boostDraft.draft.boost_end_mode,
                            boost_duration_min: boostDraft.draft.boost_duration_min,
                            boost_temp_c: boostDraft.draft.boost_temp_c,
                          })}>
              {t("set.save")}
            </ActionButton>
          </div>
        </Disclosure>
        <WaterAdvanced saved={saved} globalLimit={snapshot?.price_limit_ct ?? null}
                       onSave={(s) => saveSettings(dev.id, s)} />
      </Card>
    </>
  );
}

function WaterAdvanced({ saved, onSave, globalLimit }: {
  saved: Record<string, unknown> | undefined; onSave: (s: Record<string, unknown>) => Promise<boolean>;
  globalLimit: number | null;
}) {
  const { t } = useI18n();
  const d = useDraft(saved);
  return (
    <Disclosure title={t("heat.advanced")} summary={t("heat.advancedSummary")}>
      <Field label={t("heat.startThreshold")} help={t("heat.startThresholdHelp")}>
        <NumberInput value={d.num("start_threshold_w", 200)} onChange={(v) => d.set("start_threshold_w", v)}
                     min={0} step={50} unit="W" />
      </Field>
      <p className="field-help">
        {t("car.priceOne", { limit: globalLimit != null ? fmtCt(globalLimit) : "–" })}
      </p>
      <div className="form-actions">
        {d.dirty && <Button variant="ghost" onClick={d.reset}>{t("set.discard")}</Button>}
        <ActionButton variant="primary" disabled={!d.dirty} onClick={() => onSave(d.draft)}>{t("set.save")}</ActionButton>
      </div>
    </Disclosure>
  );
}

/* ------------------------------------------------------------ Wärmepumpe, Klima */


/** Wärmepumpe oder Klimaanlage: regelt selbst, MinePower gibt frei. Statt
 *  Speicher und Boost-Temperatur zeigt die Karte das Gerät, den Zustand der
 *  Freigabe und den Verdichterschutz. */
function HeatPumpDetail({ dev }: { dev: SnapshotDevice }) {
  const { t } = useI18n();
  const { devices, saveSettings } = useDevices();
  const snapshot = useLive((s) => s.snapshot);
  const stored = devices?.find((d) => d.id === dev.id);
  const saved = stored?.settings;
  const kind = heatKind(dev);
  const temp = devTemp(dev);
  const power = devPower(dev);
  const released = Number((dev.decision as { power_w?: number } | undefined)?.power_w ?? 0) > 0;

  const boost = dev.boost === true;
  const remaining = useCountdown(dev.boost ? dev.boost_state?.remaining_s : null);
  const s = heatSentence(dev, shortSentence(t));
  const status = !dev.online ? "offline" : boost || released ? "released" : power > 50 ? "normal" : "waiting";
  const plan = t("heat.releasePlan", { time: fmtDuration((dev.boost_duration_min ?? 60) * 60) });

  const d = useDraft(saved);
  const minOn = Math.round(d.num("min_on_s", dev.min_on_s ?? 600) / 60);
  const minOff = Math.round(d.num("min_off_s", dev.min_off_s ?? 300) / 60);

  return (
    <>
      <Card className="heat-hero hp-hero">
        <div className="hp-art">
          {kind === "climate"
            ? <ClimateScene temp={temp} target={dev.target_temp_c ?? null} power={power} cooling={isCooling(dev)} />
            : <HeatPumpScene temp={temp} power={power} maxPower={dev.max_power_w ?? 3000} />}
        </div>
        <div className="heat-main">
          <div className="row wrap tight">
            <Badge tone={status === "released" ? "ok" : status === "offline" ? "err" : "info"}>
              {t(`heatState.${status}`)}
            </Badge>
            <span className="num heat-power">{fmtW(power)}</span>
          </div>
          {kind === "climate" ? (
            <HeroMeter label={t("heat.meterRoom")} value={temp} unit="°C" min={10} max={35} tone={isCooling(dev) ? "cool" : "heat"}
                       target={dev.target_temp_c ?? null} active={power > 50}
                       targetText={dev.target_temp_c != null ? t("heat.meterTarget", { temp: fmtTemp(dev.target_temp_c) }) : null} />
          ) : (
            <HeroMeter label={t("heat.meterTemp")} value={temp} unit="°C" min={15} max={70} active={power > 50}
                       target={dev.target_temp_c ?? null}
                       targetText={dev.target_temp_c != null ? t("heat.meterTarget", { temp: fmtTemp(dev.target_temp_c) }) : null} />
          )}
          <p className={`heat-status tone-${s.tone}`} aria-live="polite">{s.text}</p>
          <HeatControl dev={dev} t={t} />
          <p className="field-help num" aria-live="polite">
            {dev.boost && remaining != null ? t("heat.boostRemaining", { time: fmtDuration(remaining) }) : `${t("home.release")}: ${plan}`}
          </p>
        </div>
      </Card>

      {dev.mode === "schedule" && <Card><CardHead title={t("modes.water.schedule")} /><ScheduleEditor deviceId={dev.id} /></Card>}

      <Card>
        <CardHead title={t("heat.day")} sub={t("heat.dayHelp")} />
        <WaterDayChart deviceId={dev.id} />
      </Card>

      <Card>
        <Disclosure title={t("heat.compressor")} summary={t("heat.compressorSummary")}>
          <div className="form-grid">
            <Field label={t("heat.minOn")}>
              <NumberInput value={minOn} onChange={(v) => d.set("min_on_s", Math.max(0, Math.min(120, v ?? 0)) * 60)}
                           min={0} max={120} step={1} unit="min" />
            </Field>
            <Field label={t("heat.minOff")}>
              <NumberInput value={minOff} onChange={(v) => d.set("min_off_s", Math.max(0, Math.min(120, v ?? 0)) * 60)}
                           min={0} max={120} step={1} unit="min" />
            </Field>
            <Field label={t("heat.boostDuration")}>
              <NumberInput value={d.num("boost_duration_min", dev.boost_duration_min ?? 60)}
                           onChange={(v) => d.set("boost_duration_min", v)} min={5} max={360} step={5} unit="min" />
            </Field>
          </div>
          <p className="field-help">{t("heat.minHelp")}</p>
          <Field label={t("heat.kind")}>
            <Segment<HeatKind>
              value={(d.str("kind", kind) as HeatKind)}
              onChange={(v) => d.set("kind", v)}
              options={(["heat_pump", "climate", "water", "heating"] as HeatKind[]).map((k) => ({
                value: k, label: t(HEAT_LABEL[k]), icon: HEAT_ICON[k],
              }))}
            />
          </Field>
          {/* Klimaanlage regelt immer selbst (Raumtemperatur, Heizen und Kühlen) */}
          {d.str("kind", kind) !== "climate" && (
            <ToggleRow label={t("heat.selfReg")} help={t("heat.selfRegHelp")}
                       on={d.draft.self_regulating !== undefined ? d.draft.self_regulating === true : dev.self_regulating === true}
                       onChange={(v) => d.set("self_regulating", v)} />
          )}
          <div className="form-actions">
            {d.dirty && <Button variant="ghost" onClick={d.reset}>{t("set.discard")}</Button>}
            <ActionButton variant="primary" disabled={!d.dirty} onClick={() => saveSettings(dev.id, {
              min_on_s: d.draft.min_on_s, min_off_s: d.draft.min_off_s, kind: d.draft.kind,
              self_regulating: d.draft.self_regulating, boost_duration_min: d.draft.boost_duration_min,
              // Freigabe von Hand endet nach Zeit – Temperatur gilt nicht
              boost_end_mode: "time",
            })}>
              {t("set.save")}
            </ActionButton>
          </div>
        </Disclosure>
        <WaterAdvanced saved={saved} globalLimit={snapshot?.price_limit_ct ?? null}
                       onSave={(x) => saveSettings(dev.id, x)} />
      </Card>
    </>
  );
}

export function Water() {
  const { t } = useI18n();
  const navigate = useNavigate();
  const snapshot = useLive((s) => s.snapshot);
  const heaters = snapshot?.devices.filter((d) => d.category === "water_heater" && d.enabled) ?? [];
  const priority = snapshot?.priority ?? [];
  const sorted = [...heaters].sort((a, b) => {
    const pa = priority.indexOf(a.id), pb = priority.indexOf(b.id);
    return (pa < 0 ? 999 : pa) - (pb < 0 ? 999 : pb);
  });
  const [chosen, choose] = useSelectedDevice(sorted);
  if (!snapshot) return <div className="page"><div className="skeleton" style={{ height: 300 }} /></div>;
  const single = sorted.length === 1 ? sorted[0] : null;
  const title = single && !single.self_regulating ? t("heat.title") : t("heat.pageTitle");
  return (
    <div className="page">
      <PageHead title={title} />
      {!sorted.length ? (
        <Card>
          <Empty icon={<Icon name="water" size={32} />} title={t("heat.none")}
                 action={<Button variant="primary" onClick={() => navigate("/einstellungen?tab=devices")}>{t("car.addDevice")}</Button>}>
            {t("heat.noneSub")}
          </Empty>
        </Card>
      ) : (
        <>
          <DeviceTabs label={t("heat.all")} selected={chosen!.id} onSelect={choose} tabs={sorted.map((d) => {
            const temp = devTemp(d);
            return { dev: d, icon: HEAT_ICON[heatKind(d)], tone: HEAT_TONE[heatKind(d)], on: devPower(d) > 50,
                     value: temp != null ? fmtTemp(temp) : fmtW(devPower(d)) };
          })} />
          <section key={chosen!.id} id={`dev-${chosen!.id}`} className="device-section" aria-label={chosen!.name}>
            {chosen!.self_regulating ? <HeatPumpDetail dev={chosen!} /> : <WaterDetail dev={chosen!} />}
          </section>
        </>
      )}
    </div>
  );
}
