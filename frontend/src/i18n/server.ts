/** Texte vom Server (Gerätefelder, Befunde, Gründe, Fehler) auf Englisch.
 *
 *  Der Server schreibt deutsch. Übersetzt wird erst bei der Anzeige: explain.ts
 *  wertet die deutschen Begründungen aus und muss sie unverändert bekommen.
 *  Die Liste (server.en.ts) wird nur geladen, wenn Englisch eingestellt ist.
 */
let exact: Record<string, string> | null = null;
let patterns: { re: RegExp; out: string }[] = [];
/** Anfangs- und Endstücke: Einträge mit Leerzeichen am Rand („ (Hausanschluss-Limit)“). */
let affixes: { re: RegExp; out: string; end: boolean }[] = [];
let on = false;
const cache = new Map<string, string>();

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Vor dem ersten Bild und vor dem Umschalten auf Englisch aufrufen. */
export async function loadServerTexts(lang: string): Promise<void> {
  if (lang !== "de" && !exact) {
    try {
      const { serverEn } = await import("./server.en");
      exact = serverEn;
      patterns = Object.entries(serverEn)
        .filter(([de]) => de.includes("{}"))
        // Mehr fester Text zuerst, damit „{}: {}“ nicht alles abfängt
        .sort(([a], [b]) => b.replace(/\{\}/g, "").length - a.replace(/\{\}/g, "").length)
        .map(([de, out]) => ({ re: new RegExp(`^${de.split("{}").map(escape).join("([\\s\\S]*?)")}$`), out }));
      affixes = Object.entries(serverEn)
        .filter(([de]) => de.startsWith(" ") || de.endsWith(" "))
        .sort(([a], [b]) => b.length - a.length)
        .map(([de, out]) => {
          const end = de.startsWith(" "), part = de.split("{}").map(escape).join("(\\S+?)");
          return { re: new RegExp(end ? `${part}$` : `^${part}`), out, end };
        });
    } catch { /* Server gerade weg: Texte bleiben deutsch */ }
  }
  on = lang !== "de";
}

function translate(text: string, depth: number): string {
  if (!exact) return text;
  const hit = exact[text];
  if (hit !== undefined) return hit;
  for (const { re, out } of patterns) {
    const m = text.match(re);
    // Eingesetzte Werte können selbst Servertexte sein („… ins Netz: {Grund}“)
    if (m) return out.replace(/\{(\d+)\}/g, (_, n) => { const v = m[Number(n)] ?? ""; return depth > 0 ? translate(v, depth - 1) : v; });
  }
  for (const { re, out, end } of affixes) {
    const m = text.match(re);
    if (!m || m[0].length === text.length) continue;
    const piece = out.replace(/\{(\d+)\}/g, (_, n) => m[Number(n)] ?? "");
    return end ? translate(text.slice(0, m.index), depth) + piece : piece + translate(text.slice(m[0].length), depth);
  }
  if (depth <= 0) return text;
  // Aus Teilen zusammengesetzt: Aufzählungen und angehängte Sätze
  for (const sep of ["\n", "; ", " · ", " – ", ". ", ": ", ", "]) {
    if (!text.includes(sep)) continue;
    const parts = text.split(sep), done = parts.map((p) => translate(p, depth - 1));
    if (done.some((p, i) => p !== parts[i])) return done.join(sep);
  }
  return text;
}

/** Servertext in der eingestellten Sprache; Unbekanntes bleibt, wie es ist. */
export function st(text: string): string;
export function st(text: string | null | undefined): string | undefined;
export function st(text: string | null | undefined): string | undefined {
  if (!text) return text ?? undefined;
  if (!on || !exact) return text;
  let out = cache.get(text);
  if (out === undefined) {
    out = translate(text, 2);
    if (cache.size > 2000) cache.clear();
    cache.set(text, out);
  }
  return out;
}
