/** Bühne der Übersicht: Haus oder Energiefluss.
 *
 *  Gewechselt wird per Schalter, per Tipp aufs Haus oder per Wischen. Der
 *  Wechsel wirkt wie ein Zoom: vom Haus hinaus auf die ganze Anlage und zurück.
 *  Beim Scrollen zieht sie langsamer und verschwindet hinter den Karten; das
 *  macht allein CSS (home.css).
 */
import { useEffect, useRef, useState, type RefObject, type TouchEvent } from "react";
import { useI18n } from "../i18n";
import { fmtPct, fmtW } from "../lib/format";
import { setBarColor } from "../store/theme";
import type { Snapshot } from "../lib/types";
import { HomeScene } from "./HomeScene";
import { PowerFlow } from "./PowerFlow";
import { Icon } from "./icons";

export type StageView = "house" | "flow";
const VIEWS: StageView[] = ["house", "flow"];

export function ViewSwitch({ view, onChange }: { view: StageView; onChange: (v: StageView) => void }) {
  const { t } = useI18n();
  return (
    <div className={`vsw ${view}`} role="radiogroup" aria-label={t("home.view")}>
      <span className="vsw-thumb" aria-hidden="true" />
      {VIEWS.map((v) => (
        <button key={v} type="button" role="radio" aria-checked={v === view} onClick={() => onChange(v)}>
          {t(v === "house" ? "home.viewHouse" : "home.viewFlow")}
        </button>
      ))}
    </div>
  );
}

export function HomeStage({ snapshot, view, onView }: { snapshot: Snapshot; view: StageView; onView: (v: StageView) => void }) {
  const { t } = useI18n();
  // Der Energiefluss wird erst beim ersten Wechsel aufgebaut und dann im
  // nächsten Bild eingeblendet, damit auch der erste Wechsel animiert ist.
  const [built, setBuilt] = useState(view === "flow");
  const [shown, setShown] = useState<StageView>(view);
  useEffect(() => {
    setBuilt((b) => b || view === "flow");
    let second = 0;
    const first = requestAnimationFrame(() => { second = requestAnimationFrame(() => setShown(view)); });
    return () => { cancelAnimationFrame(first); cancelAnimationFrame(second); };
  }, [view]);

  const start = useRef<{ x: number; y: number } | null>(null);
  const onStart = (e: TouchEvent) => { start.current = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null; };
  const onEnd = (e: TouchEvent) => {
    const s = start.current;
    start.current = null;
    if (!s) return;
    const dx = e.changedTouches[0].clientX - s.x, dy = e.changedTouches[0].clientY - s.y;
    if (Math.abs(dx) > 48 && Math.abs(dx) > 1.6 * Math.abs(dy)) onView(dx < 0 ? "flow" : "house");
  };

  return (
    <section className="stage" aria-label={t(view === "house" ? "home.viewHouse" : "home.viewFlow")} onTouchStart={onStart} onTouchEnd={onEnd}>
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
      el.classList.toggle("covered", seen <= 0.01);
      paint();
    }, { threshold: [0, 0.01, 0.3] });
    io.observe(mark);
    const mo = new MutationObserver(paint);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => { io.disconnect(); mo.disconnect(); setBarColor(null); };
  }, [root, active, sky]);
}
