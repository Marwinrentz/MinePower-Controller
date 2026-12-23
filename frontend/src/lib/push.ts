/** Push-Mitteilungen auf diesem Gerät an- und abmelden.
 *
 *  Voraussetzung ist HTTPS (Vorgabe der Browser). Auf iPhone und iPad geht es
 *  außerdem nur in der installierten App (Home-Bildschirm, ab iOS 16.4).
 *  `pushBlocker` sagt, woran es liegt, statt den Schalter einfach zu verstecken.
 */
import { api, get, post } from "./api";

export const PUSH_TOPICS = ["price", "car", "battery", "surplus", "fault"] as const;
export type PushTopic = (typeof PUSH_TOPICS)[number];
export type PushState = { subscribed: boolean; topics: PushTopic[]; quiet_night: boolean };
export type PushBlocker = "http" | "install" | "unsupported" | "denied" | null;

const WANTED = "mp_push";       // letzte Wahl dieses Geräts, für resyncPush

function isApple(): boolean {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
}

export function pushBlocker(): PushBlocker {
  if (!window.isSecureContext) return "http";
  if (isApple() && !window.matchMedia("(display-mode: standalone)").matches) return "install";
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) return "unsupported";
  return Notification.permission === "denied" ? "denied" : null;
}

function bytes(base64url: string): Uint8Array<ArrayBuffer> {
  const raw = atob(base64url.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

async function registration(): Promise<ServiceWorkerRegistration> {
  if (!(await navigator.serviceWorker.getRegistration())) await navigator.serviceWorker.register("/sw.js");
  return navigator.serviceWorker.ready;
}

async function current(): Promise<PushSubscription | null> {
  if (pushBlocker()) return null;
  return (await (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription()) ?? null;
}

/** Anmeldung beim Push-Dienst holen; nach einem neuen Server-Schlüssel erneuern. */
async function ensure(): Promise<PushSubscription> {
  const reg = await registration();
  const key = bytes((await get<{ key: string }>("/api/push/key")).key);
  let sub = await reg.pushManager.getSubscription();
  const used = sub?.options.applicationServerKey ? new Uint8Array(sub.options.applicationServerKey) : null;
  if (sub && used && (used.length !== key.length || used.some((b, i) => b !== key[i]))) {
    await sub.unsubscribe();
    sub = null;
  }
  return sub ?? reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
}

export async function readPush(): Promise<PushState> {
  const sub = await current();
  if (!sub) return { subscribed: false, topics: [], quiet_night: true };
  return post<PushState>("/api/push/state", { endpoint: sub.endpoint });
}

export async function savePush(topics: PushTopic[], quietNight: boolean): Promise<PushState> {
  // Muss die erste Aktion nach dem Tipp sein, sonst fragt Safari nicht
  if (Notification.permission !== "granted" && (await Notification.requestPermission()) !== "granted") throw new Error("denied");
  const { endpoint, keys } = (await ensure()).toJSON();
  const state = await api<PushState>("/api/push/subscription", {
    method: "PUT", body: JSON.stringify({ endpoint, keys, topics, quiet_night: quietNight }),
  });
  localStorage.setItem(WANTED, JSON.stringify({ topics: state.topics, quiet: state.quiet_night }));
  return state;
}

export async function leavePush(): Promise<void> {
  localStorage.removeItem(WANTED);
  const sub = await current();
  if (!sub) return;
  await post("/api/push/unsubscribe", { endpoint: sub.endpoint }).catch(() => undefined);
  await sub.unsubscribe();
}

export async function testPush(): Promise<void> {
  const sub = await current();
  if (sub) await post("/api/push/test", { endpoint: sub.endpoint });
}

/** Beim Start: War Push hier an, kennt der Server das Gerät aber nicht mehr
 *  (Neuinstallation, neue Adresse vom Push-Dienst), still wieder anmelden. */
export async function resyncPush(): Promise<void> {
  try {
    const wanted = JSON.parse(localStorage.getItem(WANTED) ?? "null") as { topics: PushTopic[]; quiet: boolean } | null;
    if (!wanted || pushBlocker() || Notification.permission !== "granted") return;
    if (!(await readPush()).subscribed) await savePush(wanted.topics, wanted.quiet);
  } catch { /* offline: beim nächsten Start */ }
}
