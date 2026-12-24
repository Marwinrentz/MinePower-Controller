/** Bühne der Übersicht: Haus oder Energiefluss.
 *
 *  Gewechselt wird per Schalter, per Tipp aufs Haus oder per Wischen. Der
 *  Wechsel wirkt wie ein Zoom: vom Haus hinaus auf die ganze Anlage und zurück.
 *  Beim Scrollen zieht sie langsamer und verschwindet hinter den Karten; das
 *  macht allein CSS (home.css).
 */
import { useEffect, type RefObject } from "react";
import { useI18n } from "../i18n";
import { fmtPct, fmtW } from "../lib/format";
import { setBarColor } from "../store/theme";
import type { Snapshot } from "../lib/types";
import { HomeScene } from "./HomeScene";
import { PowerFlow } from "./PowerFlow";
import { Icon } from "./icons";
import { useSwipe, useViewChange } from "./viewChange";

export type StageView = "house" | "flow";
export function HomeStage({ snapshot, view, onView }: { snapshot: Snapshot; view: StageView; onView: (v: StageView) => void }) {
  const { t } = useI18n();
  const { built, shown } = useViewChange<StageView>(view, "flow");
  const swipe = useSwipe(() => onView("flow"), () => onView("house"));

  return (
    <section className="stage" aria-label={t(view === "house" ? "home.viewHouse" : "home.viewFlow")} {...swipe}>
      <div className="stage-box">
        <div className={`stage-pane house ${shown === "house" ? "in" : "out"}`}>
          <HomeScene snapshot={snapshot} onHouse={() => onView("flow")} />
        </div>
        {built && (
          <div className={`stage-pane flow ${shown === "flow" ? "in" : "out"}`}>
            <PowerFlow snapshot={snapshot} onHouse={() => onView("house")} />
          </div>
        )}
      </div>
    </section>
  );
}

/** Schmale Leiste am oberen Rand, sobald die Bühne weggescrollt ist. */
export function StageBar({ snapshot }: { snapshot: Snapshot }) {
  const { t } = useI18n();
  const grid = snapshot.grid_power ?? 0;
  const top = () => window.scrollTo({ top: 0, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  return (
    <button type="button" className="hm-bar" onClick={top} aria-label={t("home.toTop")}>
      <span className="tone-pv"><Icon name="sun" size={16} filled /><b className="num">{fmtW(snapshot.pv_power)}</b></span>
      <span className="tone-house"><Icon name="house" size={16} /><b className="num">{fmtW(snapshot.house_power)}</b></span>
      <span className={grid < -20 ? "tone-grid-export" : "tone-grid-import"}><Icon name="grid" size={16} /><b className="num">{fmtW(Math.abs(grid))}</b></span>
      {snapshot.battery && <span className="tone-battery"><Icon name="battery" size={16} filled /><b className="num">{fmtPct(snapshot.battery.soc)}</b></span>}
    </button>
  );
}

/** Merkt sich, wie weit die Bühne aus dem Bild ist: .gone zeigt die schmale
 *  Leiste, .covered (ganz verdeckt) blendet das Haus aus, damit es unter den
 *  Karten nichts mehr kostet. Färbt die Browserleiste passend zum Himmel.
 *
 *  Bewusst ohne Scroll-Ereignis: Safari scrollt auf der Grafikkarte, ein Skript
 *  hinkt immer ein Bild hinterher. Genau das war als Ruckeln zu sehen. Das
 *  langsamere Ziehen des Hauses macht deshalb allein CSS (home.css). Beobachtet
 *  wird die Marke am Platz der Bühne, denn die Bühne selbst bleibt oben haften. */
export function useStageGone(root: RefObject<HTMLElement | null>, active: boolean, sky: string) {
  useEffect(() => {
    const el = root.current, mark = el?.querySelector(".stage-mark");
    if (!active || !el || !mark) return;
    let gone = false;
    const paint = () => {
      const name = gone ? "" : el.classList.contains("hm-night") ? "--sky-night" : "--sky-day";
      setBarColor(name ? getComputedStyle(el).getPropertyValue(name).trim() : null);
    };
    const io = new IntersectionObserver((e) => {
      const seen = e[e.length - 1].intersectionRatio;
      gone = seen < 0.3;
      el.classList.toggle("gone", gone);
      paint();
    }, { threshold: [0, 0.3] });
    io.observe(mark);
    const mo = new MutationObserver(paint);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    // Ausgeblendet wird das Haus erst eine Bildschirmhöhe später. Der Beobachter
    // meldet sich beim schnellen Zurückscrollen verspätet; läge die Grenze am
    // Bildrand, fehlte das Haus dann kurz und spränge ins Bild.
    const far = new IntersectionObserver((e) => el.classList.toggle("covered", !e[e.length - 1].isIntersecting), { rootMargin: "100% 0px 0px 0px" });
    far.observe(mark);
    return () => { io.disconnect(); far.disconnect(); mo.disconnect(); setBarColor(null); };
  }, [root, active, sky]);
}
