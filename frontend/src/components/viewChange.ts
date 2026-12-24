/** Wechsel zwischen zwei Ansichten auf derselben Bühne (Übersicht und Wand).
 *
 *  Die zweite Ansicht wird erst beim ersten Wechsel aufgebaut und dann im
 *  nächsten Bild eingeblendet, damit auch der erste Wechsel animiert ist. */
import { useEffect, useRef, useState, type TouchEvent } from "react";

export function useViewChange<V extends string>(view: V, second: V): { built: boolean; shown: V } {
  const [built, setBuilt] = useState(view === second);
  const [shown, setShown] = useState<V>(view);
  useEffect(() => {
    setBuilt((b) => b || view === second);
    let next = 0;
    const first = requestAnimationFrame(() => { next = requestAnimationFrame(() => setShown(view)); });
    return () => { cancelAnimationFrame(first); cancelAnimationFrame(next); };
  }, [view, second]);
  return { built, shown };
}

/** Waagerechtes Wischen: nach links die zweite, nach rechts die erste Ansicht. */
export function useSwipe(onLeft: () => void, onRight: () => void) {
  const start = useRef<{ x: number; y: number } | null>(null);
  return {
    onTouchStart: (e: TouchEvent) => {
      start.current = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null;
    },
    onTouchEnd: (e: TouchEvent) => {
      const s = start.current;
      start.current = null;
      if (!s) return;
      const dx = e.changedTouches[0].clientX - s.x, dy = e.changedTouches[0].clientY - s.y;
      if (Math.abs(dx) > 48 && Math.abs(dx) > 1.6 * Math.abs(dy)) (dx < 0 ? onLeft : onRight)();
    },
  };
}
