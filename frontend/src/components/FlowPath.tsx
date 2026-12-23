/** Stromfluss als ruhiger Lichtimpuls: eine feine Leitung, auf der ein heller
 *  Kopf mit auslaufendem Schweif wandert (statt laufender Punkte).
 *
 *  Der Schweif besteht aus übereinanderliegenden, durchscheinenden Strichen mit
 *  gemeinsamem Kopf. Weil er zeigt, wohin er zieht, bleibt die Richtung auch
 *  ohne Bewegung (prefers-reduced-motion) ablesbar. Animiert wird nur
 *  stroke-dashoffset.
 */
import type { CSSProperties } from "react";

export type FlowDir = "fwd" | "rev" | "none";

/** Sekunden je 100 Einheiten Weg: 100 W ruhig, 10 kW zügig. */
export const flowPace = (w: number) => Math.max(0.9, Math.min(3.4, 3.4 - Math.log10(Math.max(w, 50) / 50) * 1.05));

/** Längenanteile der Schweif-Ebenen: übereinander ergeben sie einen weichen Verlauf. */
const TAIL = [1, 0.82, 0.65, 0.49, 0.34, 0.17];

export function FlowPath({ d, dir, watts = 1000, color, width, len = 100, casing = false, tail = 30, still = false }: {
  d: string; dir: FlowDir; watts?: number; color: string; width: number;
  /** ungefähre Weglänge in Einheiten der viewBox (für gleiches Tempo überall) */
  len?: number; casing?: boolean; tail?: number;
  /** nur die ruhende Leitung; die Impulse malt FlowCanvas */
  still?: boolean;
}) {
  const on = dir !== "none";
  const n = Math.max(1, Math.round(len / (tail * 2.6)));   // Impulse gleichzeitig unterwegs
  const period = 100 / n;
  const t = Math.min(period * 0.72, (tail / len) * 100);
  const dur = (flowPace(watts) * len) / 100 / n;
  const layer = (k: number, i: number) => {
    const l = t * k;
    const o = dir === "rev" ? 0 : -(t - l);
    return (
      <path key={i} className={`fl-run ${i === TAIL.length - 1 ? "head" : ""}`} d={d} pathLength={100}
            strokeDasharray={`${l.toFixed(2)} ${(period - l).toFixed(2)}`}
            style={{ "--o": `${o.toFixed(2)}px`, "--e": `${(o + (dir === "rev" ? period : -period)).toFixed(2)}px` } as CSSProperties} />
    );
  };
  return (
    <g className={`fl ${on ? "on" : ""} dir-${dir}`}
       style={{ "--fc": color, "--fw": width, "--fd": `${Math.max(0.7, dur).toFixed(2)}s` } as CSSProperties}>
      {casing && <path className="fl-casing" d={d} />}
      <path className="fl-base" d={d} />
      {on && !still && TAIL.map(layer)}
    </g>
  );
}
