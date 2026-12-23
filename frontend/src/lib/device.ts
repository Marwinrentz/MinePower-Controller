/** Welches Gerät ist das? Danach richtet sich der Rahmen der App:
 *
 *  • phone:   Handy, hoch oder quer. Tab-Leiste unten bzw. Symbolleiste links.
 *  • tablet:  Finger auf großem Bildschirm (iPad, Android-Tablet), auch quer.
 *             Aufbau wie am Handy, nur breiter, mit Tab-Leiste.
 *  • desktop: Maus und Platz für die Seitenleiste.
 *
 *  Der Wert steht als data-layout am <html>. public/theme-init.js setzt ihn
 *  nach denselben Regeln schon vor dem ersten Bild; hier wird er beim Drehen,
 *  Teilen des Bildschirms und Ändern der Fenstergröße nachgezogen.
 */
import { useSyncExternalStore } from "react";

export type Layout = "phone" | "tablet" | "desktop";

const PHONE = "(max-width: 640px), (max-width: 1023px) and (max-height: 540px) and (orientation: landscape)";
const WIDE = "(min-width: 1024px)";
const COARSE = "(pointer: coarse)";

/** iPads geben sich in Safari als Mac aus; verraten werden sie durch ihre Fingerzahl. */
export function isTouchDevice(nav: Pick<Navigator, "userAgent" | "maxTouchPoints"> = navigator): boolean {
  return /iPhone|iPad|iPod|Android/i.test(nav.userAgent)
    || (/Macintosh/.test(nav.userAgent) && nav.maxTouchPoints > 1)
    || window.matchMedia(COARSE).matches;
}

export function detectLayout(): Layout {
  if (window.matchMedia(PHONE).matches) return "phone";
  return window.matchMedia(WIDE).matches && !isTouchDevice() ? "desktop" : "tablet";
}

let current: Layout = typeof window === "undefined" ? "desktop" : detectLayout();
const listeners = new Set<() => void>();

if (typeof window !== "undefined") {
  const update = () => {
    const next = detectLayout();
    document.documentElement.dataset.layout = next;
    if (next === current) return;
    current = next;
    listeners.forEach((l) => l());
  };
  update();
  [PHONE, WIDE, COARSE].forEach((q) => window.matchMedia(q).addEventListener("change", update));
}

export function useLayout(): Layout {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => current);
}
