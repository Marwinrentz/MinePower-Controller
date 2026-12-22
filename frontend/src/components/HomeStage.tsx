/** Bühne der Handy-Übersicht: Haus oder Energiefluss.
 *
 *  Gewechselt wird per Schalter, per Tipp aufs Haus oder per Wischen. Der
 *  Wechsel wirkt wie ein Zoom: vom Haus hinaus auf die ganze Anlage und zurück.
 *  Beim Scrollen zieht die Bühne langsamer nach oben als die Liste, wird
 *  kleiner und verschwindet unter deren gewölbter, unscharfer Kante. Den
 *  Fortschritt (0…1) liefert `useStageScroll` als CSS-Variable --p.
 */
import { useEffect, useLayoutEffect, useRef, useState, type RefObject, type TouchEvent } from "react";
import { useI18n } from "../i18n";
import { fmtPct, fmtW } from "../lib/format";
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
  const box = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number>();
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

  useLayoutEffect(() => {
    const pane = box.current?.querySelector<HTMLElement>(`.stage-pane.${shown}`);
    if (!pane) return;
    const measure = () => setHeight(pane.offsetHeight);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(pane);
    return () => ro.disconnect();
  }, [shown, built]);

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
      <div className="stage-box" ref={box} style={{ height }}>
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

export function useStageScroll(root: RefObject<HTMLElement | null>, active: boolean) {
  useEffect(() => {
    const el = root.current;
    if (!active || !el) return;
    let frame = 0;
    const update = () => {
      frame = 0;
      const stage = el.querySelector<HTMLElement>(".stage");
      const sheet = el.querySelector<HTMLElement>(".hm-sheet");
      if (!stage || !sheet) return;
      // 0 = Bühne frei, 1 = die Liste hat sie ganz überdeckt. Los geht es, sobald
      // die Bühne den oberen Rand fast erreicht (offsetTop kennt kein transform).
      const from = Math.max(0, stage.offsetTop - 170), to = sheet.offsetTop - 90;
      const p = Math.max(0, Math.min(1, (window.scrollY - from) / Math.max(1, to - from)));
      el.style.setProperty("--p", p.toFixed(3));
      el.classList.toggle("gone", p > 0.86);
      el.classList.toggle("scrolled", window.scrollY > 6);
    };
    const onScroll = () => { frame ||= requestAnimationFrame(update); };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => { cancelAnimationFrame(frame); window.removeEventListener("scroll", onScroll); window.removeEventListener("resize", onScroll); };
  }, [root, active]);
}
