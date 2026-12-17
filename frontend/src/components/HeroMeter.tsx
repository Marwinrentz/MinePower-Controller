/** Großer Messwert mit Leiste – wie der Ladestand auf der Auto-Seite, für
 *  Temperaturen (Warmwasser, Wärmepumpe, Klima) und den Akku. Von weitem
 *  lesbar: große Zahl, darunter eine Leiste mit Ziel-Markierung. */
import { fmtNum } from "../lib/format";

export function HeroMeter({ label, value, unit, min, max, target, targetText, tone = "heat", active = false, decimals = 0, ticks = [] }: {
  label: string;
  value: number | null;
  unit: string;
  /** Bereich der Leiste */
  min: number;
  max: number;
  target?: number | null;
  targetText?: string | null;
  tone?: "heat" | "cool" | "car" | "battery" | "cheap" | "expensive";
  active?: boolean;
  decimals?: number;
  /** weitere Markierungen (z. B. Batterie-Vorrang), gestrichelt */
  ticks?: { at: number; title: string }[];
}) {
  const pct = (v: number) => Math.max(0, Math.min(100, ((v - min) / (max - min)) * 100));
  return (
    <div className={`car-soc hero-meter tone-${tone}`}>
      <span className="car-soc-label">{label}</span>
      <span className="car-soc-row">
        <span className="car-soc-value num">{value != null ? <>{fmtNum(value, decimals)}<small>{unit}</small></> : "–"}</span>
        {targetText && <span className="car-soc-target num">{targetText}</span>}
      </span>
      <div className="car-socbar" role="meter" aria-label={label} aria-valuenow={value ?? undefined}
           aria-valuemin={min} aria-valuemax={max}>
        <div className={`car-socbar-fill hero-meter-fill ${active ? "on" : ""}`}
             style={{ width: `${value != null ? Math.max(2, pct(value)) : 0}%` }} />
        {ticks.map((k) => <span key={k.title} className="car-socbar-target tick" title={k.title} style={{ left: `${pct(k.at)}%` }} />)}
        {target != null && <span className="car-socbar-target" style={{ left: `${pct(target)}%` }} />}
      </div>
    </div>
  );
}
