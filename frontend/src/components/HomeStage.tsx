/** Bühne der Handy-Übersicht: Haus oder Energiefluss.
 *
 *  Gewechselt wird per Schalter, per Tipp aufs Haus oder per Wischen. Der
 *  Wechsel wirkt wie ein Zoom: vom Haus hinaus auf die ganze Anlage und zurück.
 *  Beim Scrollen zieht die Bühne langsamer nach oben als die Karten und
 *  verblasst, während eine weiche Ebene in Seitenfarbe (.hm-veil) darüber
 *  einblendet (`useStageScroll`).
 */
import { useEffect, useLayoutEffect, useRef, useState, type RefObject, type TouchEvent } from "react";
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

/** Anteil des Scrollwegs, um den die Bühne hinter den Karten zurückbleibt. */
const LAG = 0.42;
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export function useStageScroll(root: RefObject<HTMLElement | null>, active: boolean, sky: string) {
  useEffect(() => {
    const el = root.current;
    if (!active || !el) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    const one = (sel: string) => el.querySelector<HTMLElement>(sel);
    const stage = one(".stage"), sheet = one(".hm-sheet"), veil = one(".hm-veil"), heaven = one(".sky");
    if (!stage || !sheet || !veil || !heaven) return;
    let frame = 0, end = 1, tags: HTMLElement[] = [], bar = "";
    // Gemessen wird nur, wenn sich etwas ändert, nie während des Scrollens
    const measure = () => {
      end = Math.max(1, sheet.offsetTop - 90);     // offsetTop kennt kein transform
      tags = [...stage.querySelectorAll<HTMLElement>(".hs-tag.bl, .hs-tag.br")];
    };
    const update = () => {
      frame = 0;
      // 0 = oben, 1 = die Karten sind am oberen Rand
      const y = Math.max(0, window.scrollY), p = clamp01(y / end);
      const fade = clamp01((p - 0.12) / 0.6);
      const move = calm.matches || p === 0 ? "" : `translate3d(0, ${(Math.min(y, end) * LAG).toFixed(1)}px, 0)`;
      // weich an- und auslaufen statt linear
      const opacity = (1 - fade * fade * (3 - 2 * fade)).toFixed(3);
      stage.style.transform = move && `${move} scale(${(1 - p * 0.06).toFixed(4)})`;
      stage.style.opacity = opacity;
      // Der Himmel zieht und verblasst mit: oben entsteht nie ein Streifen in Seitenfarbe
      heaven.style.transform = move;
      heaven.style.opacity = opacity;
      veil.style.opacity = clamp01(p / 0.3).toFixed(3);
      // Die unteren Werte erreicht die Überschrift der Karten zuerst: früher ausblenden
      for (const tag of tags) tag.style.opacity = clamp01(1 - p / 0.18).toFixed(3);
      el.classList.toggle("gone", p > 0.7);
      const name = p > 0.3 ? "" : el.classList.contains("hm-night") ? "--sky-night" : "--sky-day";
      if (name !== bar) { bar = name; setBarColor(name ? getComputedStyle(el).getPropertyValue(name).trim() : null); }
    };
    const remeasure = () => { measure(); bar = "?"; onScroll(); };
    const onScroll = () => { frame ||= requestAnimationFrame(update); };
    measure();
    update();
    // Höhe ändert sich mit Bildschirm und Inhalt: dann neu messen
    const ro = new ResizeObserver(remeasure);
    // Haus/Energiefluss, Tag/Nacht, hell/dunkel: Farbe der Browserleiste nachziehen
    const mo = new MutationObserver(remeasure);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    ro.observe(el);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", remeasure);
    return () => { setBarColor(null); cancelAnimationFrame(frame); ro.disconnect(); mo.disconnect(); window.removeEventListener("scroll", onScroll); window.removeEventListener("resize", remeasure); };
  }, [root, active, sky]);
}
