// Läuft vor jedem Seitenskript, nur auf dem eingestellten Server.
// Ergänzt, was eine WebView nicht selbst kann: Ränder, Farbschema melden,
// Dateien speichern, Blatt per Zurück-Taste schließen.
(function () {
  "use strict";
  var app = window.MinePowerApp;
  if (!app || window.top !== window || window.__minepower) return;
  var send = function (msg) { app.postMessage(JSON.stringify(msg)); };

  // Ränder: überschreibt die env()-Werte aus theme.css
  var insets = null;
  var applyInsets = function () {
    var el = document.documentElement;
    if (!el || !insets) return;
    ["top", "right", "bottom", "left"].forEach(function (side, i) {
      el.style.setProperty("--safe-" + side, insets[i] + "px");
    });
  };

  // Farbschema der Oberfläche (dort frei wählbar) für die Statusleiste
  var lastTheme = "";
  var reportTheme = function () {
    var el = document.documentElement;
    var theme = el && el.dataset.theme;
    if (theme && theme !== lastTheme) { lastTheme = theme; send({ type: "theme", dark: theme === "dark" }); }
  };
  var start = function () {
    applyInsets();
    reportTheme();
    new MutationObserver(reportTheme).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  };
  if (document.documentElement) start();
  else {
    var wait = new MutationObserver(function () {
      if (document.documentElement) { wait.disconnect(); start(); }
    });
    wait.observe(document, { childList: true });
  }

  // Downloads: Die Oberfläche erzeugt Blobs und klickt einen Link mit
  // download-Attribut. In Stücken übergeben, das nächste erst nach Quittung.
  var CHUNK = 384 * 1024;
  var blobs = new Map();
  var create = URL.createObjectURL;
  var revoke = URL.revokeObjectURL;
  URL.createObjectURL = function (obj) {
    var url = create.call(URL, obj);
    if (obj instanceof Blob) blobs.set(url, obj);
    return url;
  };
  URL.revokeObjectURL = function (url) { blobs.delete(url); revoke.call(URL, url); };

  var queue = [];
  var current = null;
  var next = function () {
    if (current || !queue.length) return;
    current = queue.shift();
    send({ type: "file", name: current.name, mime: current.blob.type });
  };
  var chunk = function () {
    var job = current;
    if (!job) return;
    if (job.pos >= job.blob.size) { current = null; send({ type: "file-end" }); next(); return; }
    var reader = new FileReader();
    reader.onload = function () {
      job.pos += CHUNK;
      send({ type: "file-data", data: String(reader.result).split(",")[1] || "" });
    };
    reader.onerror = function () { current = null; send({ type: "file-abort" }); next(); };
    reader.readAsDataURL(job.blob.slice(job.pos, job.pos + CHUNK));
  };
  app.onmessage = function (e) {
    if (e.data === "next") chunk();
    else if (e.data === "abort") { current = null; next(); }
  };
  var click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    var blob = this.hasAttribute("download") && blobs.get(this.href);
    if (!blob) return click.call(this);
    queue.push({ name: this.download, blob: blob, pos: 0 });
    next();
  };

  window.__minepower = {
    insets: function (t, r, b, l) { insets = [t, r, b, l]; applyInsets(); },
    // true: ein offenes Blatt wurde geschlossen
    back: function () {
      if (!document.querySelector(".msheet-root:not(.idle):not(.closing)")) return false;
      window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      return true;
    }
  };
})();
