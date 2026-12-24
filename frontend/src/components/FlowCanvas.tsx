/** Lichtimpulse des Stromflusses auf einer eigenen Zeichenfläche.
 *
 *  Früher liefen sie als SVG-Striche mit wanderndem stroke-dashoffset. Das
 *  rechnet kein Handy-Browser auf der Grafikkarte: In jedem Bild wurden Stile
 *  neu berechnet und die ganze Szene samt Hausbildern neu gemalt. Hier wird
 *  nur gemalt, was sich bewegt; Bilder und ruhende Leitungen bleiben stehen.
 *
 *  Ohne Bewegungswunsch (prefers-reduced-motion) steht ein einzelnes Bild,
 *  dessen Schweif die Richtung zeigt.
 */
import { useEffect, useRef } from "react";
import { motionHeld } from "../lib/motion";
import { isMoving } from "../lib/quiet";
import { flowPace, type FlowDir } from "./FlowPath";

export type CanvasFlow = {
  key: string; d: string; dir: FlowDir; watts: number;
  /** Name der Farbvariable, z. B. "--c-pv" */
  color: string; width: number; len: number; tail: number;
};

type Point = [number, number];
const SAMPLES = 96;
const cache = new Map<string, Point[]>();

/** Punkte in gleichem Abstand entlang der Leitung, einmal je Verlauf. */
function points(d: string): Point[] {
  let p = cache.get(d);
  if (!p) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    const total = path.getTotalLength();
    p = Array.from({ length: SAMPLES + 1 }, (_, i) => {
      const q = path.getPointAtLength((total * i) / SAMPLES);
      return [q.x, q.y] as Point;
    });
    cache.set(d, p);
  }
  return p;
}

/** Schweif in Lagen mit gemeinsamem Kopf: übereinander ein weicher Verlauf. */
const LAYERS = [1, 0.82, 0.65, 0.49, 0.34, 0.17];
/** Dicke Leitungen (Fokus der Wand): feinere Lagen, sonst sieht man Stufen. */
const FINE = Array.from({ length: 24 }, (_, i) => 1 - i / 24);

function toRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.trim().replace("#", ""), 16);
  return Number.isNaN(n) ? [148, 163, 184] : [n >> 16, (n >> 8) & 255, n & 255];
}

function trace(ctx: CanvasRenderingContext2D, p: Point[], from: number, to: number) {
  const a = Math.max(0, from) * SAMPLES, b = Math.min(1, to) * SAMPLES;
  if (b - a < 0.05) return false;
  const at = (v: number): Point => {
    const i = Math.min(SAMPLES - 1, Math.floor(v)), f = v - i;
    return [p[i][0] + (p[i + 1][0] - p[i][0]) * f, p[i][1] + (p[i + 1][1] - p[i][1]) * f];
  };
  ctx.beginPath();
  ctx.moveTo(...at(a));
  for (let i = Math.floor(a) + 1; i < b; i++) ctx.lineTo(p[i][0], p[i][1]);
  ctx.lineTo(...at(b));
  return true;
}

export function FlowCanvas({ box, flows, className = "" }: { box: [number, number, number, number]; flows: CanvasFlow[]; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef(flows);
  live.current = flows;
  const wake = useRef<() => void>(() => {});
  const [vx, vy, vw, vh] = box;

  useEffect(() => {
    const canvas = ref.current, ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    const phase = new Map<string, number>();
    let colors = new Map<string, [number, number, number]>();
    let frame = 0, timer = 0, last = 0;

    const size = () => {
      const k = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.round(canvas.clientWidth * k), h = Math.round(canvas.clientHeight * k);
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    };
    const color = (name: string) => {
      let c = colors.get(name);
      if (!c) { c = toRgb(getComputedStyle(canvas).getPropertyValue(name)); colors.set(name, c); }
      return c;
    };
    const draw = (dt: number) => {
      const scale = canvas.width / vw;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.setTransform(scale, 0, 0, scale, -vx * scale, -vy * scale);
      ctx.lineJoin = "round";
      for (const f of live.current) {
        if (f.dir === "none") continue;
        const p = points(f.d), [r, g, b] = color(f.color);
        const n = Math.max(1, Math.round(f.len / (f.tail * 2.6)));      // Impulse gleichzeitig unterwegs
        const period = 1 / n, tail = Math.min(period * 0.72, f.tail / f.len);
        const speed = period / Math.max(0.7, (flowPace(f.watts) * f.len) / 100 / n);
        const at = ((phase.get(f.key) ?? tail) + dt * speed) % period;
        phase.set(f.key, at);
        ctx.lineWidth = f.width;
        const wide = f.width > 2, layers = wide ? FINE : LAYERS;
        for (let i = 0; i <= n; i++) {
          const head = at + i * period;
          layers.forEach((k, j) => {
            const top = !wide && j === LAYERS.length - 1;
            const lo = head - tail * k;
            if (!(f.dir === "rev" ? trace(ctx, p, 1 - head, 1 - lo) : trace(ctx, p, lo, head))) return;
            ctx.lineCap = top ? "round" : "butt";
            const m = (v: number) => (top ? Math.round(v + (255 - v) * 0.25) : v);
            ctx.strokeStyle = `rgba(${m(r)}, ${m(g)}, ${m(b)}, ${top ? 0.85 : wide ? 0.09 : 0.3})`;
            ctx.stroke();
          });
        }
      }
    };
    // Steht still hinter einem Blatt, außer Sicht und solange gescrollt wird
    let seen = true;
    const idle = () => motionHeld() || isMoving() || !seen || canvas.closest(".stage-pane.out, .wall-pane.out") !== null;
    const tick = (now: number) => {
      frame = 0;
      if (idle()) { last = 0; timer = window.setTimeout(next, 80); return; }
      // 30 Bilder je Sekunde genügen dem Stromfluss und halbieren die Last
      if (last && now - last < 30) { next(); return; }
      draw(last ? Math.min(0.06, (now - last) / 1000) : 0);
      last = now;
      next();
    };
    const next = () => {
      if (calm.matches || !live.current.some((f) => f.dir !== "none")) { last = 0; draw(0); return; }
      frame ||= requestAnimationFrame(tick);
    };
    const refresh = () => { colors = new Map(); size(); draw(0); };

    wake.current = () => { if (!frame) { window.clearTimeout(timer); next(); } };
    // Der Beobachter meldet sich einmal von selbst, nach dem Layout und vor dem
    // ersten Bild. Vorher zu messen würde ein zusätzliches Layout erzwingen.
    const ro = new ResizeObserver(() => { refresh(); next(); });
    ro.observe(canvas);
    const io = new IntersectionObserver((e) => { seen = e[e.length - 1].isIntersecting; });
    io.observe(canvas);
    // Hell/Dunkel (Seite oder Szene) ändert die Farbvariablen
    const mo = new MutationObserver(refresh);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => { cancelAnimationFrame(frame); window.clearTimeout(timer); ro.disconnect(); io.disconnect(); mo.disconnect(); wake.current = () => {}; };
  }, [vx, vy, vw, vh]);

  // Neue Messwerte: weiterlaufen lassen, falls gerade nichts floss
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    wake.current();
  }, [flows]);

  return <canvas ref={ref} className={`fl-canvas ${className}`} aria-hidden="true" />;
}
