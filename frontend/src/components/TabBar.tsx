/** Tab-Leiste (Handy hochkant) als schwebende Glas-Pille – wie die
 *  Tab-Leiste in iOS: Die Markierung gleitet zum gewählten Ziel, und man kann
 *  mit dem Finger über die Leiste wischen. Die Markierung folgt dem Finger,
 *  beim Loslassen öffnet sich das Ziel darunter. „Mehr" sitzt als runder
 *  Knopf daneben.
 */
import { useEffect, useRef, useState, type PointerEvent as RPointerEvent } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { Icon, type IconName } from "./icons";

export type TabItem = { to: string; icon: IconName; label: string };

function activeIndex(items: TabItem[], path: string): number {
  // Längster passender Pfad gewinnt; "/" nur exakt
  let best = -1, len = -1;
  items.forEach((n, i) => {
    const hit = n.to === "/" ? path === "/" : path === n.to || path.startsWith(n.to + "/");
    if (hit && n.to.length > len) { best = i; len = n.to.length; }
  });
  return best;
}

export function TabBar({ items, label, moreLabel, moreActive, moreOpen, onMore }: {
  items: TabItem[]; label: string; moreLabel: string; moreActive: boolean; moreOpen: boolean; onMore: () => void;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const pill = useRef<HTMLDivElement>(null);
  const drag = useRef<{ id: number; x0: number; moved: boolean } | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const current = activeIndex(items, location.pathname);
  // Die Markierung springt mit dem Tipp um, nicht erst, wenn die Seite steht
  const [tapped, setTapped] = useState<number | null>(null);
  useEffect(() => { setTapped(null); }, [location.pathname]);
  const shown = hover ?? tapped ?? current;

  const indexAt = (clientX: number): number => {
    const el = pill.current;
    if (!el) return current;
    const r = el.getBoundingClientRect();
    const pad = 5;
    const f = (clientX - r.left - pad) / Math.max(1, r.width - 2 * pad);
    return Math.max(0, Math.min(items.length - 1, Math.floor(f * items.length)));
  };

  const onDown = (e: RPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    drag.current = { id: e.pointerId, x0: e.clientX, moved: false };
  };
  const onMove = (e: RPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    if (!d.moved && Math.abs(e.clientX - d.x0) < 8) return;
    if (!d.moved) {
      d.moved = true;
      try { pill.current?.setPointerCapture(e.pointerId); } catch { /* ältere Browser */ }
    }
    setHover(indexAt(e.clientX));
  };
  const onUp = (e: RPointerEvent<HTMLDivElement>) => {
    const d = drag.current;
    drag.current = null;
    if (!d || !d.moved) { setHover(null); return; }
    const i = indexAt(e.clientX);
    setHover(null);
    if (i !== current) navigate(items[i].to);
  };
  const onCancel = () => { drag.current = null; setHover(null); };

  return (
    <nav className="tabbar" aria-label={label}>
      <div ref={pill} className={`tabbar-pill ${hover != null ? "dragging" : ""}`}
           style={{ ["--tabs" as string]: items.length, ["--tab-i" as string]: Math.max(0, shown) }}
           onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onCancel}
           onClickCapture={(e) => { if (drag.current?.moved) e.preventDefault(); }}>
        {shown >= 0 && <span className="tab-indicator" aria-hidden="true" />}
        {items.map((n, i) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"} draggable={false}
                   onClick={(e) => { if (!e.defaultPrevented && i !== current) setTapped(i); }}
                   className={() => `tab ${i === shown ? "active" : ""}`}
                   aria-current={i === current ? "page" : undefined}>
            <Icon name={n.icon} size={24} filled={i === shown} />
            <span>{n.label}</span>
          </NavLink>
        ))}
      </div>
      <button type="button" className={`tab tab-more ${moreActive ? "active" : ""}`} aria-expanded={moreOpen}
              aria-label={moreLabel} onClick={onMore}>
        <Icon name="more" size={24} />
        <span>{moreLabel}</span>
      </button>
    </nav>
  );
}
