/** Historische Charts (ECharts): Leistungsverlauf, SoC, Energiebilanz,
 *  verschenkte Energie.
 *
 *  Die Charts folgen demselben Farbcode wie das Dashboard – PV grün, Netzbezug
 *  rot, Einspeisung blau, Batterie gelb – damit man zwischen Live-Ansicht und
 *  Verlauf nicht umdenken muss. Sie reagieren außerdem auf einen Themenwechsel,
 *  statt bis zum nächsten Datenabruf in den alten Farben stehen zu bleiben.
 */
import type * as echarts from "echarts";
import { useEffect, useRef, useState } from "react";
import { loadCharts } from "../lib/loadCharts";
import { onceQuiet } from "../lib/quiet";
import { useI18n } from "../i18n";
import { get } from "../lib/api";
import { cssVar, fmtDayMonth, fmtNum } from "../lib/format";

function useThemeVersion(): number {
  // Beobachtet das data-theme-Attribut, damit die Charts beim Umschalten
  // zwischen Hell und Dunkel sofort neu eingefärbt werden.
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const observer = new MutationObserver(() => setVersion((v) => v + 1));
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);
  return version;
}

type LegendItem = { name: string; color: string; dash?: string };

/** Legende unter dem Diagramm. Als HTML bricht sie bei vielen Geräten um und
 *  schiebt nichts übereinander; in ECharts lag die zweite Zeile am Handy auf
 *  der Zeitachse. Antippen blendet eine Linie aus. */
function Legend({ items, off, onToggle }: { items: LegendItem[]; off: string[]; onToggle: (name: string) => void }) {
  return (
    <div className="chart-legend">
      {items.map((x) => (
        <button key={x.name} type="button" aria-pressed={!off.includes(x.name)} onClick={() => onToggle(x.name)}>
          <i style={{ borderTopColor: x.color, borderTopStyle: x.dash === "dashed" || x.dash === "dotted" ? x.dash : "solid" }} aria-hidden="true" />
          <span>{x.name}</span>
        </button>
      ))}
    </div>
  );
}

function legendItems(option: echarts.EChartsOption | null): LegendItem[] {
  const series = option?.series;
  if (!Array.isArray(series)) return [];
  return series.filter((x) => x.name != null).map((x) => ({
    name: String(x.name), color: String((x as { color?: unknown }).color ?? ""),
    dash: (x as { lineStyle?: { type?: string } }).lineStyle?.type,
  }));
}

/** Diagramm-Hülle. Ohne `option` zeigt sie statt einer leeren Fläche, ob
 *  noch geladen wird oder ob es (noch) keine Daten gibt. */
function EChart({ option, height, loading = false }: { option: echarts.EChartsOption | null; height: number; loading?: boolean }) {
  const { t, lang } = useI18n();
  const ref = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const drawn = useRef("");
  const [ready, setReady] = useState(0);
  // Erst aufbauen, wenn das Diagramm in Sichtweite kommt: Der Aufbau kostet am
  // Handy ein paar hundert Millisekunden und hielt sonst jeden Seitenwechsel auf.
  const [near, setNear] = useState(false);
  useEffect(() => {
    if (!ref.current || near) return;
    const io = new IntersectionObserver((e) => { if (e.some((x) => x.isIntersecting)) setNear(true); }, { rootMargin: "160px" });
    io.observe(ref.current);
    // Sonst kurz nach dem Öffnen der Seite, solange nichts scrollt: Dann ist es
    // beim Hinscrollen schon fertig.
    let cancel = () => {};
    const timer = window.setTimeout(() => { cancel = onceQuiet(() => setNear(true)); }, 700);
    return () => { window.clearTimeout(timer); cancel(); io.disconnect(); };
  }, [near]);

  useEffect(() => {
    if (!ref.current || !near) return;
    let gone = false;
    let cancel = () => {};
    void loadCharts().then(({ default: lib }) => {
      if (gone) return;
      cancel = onceQuiet(() => {
        if (!ref.current) return;
        drawn.current = "";
        chartRef.current = lib.init(ref.current, "v5", { locale: lang === "en" ? "EN" : "DE" });
        setReady((n) => n + 1);
      });
    }).catch(() => undefined);      // Server gerade weg: die Fläche bleibt leer
    const onResize = () => chartRef.current?.resize();
    window.addEventListener("resize", onResize);
    return () => {
      gone = true;
      cancel();
      window.removeEventListener("resize", onResize);
      chartRef.current?.dispose();
      chartRef.current = null;
    };
  }, [lang, near]);

  // Die Seite rendert mit jeder Live-Meldung neu; gezeichnet wird nur, wenn
  // sich am Diagramm wirklich etwas geändert hat.
  const [off, setOff] = useState<string[]>([]);
  useEffect(() => {
    if (!option || !chartRef.current) return;
    const shown = { ...option, legend: { show: false, selected: Object.fromEntries(off.map((n) => [n, false])) } };
    const key = JSON.stringify(shown);
    if (key === drawn.current) return;
    drawn.current = key;
    chartRef.current.setOption(shown, { notMerge: true });
  }, [option, ready, off]);

  const items = legendItems(option);

  return (
    <>
    <div className="chart-wrap" style={{ height }}>
      <div ref={ref} style={{ height, width: "100%", visibility: option ? "visible" : "hidden" }} />
      {!option && (
        loading ? <div className="chart-empty skeleton" aria-busy="true" />
          : <div className="chart-empty"><span>{t("common.noData")}</span></div>
      )}
    </div>
    {items.length > 1 && (
      <Legend items={items} off={off} onToggle={(n) => setOff((o) => (o.includes(n) ? o.filter((x) => x !== n) : [...o, n]))} />
    )}
    </>
  );
}

type SeriesData = Record<string, { time: string; value: number }[]>;

function baseOption(): Partial<echarts.EChartsOption> {
  const dim = cssVar("--text-dim");
  const line = cssVar("--line");
  return {
    backgroundColor: "transparent",
    textStyle: { color: dim, fontFamily: "inherit", fontSize: 11.5 },
    grid: { left: 48, right: 12, top: 28, bottom: 26 },
    tooltip: {
      trigger: "axis",
      backgroundColor: cssVar("--surface"),
      borderColor: line,
      textStyle: { color: cssVar("--text-strong") },
    },
    // Gezeichnet wird die Legende als HTML unter dem Diagramm (siehe Legend)
    legend: { show: false },
  };
}

function timeAxis() {
  return {
    type: "time" as const, axisLine: { lineStyle: { color: cssVar("--line") } }, axisTick: { show: false },
    axisLabel: { hideOverlap: true, margin: 10 }, splitNumber: window.innerWidth < 640 ? 4 : 8,
  };
}

function valueAxis(name: string) {
  return {
    type: "value" as const,
    name,
    nameTextStyle: { color: cssVar("--text-dim") },
    axisLine: { show: false },
    axisTick: { show: false },
    splitLine: { lineStyle: { color: cssVar("--line") } },
    // Tausenderpunkt und Dezimalkomma wie im Rest der Oberfläche (sonst "7,000")
    axisLabel: { formatter: (v: number) => fmtNum(v, Number.isInteger(v) ? 0 : 1) },
  };
}

/** Daten zyklisch laden. `undefined` = lädt noch, `null` = nicht verfügbar. */
function usePolledData<T>(url: string, intervalMs = 60000): T | null | undefined {
  const [data, setData] = useState<T | null | undefined>(undefined);
  useEffect(() => {
    let alive = true;
    const load = () => get<T>(url)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData((prev) => (prev === undefined ? null : prev)));
    load();
    const timer = window.setInterval(load, intervalMs);
    return () => { alive = false; window.clearInterval(timer); };
  }, [url, intervalMs]);
  return data;
}

/** Ein Gerät als eigene Linie im Verlauf (Auto, Wärmepumpe, Heizstab …). */
export type DeviceLine = { id: number; name: string; field: "wallbox_power" | "water_power"; tone: string };

/** Verlauf je Gerät laden (eine Abfrage je Gerät, Quelle device:<id>). */
function useDeviceSeries(lines: DeviceLine[], range: string, intervalMs = 60000) {
  const key = lines.map((l) => `${l.id}:${l.field}`).join(",");
  const [data, setData] = useState<Record<number, { time: string; value: number }[]>>({});
  useEffect(() => {
    let alive = true;
    const load = () => Promise.all(lines.map((l) =>
      get<SeriesData>(`/api/history?fields=${l.field}&source=device:${l.id}&range=${range}`)
        .then((d) => [l.id, d[l.field] ?? []] as const)
        .catch(() => [l.id, []] as const),
    )).then((rows) => alive && setData(Object.fromEntries(rows)));
    if (lines.length) void load();
    else setData({});
    const timer = window.setInterval(() => lines.length && void load(), intervalMs);
    return () => { alive = false; window.clearInterval(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, range, intervalMs]);
  return data;
}

/** Strichart je Gerät derselben Farbe, damit zwei Wärmepumpen unterscheidbar bleiben. */
const DASHES = ["solid", "dashed", "dotted"] as const;

export function PowerHistoryChart({ range, devices = [] }: { range: string; devices?: DeviceLine[] }) {
  const { t } = useI18n();
  const data = usePolledData<SeriesData>(
    `/api/history?fields=pv_power,house_power,grid_power,battery_power&range=${range}`,
  );
  const perDevice = useDeviceSeries(devices, range);
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (data && Object.keys(data).length) {
    const mk = (field: string) => (data[field] || []).map((p) => [p.time, p.value]);
    const seen: Record<string, number> = {};
    const deviceSeries = devices.map((l) => {
      const n = (seen[l.tone] = (seen[l.tone] ?? -1) + 1);
      return {
        name: l.name, type: "line" as const, showSymbol: false, smooth: true,
        lineStyle: { width: 1.6, type: DASHES[n % DASHES.length] },
        color: cssVar(`--c-${l.tone}`),
        data: (perDevice[l.id] ?? []).map((p) => [p.time, p.value]),
      };
    });
    option = {
      ...baseOption(),
      xAxis: timeAxis(),
      yAxis: valueAxis("W"),
      series: [
        { name: t("chart.pv"), type: "line", showSymbol: false, smooth: true, areaStyle: { opacity: 0.18 },
          lineStyle: { width: 2 }, color: cssVar("--c-pv"), data: mk("pv_power") },
        { name: t("chart.house"), type: "line", showSymbol: false, smooth: true,
          lineStyle: { width: 1.6 }, color: cssVar("--c-house"), data: mk("house_power") },
        { name: t("chart.grid"), type: "line", showSymbol: false, smooth: true,
          lineStyle: { width: 1.6 }, color: cssVar("--c-grid-import"), data: mk("grid_power") },
        { name: t("chart.battery"), type: "line", showSymbol: false, smooth: true,
          lineStyle: { width: 1.6 }, color: cssVar("--c-battery"), data: mk("battery_power") },
        ...deviceSeries,
      ],
    };
  }
  return <EChart key={theme} option={option} height={280} loading={data === undefined} />;
}

/** Verschenkter Solarstrom über die Zeit – macht das Regelziel überprüfbar. */
export function WasteChart({ range }: { range: string }) {
  const { t } = useI18n();
  const data = usePolledData<SeriesData>(`/api/history?fields=waste_power,surplus&range=${range}`);
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (data && Object.keys(data).length) {
    const mk = (field: string) => (data[field] || []).map((p) => [p.time, p.value]);
    option = {
      ...baseOption(),
      xAxis: timeAxis(),
      yAxis: valueAxis("W"),
      series: [
        { name: t("chart.wasted"), type: "line", showSymbol: false, smooth: true,
          areaStyle: { opacity: 0.3 }, lineStyle: { width: 1.8 },
          color: cssVar("--c-waste"), data: mk("waste_power") },
        { name: t("chart.surplus"), type: "line", showSymbol: false, smooth: true,
          lineStyle: { width: 1.4, type: "dashed" }, color: cssVar("--c-pv"), data: mk("surplus") },
      ],
    };
  }
  return <EChart key={theme} option={option} height={260} loading={data === undefined} />;
}

export function SocChart({ range }: { range: string }) {
  const { t } = useI18n();
  const data = usePolledData<SeriesData>(`/api/history?fields=battery_soc&range=${range}`);
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (data && Object.keys(data).length) {
    option = {
      ...baseOption(),
      xAxis: timeAxis(),
      yAxis: { ...valueAxis("%"), min: 0, max: 100 },
      series: [
        { name: t("chart.soc"), type: "line", showSymbol: false, smooth: true, color: cssVar("--c-battery"),
          areaStyle: { opacity: 0.2 }, data: (data.battery_soc || []).map((p) => [p.time, p.value]) },
      ],
    };
  }
  return <EChart key={theme} option={option} height={220} loading={data === undefined} />;
}

export function EnergyBalanceChart({ range }: { range: string }) {
  const { t } = useI18n();
  const data = usePolledData<Record<string, Record<string, number>>>(
    `/api/history/energy?range=${range}`, 300000,
  );
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (data && Object.keys(data).length) {
    const days = Object.keys(data).sort();
    const short = days.map(fmtDayMonth);
    option = {
      ...baseOption(),
      xAxis: {
        type: "category", data: short,
        axisLine: { lineStyle: { color: cssVar("--line") } }, axisTick: { show: false }, axisLabel: { hideOverlap: true, margin: 10 },
      },
      yAxis: valueAxis("kWh"),
      series: [
        { name: t("chart.pv"), type: "bar", color: cssVar("--c-pv"), itemStyle: { borderRadius: [3, 3, 0, 0] },
          data: days.map((x) => +(data[x]?.pv_power ?? 0).toFixed(1)) },
        { name: t("chart.import"), type: "bar", color: cssVar("--c-grid-import"), itemStyle: { borderRadius: [3, 3, 0, 0] },
          data: days.map((x) => +(data[x]?.grid_import ?? 0).toFixed(1)) },
        { name: t("chart.export"), type: "bar", color: cssVar("--c-grid-export"), itemStyle: { borderRadius: [3, 3, 0, 0] },
          data: days.map((x) => +(data[x]?.grid_export ?? 0).toFixed(1)) },
      ],
    };
  }
  return <EChart key={theme} option={option} height={260} loading={data === undefined} />;
}

/** Kommende Strompreise als Balken; grün, was unter der Grenze liegt. */
export function PriceCurve({ prices, limit, height = 220 }: {
  prices: { start: string; minutes: number; price_ct: number }[]; limit: number | null; height?: number;
}) {
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (prices.length) {
    const labels = prices.map((p) => {
      const d = new Date(p.start);
      return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    });
    const cheap = cssVar("--c-pv");
    const normal = cssVar("--line-strong");
    const base = baseOption();
    option = {
      ...base,
      legend: undefined,
      grid: { left: 40, right: 12, top: 18, bottom: 28 },
      tooltip: {
        ...(base.tooltip as object),
        trigger: "axis",
        valueFormatter: (v) => `${fmtNum(Number(v), 1)} ct`,
      },
      xAxis: {
        type: "category", data: labels,
        axisLine: { lineStyle: { color: cssVar("--line") } }, axisTick: { show: false },
        axisLabel: { interval: (i: number) => labels[i].endsWith(":00") && new Date(prices[i].start).getHours() % 3 === 0 },
      },
      yAxis: { ...valueAxis("ct"), min: (v: { min: number }) => Math.min(0, Math.floor(v.min)) },
      series: [{
        type: "bar",
        barCategoryGap: "18%",
        data: prices.map((p, i) => ({
          value: +p.price_ct.toFixed(2),
          itemStyle: {
            color: limit != null && p.price_ct <= limit ? cheap : normal,
            borderRadius: [3, 3, 0, 0],
            borderColor: i === 0 ? cssVar("--text-strong") : undefined,
            borderWidth: i === 0 ? 1.5 : 0,
          },
        })),
        markLine: limit == null ? undefined : {
          symbol: "none", silent: true,
          lineStyle: { color: cssVar("--c-pv"), type: "dashed", width: 1.5 },
          label: { formatter: `${fmtNum(limit, 1)} ct`, color: cssVar("--text-dim"), position: "insideEndTop" },
          data: [{ yAxis: limit }],
        },
      }],
    };
  }
  return <EChart key={theme} option={option} height={height} />;
}

/** Heizleistung (Fläche) und Wassertemperatur (Linie) der letzten 24 h. */
export function WaterDayChart({ deviceId }: { deviceId: number }) {
  const { t } = useI18n();
  const data = usePolledData<SeriesData>(
    `/api/history?fields=water_power,water_temp&range=24h&source=device:${deviceId}`, 120000,
  );
  const theme = useThemeVersion();
  let option: echarts.EChartsOption | null = null;
  if (data && Object.keys(data).length) {
    const mk = (field: string) => (data[field] || []).map((p) => [p.time, p.value]);
    option = {
      ...baseOption(),
      grid: { left: 46, right: 40, top: 28, bottom: 26 },
      xAxis: timeAxis(),
      yAxis: [
        valueAxis("W"),
        { ...valueAxis("°C"), splitLine: { show: false }, min: 10, max: 80 },
      ],
      series: [
        { name: t("chart.power"), type: "line", showSymbol: false, smooth: true, step: false,
          areaStyle: { opacity: 0.25 }, lineStyle: { width: 1.2 },
          color: cssVar("--c-water"), data: mk("water_power") },
        { name: t("chart.temp"), type: "line", showSymbol: false, smooth: true, yAxisIndex: 1,
          lineStyle: { width: 2 }, color: cssVar("--water-hot"), data: mk("water_temp") },
      ],
    };
  }
  return <EChart key={theme} option={option} height={220} loading={data === undefined} />;
}
