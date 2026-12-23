/** Diagramm-Bibliothek nachladen. Kurz nach dem Start wird sie im Leerlauf
 *  vorgeladen: Ihr Einlesen dauert am Handy spürbar und soll nie in eine
 *  Scrollbewegung fallen. */
import { onceQuiet } from "./quiet";

export const loadCharts = () => import("./echarts");

export function preloadCharts(): () => void {
  let cancel = () => {};
  const timer = window.setTimeout(() => {
    cancel = onceQuiet(() => { loadCharts().catch(() => undefined); });
  }, 1200);
  return () => { window.clearTimeout(timer); cancel(); };
}
