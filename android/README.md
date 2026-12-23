# MinePower für Android

Schlanke Kotlin-App: Sie zeigt die Oberfläche des eigenen Servers in einer
WebView. Damit sieht sie immer aus wie die Weboberfläche und aktualisiert sich
mit dem Server. Ab Android 8 (API 26), Deutsch und Englisch.

- **Verbinden:** Adresse eingeben (`192.168.1.5`, `minepower.local:8080`,
  `https://…`); geprüft wird `/api/system/health`. Ohne Port: 8080, 80, 8000,
  dann HTTPS. HTTP nur im Heimnetz. Selbst signierte Zertifikate bestätigt man
  einmal per SHA-256-Fingerabdruck. Unterpfade gehen nicht (die Oberfläche ruft
  ihre API unter `/api` auf).
- **Server ändern:** App-Symbol lange drücken, oder auf der Fehlerseite. Die
  Weboberfläche kann es auch auslösen:
  `window.MinePowerApp?.postMessage('{"type":"server"}')`.
- **`assets/bridge.js`** läuft vor der Seite, nur auf dem eingestellten Server:
  setzt `--safe-*`, meldet Hell/Dunkel für die Statusleiste, übergibt
  Downloads, schließt offene Blätter per Zurück-Taste.
- Andere Adressen öffnen im Browser. Nur per Skript geöffnete Fenster
  (Anmeldung beim Gerätehersteller) bleiben in der App.

## Bauen

JDK 21 und Android SDK (Platform 36, Build-Tools 36.0.0), `ANDROID_HOME` setzen:

```bash
cd android && ./gradlew testDebugUnitTest lintRelease assembleRelease
```

Ohne Signierdaten entsteht eine unsignierte APK. Zum Signieren zeigt
`MINEPOWER_KEYSTORE_PROPERTIES` auf eine Datei **außerhalb des Repos** mit
`storeFile`, `storePassword`, `keyAlias`, `keyPassword`. Updates brauchen immer
denselben Schlüssel und einen höheren `versionCode`.

## Tests

- `testDebugUnitTest`: Adressen, Serverprüfung, Dateinamen, Bildschirme in
  Robolectric (Bilder in `app/build/screens`). Eine echte WebView ist nicht dabei.
- `tools/bridge_test.py`: `bridge.js` in Chrome gegen die echte Oberfläche.
