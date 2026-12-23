/** ECharts mit Einrichtung. Eigenes Paket, das erst mit dem ersten sichtbaren
 *  Diagramm geladen wird: Es ist größer als der ganze Rest der App. */
import * as echarts from "echarts";
// ECharts 6 hat neue Standardwerte (Farben, Legende, Achsen). Das v5-Theme
// hält die Diagramme optisch auf dem bisherigen Stand.
import "echarts/theme/v5";
// Monats- und Wochentagsnamen auf den Zeitachsen (sonst englisch: "Oct").
import langDE from "echarts/lib/i18n/langDE.js";

echarts.registerLocale("DE", langDE);
export default echarts;
