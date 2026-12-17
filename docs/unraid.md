# Installation auf Unraid

Seit 3.6 ist MinePower **ein einziger Container**. Die Datenbank ist eine
Datei (SQLite) im Datenordner, ein eigener Datenbank-Container entfällt.
SQLite ist gemeinfrei („public domain“) und darf ohne Lizenz und ohne
Bedingungen auch kommerziell genutzt werden.

## Das Wichtigste zuerst: zwei Ordner einbinden

| Container-Pfad | Host-Pfad (Vorschlag)                      | Inhalt |
|----------------|---------------------------------------------|--------|
| `/app/data`    | `/mnt/user/appdata/minepower/data`          | Datenbank, Schlüssel für Zugangsdaten, OAuth-Tokens |
| `/app/backups` | `/mnt/user/appdata/minepower/backups` (besser: anderer Datenträger) | automatische Sicherungen |

Fehlt die Einbindung von `/app/data`, liegt alles im Container selbst und ist
beim nächsten **Update (Force Update)** weg: Unraid erstellt den Container
dabei neu. Genau das war bisher der Grund, warum nach Updates Tokens und
Anmeldungen bei Daikin/Viessmann fehlten. MinePower warnt seit 3.6 in der
Diagnose und unter Einstellungen → Sicherung, wenn der Ordner nicht
eingebunden ist.

`/mnt/user/…` ist für SQLite in Ordnung. Wer einen Cache-Pool hat, nimmt
`/mnt/cache/appdata/minepower/data` (schneller, kein FUSE).

## Weg A – Docker-Template (ohne Compose)

Docker → **Add Container**:

- **Repository:** `marwinrentz1/minepower:latest`
- **Network Type:** `bridge` (oder `br0` mit eigener IP, siehe Gerätesuche)
- **Port:** Container `8000` → Host `8080`
- **Path:** `/app/data` → `/mnt/user/appdata/minepower/data`
- **Path:** `/app/backups` → `/mnt/user/appdata/minepower/backups`
- **Variable** (optional): `PUID` = `99`, `PGID` = `100` (Unraid-Standard)

Anwenden, `http://<unraid-ip>:8080` öffnen, Admin-Konto anlegen.

## Weg B – Compose Manager

```yaml
services:
  app:
    image: marwinrentz1/minepower:latest
    restart: unless-stopped
    stop_grace_period: 30s
    ports:
      - "8080:8000"      # Web-GUI-Port bei Bedarf anpassen
      # - "8887:8887"    # nur für OCPP-Wallboxen
    environment:
      PUID: "99"
      PGID: "100"
    volumes:
      - /mnt/user/appdata/minepower/data:/app/data
      - /mnt/user/appdata/minepower/backups:/app/backups
```

## Umzug auf 3.6 (von 3.5 oder älter mit db-Container)

MinePower übernimmt alles selbst – Konten, Geräte, Einstellungen,
Ladevorgänge, Ereignisse, Stunden- und Rohmesswerte:

1. Im bisherigen Aufbau nur das App-Image auf 3.6 aktualisieren. Der alte
   `db`-Container und die Variable `DATABASE_URL` bleiben **beim ersten
   Start** noch stehen.
2. Sicherstellen, dass `/app/data` eingebunden ist (siehe oben). Sonst landet
   die neue Datenbank im Container.
3. Starten. Im Log steht „Umzug von PostgreSQL nach SQLite: …“. Die
   Konfiguration ist nach Sekunden da, der Verlauf folgt im Hintergrund;
   den Stand zeigt Einstellungen → Sicherung.
4. Wenn im Log „Umzug nach SQLite abgeschlossen“ steht: `DATABASE_URL`
   entfernen, den `db`-Container stoppen und löschen. Sein Datenordner
   (`appdata/minepower/db`) kann als Rückfall noch eine Weile liegen bleiben.

Der Umzug liest die alte Datenbank nur, er verändert sie nicht. Zurück zu
3.5 geht mit dem alten Image und unverändertem db-Container.

Wer bei PostgreSQL bleiben will: `KEEP_POSTGRES=true` setzen. Dann arbeitet
MinePower wie bisher auf PostgreSQL (mit TimescaleDB, wenn vorhanden).

## Nach einem Ausfall

- **Stromausfall:** SQLite schreibt jede Änderung erst ins Protokoll (WAL) und
  bestätigt sie erst, wenn sie auf der Platte ist (`synchronous=FULL`). Nach
  dem Neustart ist der letzte bestätigte Stand da.
- **Datenordner verloren oder leer:** Beim Start spielt MinePower die letzte
  Sicherung automatisch ein (samt verschlüsselter Zugangsdaten und
  OAuth-Tokens) und meldet das unter Einstellungen → Sicherung. Dort lässt
  sich auch eine ältere wählen.
- **Keine automatische Wiederherstellung möglich:** Die Startseite zeigt alle
  gefundenen Sicherungen zur Auswahl, bevor ein neues Konto angelegt wird.
- Sicherungen liegen in `/app/backups` und als Kopie in
  `/app/data/backups`. Fällt einer der beiden Ordner aus, findet MinePower
  sie im anderen.
- Der Schlüssel für Zugangsdaten (`secret.key`) liegt ebenfalls in beiden
  Ordnern. Wer ganz sicher gehen will, setzt `MINEPOWER_SECRET_KEY` im
  Template, dann hängt nichts mehr an einer Datei.

## Gerätesuche

Einstellungen → Geräte → **Im Netz suchen** findet Shelly, Fronius, go-e,
Daikin (WLAN-Adapter), my-PV, Tasmota, Home Assistant und Geräte mit
Modbus TCP (Wechselrichter, Speicher, Wallboxen) im eigenen Netz.

- Im Netzwerk `bridge` fragt MinePower das Netz ab, aus dem die Oberfläche
  geöffnet wird (z. B. 192.168.1.0/24). Das reicht meistens.
- Geräte, die sich nur per **mDNS** melden (Homey, manche Shelly), sieht
  MinePower nur mit Network Type `host` oder `br0` (eigene IP im Heimnetz).

## Hinweise

- **Autostart:** `restart: unless-stopped` bzw. Autostart im Docker-Tab.
- **Update:** Docker-Tab → Force Update (bzw. `docker compose pull` und
  `up -d`). Bei einer Zeitüberschreitung vorher
  `docker pull marwinrentz1/minepower:latest`.
- **Logs:** Docker-Tab → Logs.
- **Tesla BLE-Proxy:** läuft weiterhin extern (z. B. auf einem Pi am
  Stellplatz); in der App nur die Proxy-URL eintragen.
