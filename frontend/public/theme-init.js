// Farbschema vor dem ersten Bild setzen (verhindert helles Aufblitzen im
// Dunkelmodus). Eigene Datei statt Inline-Skript: Die Content-Security-Policy
// erlaubt nur Skripte vom eigenen Ursprung.
(function () {
  try {
    var m = localStorage.getItem("mp_theme") || localStorage.getItem("sc_theme") || "system";
    var dark = m === "dark" || (m === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.querySelector('meta[name="theme-color"]').content = dark ? "#0b1019" : "#f3f5f8";
  } catch (e) { /* Speicher gesperrt: Standard hell */ }
})();
// Geräteart vor dem ersten Bild (gleiche Regeln wie src/lib/device.ts).
(function () {
  var mq = function (q) { return matchMedia(q).matches; };
  var ua = navigator.userAgent;
  var touch = /iPhone|iPad|iPod|Android/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) || mq("(pointer: coarse)");
  var phone = mq("(max-width: 640px), (max-width: 1023px) and (max-height: 540px) and (orientation: landscape)");
  document.documentElement.dataset.layout = phone ? "phone" : mq("(min-width: 1024px)") && !touch ? "desktop" : "tablet";
})();
