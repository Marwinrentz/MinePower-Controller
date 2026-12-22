/** Netz-Waage: Steht der Hausanschluss auf null?
 *
 *  Mitte = 0 W. Der Balken wächst nach links (Einspeisung) oder rechts (Bezug).
 *  Um die Mitte liegt das Zielband, das wirksame Totband der Regelung: Bleibt
 *  der Zeiger darin, regelt die Anlage sauber und die Waage ist grün.
 */
import { useI18n } from "../i18n";
import { fmtW } from "../lib/format";
import type { Snapshot } from "../lib/types";
import { useAnimatedNumber } from "./ui";

/** Feste Skalenstufen, damit die Anzeige nicht bei jedem Messwert „atmet“. */
const SCALES = [1000, 2000, 3000, 5000, 8000, 12000, 20000, 30000];

export function BalanceMeter({ snapshot }: { snapshot: Snapshot }) {
  const { t } = useI18n();
  const grid = snapshot.grid_power ?? 0;
  const shown = useAnimatedNumber(grid);
  const scale = SCALES.find((s) => s >= Math.abs(grid) * 1.2) ?? SCALES[SCALES.length - 1];
  const band = Math.max(snapshot.deadband_w || 0, 50);
  const tone = Math.abs(grid) <= band ? "ok" : grid > 0 ? "import" : "export";
  const label = tone === "ok" ? t("dash.balancePerfect") : tone === "import" ? t("dash.import") : t("dash.export");
  const half = (w: number) => Math.min(50, (Math.abs(w) / scale) * 50);
  const pos = 50 + Math.sign(shown) * half(shown);
  return (
    <div className={`nb nb-${tone}`} role="img" aria-label={`${t("dash.balanceTitle")}: ${label}, ${fmtW(Math.abs(grid))}`}>
      <div className="nb-head">
        <span>{t("dash.export")}</span>
        <span className="nb-now"><strong className="num">{fmtW(Math.abs(shown))}</strong> {label}</span>
        <span>{t("dash.import")}</span>
      </div>
      <div className="nb-track">
        <span className="nb-band" style={{ left: `${50 - half(band)}%`, width: `${2 * half(band)}%` }} />
        <span className="nb-fill" style={{ left: `${Math.min(50, pos)}%`, width: `${Math.abs(pos - 50)}%` }} />
        <span className="nb-zero" />
        <span className="nb-pin" style={{ left: `${pos}%` }} />
      </div>
      <div className="nb-scale num"><span>{fmtW(scale)}</span><span>0</span><span>{fmtW(scale)}</span></div>
    </div>
  );
}
