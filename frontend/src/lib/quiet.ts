/** Vorfahrt für den Finger.
 *
 *  Neue Messwerte lassen die Seite neu rechnen. Fällt das mitten in eine
 *  Scrollbewegung oder in das Öffnen eines Blatts, fehlen dort Bilder, und es
 *  ruckelt. Deshalb wartet jede Aktualisierung, bis Finger und Seite ruhen
 *  (`whenQuiet`). Nur der neueste Stand zählt, Zwischenstände verfallen.
 */
import { motionHeld } from "./motion";

const SETTLE_MS = 160;
/** Spätestens dann wird aktualisiert, auch wenn jemand ununterbrochen scrollt. */
const LIMIT_MS = 6000;

let busyUntil = 0;
let waitingSince = 0;
let pending: (() => void) | null = null;
let timer = 0;

const now = () => performance.now();
export const isMoving = () => now() < busyUntil;

/** Für diese Zeit gilt die Oberfläche als beschäftigt (z. B. Blatt gleitet herein). */
export function holdUpdates(ms: number) {
  busyUntil = Math.max(busyUntil, now() + ms);
}

function flush() {
  timer = 0;
  if (!pending) return;
  const wait = Math.min(busyUntil - now(), waitingSince + LIMIT_MS - now());
  if (wait > 0) { timer = window.setTimeout(flush, wait); return; }
  const run = pending;
  pending = null;
  run();
}

export function whenQuiet(run: () => void) {
  if (!pending) waitingSince = now();
  pending = run;
  if (!timer) flush();
}

/** Teure Einmal-Arbeit (Diagramm aufbauen): erst, wenn die Seite ruht.
 *  Liefert eine Funktion zum Abbestellen. */
export function onceQuiet(run: () => void): () => void {
  let id = 0;
  const attempt = () => {
    const wait = busyUntil - now();
    if (wait > 0) id = window.setTimeout(attempt, wait);
    else run();
  };
  attempt();
  return () => window.clearTimeout(id);
}

/** Endlos laufende Animationen (Stromfluss) stehen, solange gescrollt wird.
 *  Sonst malt der Browser sie in jedem Bild neu, während er schieben soll. */
let frozen: Animation[] = [];
let thaw = 0;

function freeze() {
  if (!thaw) {
    frozen = document.getAnimations().filter((a) => a.playState === "running" && a.effect?.getTiming().iterations === Infinity);
    frozen.forEach((a) => a.pause());
    thaw = window.setTimeout(resume, SETTLE_MS);
  }
}

function resume() {
  // Hinter einem offenen Blatt bleibt alles stehen, bis es zu ist
  const wait = motionHeld() ? 200 : busyUntil - now();
  if (wait > 0) { thaw = window.setTimeout(resume, wait); return; }
  thaw = 0;
  frozen.forEach((a) => { if (a.playState === "paused") a.play(); });
  frozen = [];
}

if (typeof window !== "undefined") {
  const touch = () => { holdUpdates(SETTLE_MS); freeze(); };
  // capture: auch das Scrollen innerhalb eines Blatts; passive: hält es nie auf
  window.addEventListener("scroll", touch, { capture: true, passive: true });
  window.addEventListener("touchmove", touch, { capture: true, passive: true });
}

/** Unveränderte Teile behalten ihre alte Referenz. So erkennt `memo`, dass
 *  sich an einem Gerät nichts getan hat, und lässt seine Karte in Ruhe. */
export function share<T>(prev: unknown, next: T): T {
  if (Object.is(prev, next)) return next;
  if (typeof prev !== "object" || typeof next !== "object" || !prev || !next || Array.isArray(prev) !== Array.isArray(next)) return next;
  const a = prev as Record<string, unknown>, b = next as Record<string, unknown>;
  const keys = Object.keys(b);
  let same = keys.length === Object.keys(a).length;
  const out = (Array.isArray(next) ? [] : {}) as Record<string, unknown>;
  for (const k of keys) {
    out[k] = share(a[k], b[k]);
    if (!(k in a) || !Object.is(out[k], a[k])) same = false;
  }
  return (same ? prev : out) as T;
}
