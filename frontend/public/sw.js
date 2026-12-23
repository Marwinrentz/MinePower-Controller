/* MinePower Service Worker
 *
 * Zweck: Die Webapp startet auf dem Handy sofort (auch bei schlechtem WLAN)
 * und zeigt bei nicht erreichbarem Server die gewohnte Oberfläche statt einer
 * Browser-Fehlerseite. Live-Daten kommen weiter nur vom Server.
 *
 * Regeln:
 *  - /api/** wird nie zwischengespeichert (Messwerte, Schalten, Anmeldung).
 *  - Seitenaufrufe: erst Netz, bei Fehler die zuletzt geladene index.html.
 *  - /assets/** trägt einen Hash im Namen und ändert sich nie: aus dem Cache.
 *  - Übrige statische Dateien (Icons, Manifest): Cache, im Hintergrund erneuert.
 *
 * Push: zeigt Mitteilungen des Servers an und öffnet beim Antippen die
 * passende Seite in der schon offenen App.
 */
const CACHE = "minepower-v2";
const SHELL = ["/", "/manifest.webmanifest", "/icon-192.png", "/logo.svg", "/theme-init.js"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => undefined).then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function put(request, response) {
  if (response && response.ok && response.type === "basic") {
    const copy = response.clone();
    caches.open(CACHE).then((c) => c.put(request, copy)).catch(() => undefined);
  }
  return response;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/sw.js") return;

  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req)
        .then((res) => put("/", res))
        .catch(() => caches.match("/").then((r) => r || Response.error())),
    );
    return;
  }

  if (url.pathname.startsWith("/assets/")) {
    event.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => put(req, res))));
    return;
  }

  event.respondWith(
    caches.match(req).then((hit) => {
      const net = fetch(req).then((res) => put(req, res)).catch(() => hit);
      return hit || net;
    }),
  );
});

self.addEventListener("push", (event) => {
  let m = {};
  try { m = event.data ? event.data.json() : {}; } catch { /* leere oder fremde Mitteilung */ }
  // iOS verlangt zu jeder Mitteilung eine Anzeige, sonst endet die Anmeldung
  event.waitUntil(self.registration.showNotification(m.title || "MinePower", {
    body: m.body || "", icon: "/icon-192.png", badge: "/badge-96.png", data: { url: m.url || "/" },
    // Gleiches Thema ersetzt die ältere Mitteilung. Ohne renotify geschähe das
    // lautlos: Das Handy bliebe still, als wäre nichts gekommen.
    tag: m.tag || "minepower", renotify: true, timestamp: Date.now(),
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/", self.location.origin);
  if (target.origin !== self.location.origin) return;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (list) => {
      const open = list.find((c) => new URL(c.url).origin === target.origin);
      if (!open) return self.clients.openWindow(target.href);
      await open.focus();
      return open.navigate ? open.navigate(target.href).catch(() => undefined) : undefined;
    }),
  );
});
