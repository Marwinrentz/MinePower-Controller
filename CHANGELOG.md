# Changelog

Format: eine Version je Abschnitt, Einträge gruppiert in Neu, Geändert und
Behoben, ein Eintrag je Zeile. Die App zeigt diese Datei unter „Changelog“
und nach einem Update als Hinweisfenster.

## 3.8.0 (unveröffentlicht)

### Neu
- Wand-Ansicht: Fokus-Modus, aus etwa 5 m lesbar. Er zeigt Sonne, Haus und Netz mit dicken Leitungen und großen Zahlen, darunter Batterie, Auto und Wärme als Füllstände. Umschalten per Schalter, Tipp aufs Haus oder Wischen, das Gerät merkt sich die Wahl

### Behoben
- Übersicht am Handy: Beim Zurückscrollen hing das Haus kurz und saß erst am Anschlag richtig. Haus und Werte kommen jetzt gemeinsam zurück. Auf iPhones vor iOS 26.4 bleibt das Haus stehen, und die Karten schieben sich darüber

## 3.7.10 (2026-12-23)

### Geändert
- Übersicht und Wand-Ansicht haben ihren Himmel wieder, nachts mit Mond und Sternen in beiden Designs. Beim Scrollen bleibt er stehen und verschwindet mit dem Haus hinter den Karten

### Behoben
- iPhone-App im hellen Design: Der blaue Streifen hinter Uhr und Akku ist weg

## 3.7.9 (2026-12-23)

### Geändert
- Übersicht: kein Himmel und kein blauer Schimmer mehr. Der Hintergrund ist schlicht hell oder dunkel, auch in der Wand-Ansicht. Mond und Sterne gibt es nur noch im dunklen Design
- Beim Scrollen zieht das Haus langsamer als die Karten und verschwindet hinter ihnen, ohne Skript. Browser ohne diese Technik (iOS vor 26) lassen das Haus stehen, die Karten schieben sich darüber
- Statistik am Handy: Kennzahlen in zwei Spalten, kürzere Knöpfe, Ladevorgänge ohne seitliches Scrollen
- Legende der Diagramme steht darunter und bricht um. Antippen blendet eine Linie aus
- Push-Mitteilungen kommen in der Sprache des Geräts
- In der Android-App steht unter „Mehr“ der Knopf „Server ändern“

### Behoben
- Diagramme am Handy: Bei mehreren Geräten lag die Legende auf den Uhrzeiten
- Hilfetexte am Handy waren am Rand abgeschnitten und stehen jetzt über der Leiste unten
- Englisch: rund 400 fehlende Texte ergänzt, auch Diagramme, Gerätefelder, Anleitungen, Diagnose und Fehlermeldungen des Servers
- Push: Meldete der Push-Dienst ein Gerät einmal fälschlich als unbekannt, kam dort nie wieder etwas an. Der Server prüft jetzt nach, und die App holt sich bei Bedarf selbst eine neue Anmeldung
- Push: Eine zweite Mitteilung zum selben Thema kam lautlos an
- Push: Das Anmelden zeigt an, dass es läuft, und nennt bei Fehlern die Ursache

## 3.7.8 (2026-12-23)

### Neu
- Push-Mitteilungen auf Handy, Tablet und Browser: Strom wird günstig, Ladung beendet, Batterie voll, Sonnenstrom übrig, Störungen. Je Gerät einzeln wählbar, auf Wunsch nachts still. Unter Einstellungen → Darstellung & Push. Braucht HTTPS, am iPhone die App vom Home-Bildschirm
- Tablet-Ansicht: aufgebaut wie die Handy-App, nur breiter, mit Tarif und Statistik in der Leiste unten. Das Gerät wird automatisch erkannt, auch ein iPad im Querformat

### Geändert
- Übersicht hat auf Handy, Tablet und Desktop denselben Aufbau
- Alle Knöpfe sind gleich hoch und sehen gleich aus, Betriebsarten überall mit Symbol und kurzem Text
- Viele Texte gekürzt, doppelte Angaben entfernt
- Wärme und Auto zeigen bei mehreren Geräten oben eine Auswahl und darunter nur das gewählte Gerät
- Einstellungen: am Tablet und Desktop bleibt die Liste links stehen
- Der Bereich „Benachrichtigungen“ ist weg. Schon eingerichtete Kanäle (ntfy, Telegram, E-Mail, Webhook) senden weiter

### Behoben
- Ruckeln beim Scrollen: Die Seite scrollt ohne Skript, neue Messwerte und Animationen warten, bis der Finger ruht
- Menü und Seitenwechsel sind schneller. Beim Start wird nur noch ein Drittel des Codes geladen, die Diagramme folgen im Leerlauf

## 3.7.7 (2026-12-23)

### Geändert
- Nachthimmel im hellen Design als Dämmerung, die bis zum Schalter Haus/Energiefluss ganz in den Seitenhintergrund ausläuft. Schalter und Karten stehen damit auf ruhigem Grund
- Dunkles Design überarbeitet: abgestufte Flächen, ruhigere Ränder und Auswahlknöpfe in einer Farbe, auf Handy und Desktop gleich
- Auf keiner Gerätekachel der Übersicht steht mehr „Automatik“. Auch das Auto zeigt seine echten Betriebsarten
- „Mehr“-Menü aufgeräumt: gleiche Abstände, Texte im Schnellzugriff kleben nicht mehr am Rand

### Behoben
- Stromfluss braucht deutlich weniger Rechenzeit: Es wird nur noch gemalt, was sich bewegt, statt in jedem Bild die ganze Szene
- „Mehr“-Menü ist beim Antippen schon aufgebaut und gleitet nur noch herein

## 3.7.6 (2026-12-23)

### Neu
- Nachts steht hinter dem Haus ein dunkler Himmel mit Mond und Sternen, der weich in das helle oder dunkle Design übergeht. Auch in der Wand-Ansicht

### Geändert
- Warmwasser, Wärmepumpe und Klima zeigen auf der Übersicht ihre echten Betriebsarten (Nur Sonne, Sonne + günstig, Zeitplan, Aus) und darunter den Boost, statt „Automatik“

### Behoben
- iPhone: keine weiße Leiste mehr oben, die App läuft bis unter Uhr und Akku. Dafür das App-Symbol einmal löschen und neu zum Home-Bildschirm hinzufügen
- „Mehr“-Menü und Wechsel zwischen den Seiten laufen flüssiger: Diagramme entstehen erst, wenn sie in Sichtweite kommen, und die Animationen dahinter pausieren, solange das Menü offen ist

## 3.7.5 (2026-12-22)

### Neu
- Handy-Übersicht neu aufgebaut: ganz oben das Haus mit allen eingerichteten Geräten als 3D-Szene, Stromfluss live darin, Wechsel zwischen Tag und Nacht. Darunter der Ansichtsschalter, die Aussage mit Begründung und je Gerät eine Karte mit Zustand, Leistung, Füllstand, Ziel und Bedienung
- Handy-Übersicht: Wechsel zwischen Haus und Energiefluss per Schalter, Tipp aufs Haus oder Wischen. Beim Scrollen bleibt das Haus hinter den Gerätekarten zurück und blendet weich aus, oben erscheint eine schmale Leiste mit den Live-Werten
- Warmwasser, Wärmepumpe, Klima und Batterie lassen sich auf der Übersicht steuern wie das Auto: Automatik, Boost, Aus bzw. Automatik, Laden, Halten. „Automatik“ stellt die Betriebsart von vor dem Ausschalten wieder her
- Wand-Ansicht komplett neu: Aussage und Uhrzeit, Hausszene, Geräteliste, Netz-Waage und Tageswerte, passend für jede Bildschirmgröße

### Geändert
- Alle 3D-Modelle überarbeitet, das Auto und die Garage neu modelliert
- Stromfluss als weicher Lichtimpuls statt laufender Punkte
- Neue, einheitliche Symbole in der ganzen App (Handy und Desktop), gefüllt für den gewählten Bereich
- Farben für Auto und Klima im dunklen Design weniger grell

### Behoben
- Boost von Hand läuft jetzt auch, wenn die Steuerung des Warmwassers auf „Aus“ steht. Danach bleibt das Gerät wieder aus; Ausschalten beendet einen laufenden Boost weiterhin

## 3.7.1 (2026-12-17)

### Geändert
- Batterie-Seite im selben Aufbau wie Warmwasser: Bild links, große %-Anzeige mit Reserve-Markierung rechts
- Energiefluss: Akku, Warmwasser, Wärmepumpe und Klima zeigen dieselben Modelle wie die Detailseiten
- Energiefluss: Auto etwas größer auf der Platte
- Solarmodule (Übersicht und Hausdach) mit schmalem, hellem Rahmen und gleich großen Zellen mit gleichmäßigen Fugen
- Tarif-Seite im selben Aufbau wie Warmwasser: Strommast links, aktueller Preis groß mit Leiste und Grenz-Markierung rechts
- Handy: keine MinePower-Kopfzeile mehr oben
- Handy: Daumenleiste (Boost, Sofort laden, Auto aus) schwebt nicht mehr über der Übersicht, sondern steht oben im Blatt „Mehr“

## 3.7.0 (2026-12-17)

### Neu
- Große Temperaturanzeige bei Warmwasser, Wärmepumpe und Klima wie der Ladestand beim Auto: große Zahl, Leiste mit Ziel-Markierung, von weitem lesbar
- Einstellungen am Handy als übersichtliche Liste in Gruppen (Energie & Geräte, App, Zugang & System) mit Symbol und Kurzbeschreibung, ein Bereich öffnet sich mit Zurück-Knopf
- Bilder in der Übersicht in Blender gerendert, im bisherigen Design, mit Licht und Schatten

### Geändert
- Gerätebilder einheitlich: jedes Gerät steht auf der blau-grünen Platte, das Auto in einer offenen Garage mit Wallbox an der Wand
- Neues Auto: flaches, rundes E-Auto ohne Markenbezug, Reifen stehen auf dem Boden, Spiegel, Lichter, Ladeklappe und Ladestecker sitzen am Blech, Ladestand als Leiste auf dem Dach
- Wärmepumpe ohne Pufferspeicher, nur das Außengerät mit Lüfter, Anzeige und Vor-/Rücklauf
- Klimaanlage über einem Sofa an der Wand
- Speicher mit einer einzigen Ladestands-Leiste statt vier Modulen
- Live-Effekte liegen im Modell: Wasser, Bläschen und Heizstab im Sichtfenster des Speichers, Lüfterrad hinter dem Gitter und die Ladestands-Leisten sind im Bild ausgespart und werden darunter gezeichnet, Strom und Strömung folgen genau den gerenderten Kabeln und Rohren
- Render-Maße stehen in einer gemeinsamen Datei (frontend/src/assets/scenes/layout.json) für Blender und App

### Behoben
- Auswahlknöpfe mit Zusatztext (z. B. „10 s empfohlen“) brechen auf schmalen Handys nicht mehr mitten in der Zahl um

## 3.6.0 (2026-12-17)

### Neu
- Eingebaute Datenbank: MinePower speichert alles in einer SQLite-Datei unter /app/data, ein eigener Datenbank-Container ist nicht mehr nötig
- SQLite ist gemeinfrei und darf ohne Lizenz und ohne Bedingungen auch kommerziell genutzt werden, TimescaleDB mit seiner eigenen Lizenz entfällt
- Umzug von PostgreSQL/TimescaleDB läuft beim ersten Start von selbst: Konfiguration sofort, Verlauf im Hintergrund, die alte Datenbank wird nur gelesen
- Stundenwerte rechnet MinePower selbst und behält sie unbegrenzt, Rohwerte weiter 90 Tage
- Sicherungen nach Datenverlust wählbar: Ist die Anlage leer, zeigt die Startseite alle gefundenen Sicherungen mit Datum und Geräten zum Einspielen
- Gerätesuche unter Einstellungen → Geräte: findet Shelly, Fronius, go-e, Daikin, my-PV, Tasmota, Home Assistant und Modbus-Geräte im Heimnetz und legt sie mit Adresse vorbelegt an
- mDNS-Suche für Geräte, die sich selbst ankündigen (mit Docker-Netz host oder br0)
- Gerätebilder neu, in Blender gerendert (weiches Licht, echte Schatten, eigene Modelle ohne fremde Lizenzen): Auto mit Wallbox, Warmwasserspeicher, Wärmepumpe mit Pufferspeicher, Klimaanlage im Raum und Batteriespeicher
- Zustand direkt im Bild: Ladestand als Leuchtleiste am Auto und auf der Wallbox, Strom läuft beim Laden durchs Kabel; Sichtfenster im Speicher mit Füllhöhe und Farbe nach Temperatur, glühendem Heizstab und Bläschen beim Heizen; Ventilator dreht und Vor-/Rücklauf strömen bei der Wärmepumpe; warme oder kalte Luft und Thermometer bei der Klimaanlage; Module füllen sich beim Speicher
- Tab-Leiste am Handy als schwebende Glas-Pille wie in iOS: Markierung gleitet zum Ziel, mit dem Finger über die Leiste wischen wechselt die Seite, „Mehr" als runder Knopf daneben

### Geändert
- Sicherungen enthalten jetzt auch OAuth-Tokens (z. B. Daikin Onecta), persönliche Einstellungen der Konten und einen Fingerabdruck des Schlüssels, Zugangsdaten nur verschlüsselt
- Jede Sicherung liegt zusätzlich als Kopie im Datenordner, fehlt einer der beiden Ordner, findet MinePower sie im anderen
- Nach einer automatischen Wiederherstellung steht unter Einstellungen → Sicherung, aus welcher Sicherung sie kam
- Compose und Unraid-Anleitung auf einen Container mit zwei Ordnern umgestellt
- Ruhigere Gestaltung: leichtere Schriftstärken, gleich breite Ziffern, einheitliche Abstände, keine Farbwolken und kein pulsierender Status-Punkt
- Kürzere, klarere Texte, z. B. „Sonne“ statt Symbol und „MinePower einrichten“ statt „Willkommen bei MinePower“

### Behoben
- Nach einem Absturz oder Stromausfall gehen keine bestätigten Daten mehr verloren: jede Änderung ist per fsync auf der Platte, bevor sie gilt
- Nach einer Wiederherstellung fehlten OAuth-Anmeldungen, weil das eingetragene Token längst verbraucht war
- Fehlt die Einbindung von /app/data, warnen Diagnose und Sicherungsseite jetzt, statt dass beim nächsten Update still alles verloren geht
- Ist nur /app/backups eingebunden (Unraid-Vorlage bis 3.5), legt MinePower Datenbank, Schlüssel und Tokens in /app/backups/data ab, damit ein Update nichts löscht
- Eine leere Datenbank verdrängt keine guten Sicherungen mehr: Ohne Geräte entsteht keine planmäßige Sicherung, die fünf neuesten Sicherungen mit Geräten werden nie aufgeräumt, und die automatische Wiederherstellung nimmt die neueste mit Geräten

## 3.5.5 (2026-11-26)

### Behoben
- Klimaanlagen bekommen keine Warmwasser-Temperaturen mehr: Statt 60 °C Ziel und 65 °C Boost regeln sie immer selbst, MinePower gibt nur bei Überschuss frei und die Freigabe von Hand endet nach Zeit
- Neue Klimaanlagen und Wärmepumpen werden ohne Speicher-Vorgaben (60/65 °C) angelegt
- Daikin (lokal), Daikin Onecta (Klima/Raum) und Homey (Art Klimaanlage): Solltemperatur bei Überschuss nur noch 16–30 °C, alte Werte wie 55 °C werden auf die Vorgabe zurückgesetzt
- Daikin Onecta Warmwasser: Solltemperatur 30–65 °C, die Formular-Vorgabe 23 °C wird nicht mehr als Warmwasser-Soll verwendet

## 3.5.4 (2026-11-25)

### Behoben
- Viessmann: Anlagensuche nutzt /iot/v2/equipment/installations, weil Viessmann /iot/v1 abgeschaltet hat (HTTP 410 GONE)

## 3.5.3 (2026-11-25)

### Behoben
- Viessmann: Anmeldung und API auf die neuen Adressen iam./api.viessmann-climatesolutions.com umgestellt, weil es die alten viessmann.com-Adressen nicht mehr gibt
- „Mit Viessmann verbinden“ zeigt nicht mehr „Seite nicht erreichbar“

## 3.5.2 (2026-11-25)

### Neu
- Geräteauswahl per Liste: Nach „Verbindung testen“ zeigt das Formular alle Geräte des Kontos (z. B. alle Daikin-Klimageräte mit Raumnamen) zum Antippen statt einer ID zum Abtippen
- Mehrere Geräte auf einmal: Jedes angetippte Gerät wird beim Speichern ein eigener Eintrag mit Raumnamen und einzeln gesteuert; schon angelegte Geräte sind ausgegraut

## 3.5.1 (2026-11-25)

### Geändert
- Daikin Onecta zeigt Geräte mit dem Raumnamen aus der Onecta-App, z. B. „Daikin Wohnzimmer (dx4)“
- Neuer Live-Wert „Geräte im Konto“ mit Anzahl und Namen aller Daikin-Geräte; „Verbindung testen“ nennt Anzahl, Namen und IDs

## 3.5.0 (2026-11-25)

### Neu
- Treiber Daikin Onecta (Cloud): Klimaanlagen mit neuerem WLAN-Adapter (BRP069C) und Daikin Altherma (Raumheizung oder Warmwasserspeicher): bei Überschuss einschalten, Sollwert verstellen oder Powerful/Warmwasser-Boost
- Knopf „Mit Viessmann verbinden“ und „Mit Daikin verbinden“ im Geräteformular: Anmeldung beim Hersteller im Browser, MinePower trägt das Token selbst ein, kein Skript mehr nötig
- Schritt-für-Schritt-Anleitung im Geräteformular für alle Geräte mit Token, Passwort oder API-Schlüssel (Home Assistant, Homey, MQTT, Tasmota, Easee, Zaptec, Wattpilot, SMA, OCPP, Tesla, Viessmann, Daikin …), mit Links zur passenden Seite
- Homey Pro: Geräte-ID leer lassen und „Verbindung testen“, MinePower listet dann alle Homey-Geräte mit ID

### Geändert
- Daikin Onecta erlaubt nur 200 Anfragen am Tag: mehrere Geräte am selben Konto teilen sich Anmeldung und Abfrage, Befehle nur bei Änderung, Pause bei erschöpftem Kontingent
- Rotierende Refresh-Tokens (Daikin) werden verschlüsselt im Datenverzeichnis gemerkt und überstehen Neustarts

## 3.4.0 (2026-11-25)

### Neu
- Wärmepumpen und Klimaanlagen: Überschuss geht auch in Wärme; MinePower gibt das Gerät frei, die Temperatur regelt es selbst
- Treiber Viessmann-Wärmepumpe (ViCare-API): Warmwasser-Einmalladung oder höhere Warmwasser-Solltemperatur bei Überschuss
- Treiber Homey Pro: beliebiges Homey-Gerät bei Überschuss einschalten oder Solltemperatur verschieben
- Treiber Daikin-Klimaanlage (lokaler WLAN-Adapter, Airbase): bei Überschuss heizen oder kühlen
- Verdichterschutz: Mindestlaufzeit und Mindestpause je Gerät (Vorgabe 10 / 5 min für Wärmepumpe und Klima)
- Hilfsskript backend/tools/vicare_token.py für das Viessmann-Refresh-Token
- Simulation: Wärmepumpe mit SG-Ready-Freigabe und Pufferspeicher, im Demo-Modus zwischen Auto und Heizstab
- Energiefluss: jedes Auto und jedes Wärmegerät mit eigenem Bild und eigener Leitung (bis vier, darüber „+n weitere“); neue Bilder für Wärmepumpe und Klimaanlage
- Übersicht: Verlauf mit eigener Linie je Auto und Wärmegerät
- Wand-Ansicht: ein Balken je Auto und Wärmegerät

### Geändert
- Seite Warmwasser heißt Wärme und zeigt alle Wärmegeräte gleichzeitig: Kacheln oben, darunter die Details jedes Geräts, sortiert nach Reihenfolge
- Seite Auto zeigt alle Autos gleichzeitig statt Umschalter
- Mehrere Wärmegeräte laufen gleichzeitig nach der Reihenfolge (Platz 1 zuerst, der Rest an die nächsten)
- „Warum?“ nennt jedes Gerät einzeln, bei mehreren mit Namen
- SG-Ready-Wärmepumpen gelten als selbstregelnd mit Verdichterschutz
- Ein-/Aus-Geräte (Relais, SG-Ready) werden nie mehr als modulierend geregelt, auch wenn das gespeichert war

### Behoben
- Wärmepumpe im eigenen Normalbetrieb wurde als „folgt der Regelung nicht“ gemeldet
- Statistik: Kennzahlen, Ladevorgänge und Diagrammachsen auf Deutsch mit Dezimalkomma und Tausenderpunkt (vorher z. B. "7,000" und "38.4 kWh")
- Diagramme: Monats- und Wochentagsnamen auf Deutsch ("Okt" statt "Oct"), Tagesachse als "09.10."
- Wand-Ansicht: Strompreis mit Dezimalkomma
- Simulation: Warmwasser heizte etwa 1000-mal zu schnell (nach Boost in Sekunden über 75 °C bis 100 °C); jetzt rund 14 K pro Stunde bei 3 kW
- Simulation: Standverlust des Warmwasserspeichers 3,6 K pro Tag statt pro Stunde

## 3.3.1 (2026-11-18)

### Geändert
- Energiefluss neu gezeichnet: isometrische Bilder auf Kacheln (Sonne, Netz, Speicher, Haus, Auto, Warmwasser) statt Symbolkästen
- Energiefluss: Leitungen werden mit der Leistung dicker und schneller, Pfeile zeigen die Richtung, inaktive Leitungen sind nur gepunktet
- Energiefluss: Füllstand von Speicher und Auto sowie Wassertemperatur als Plakette; Speicher-Füllstand und Thermometer auch im Bild

## 3.3.0 (2026-11-18)

### Neu
- Einstellungen: Tab Sicherung mit täglicher Datensicherung und Wiederherstellen
- Diagnose: Antwortzeit und Fehlerzähler je Gerät, Verbindungstest, Protokoll der Anwendung mit Filter
- Diagnose-Export als ZIP, anonymisiert (keine Zugangsdaten, Adressen und Namen ersetzt)
- Plausibilitätsprüfung: Energiebilanz, Einspeisung ohne Erzeugung, PV nachts
- Verlauf als CSV; Strompreis, Einspeisevergütung und CO2 einstellbar
- Benachrichtigungen: Testnachricht je Kanal, Webhook als Kanal
- Eigenes Passwort ändern (Einstellungen, Konto)
- Webapp startet schneller und zeigt bei Serverausfall die Oberfläche statt einer Fehlerseite (bei HTTPS)
- TRUSTED_PROXIES: Login-Sperre sieht hinter einem Reverse-Proxy die echte Adresse

### Geändert
- Beim Beenden kommen erst Speicher, Wallbox und Heizstab in einen sicheren Zustand, dann werden die Messwerte geschrieben
- Wallbox (außer bei Sofort laden) und Heizstab werden beim Beenden ausgeschaltet, wenn MinePower sie eingeschaltet hat
- Messwerte gehen bei einem Datenbankausfall in eine Spool-Datei und werden danach ohne Lücke nachgeschrieben
- Datenbankschema wird beim Start automatisch angehoben, vorher Rohsicherung der Konfiguration
- Anwendung läuft im Container ohne root, Dateisystem nur lesbar
- CORS und API-Dokumentation nur noch auf Wunsch (CORS_ORIGINS, API_DOCS)
- Gespeicherte Gerätepasswörter gehen nie an eine geänderte Adresse; nach Änderung der Adresse Passwort neu eingeben
- Nach einer Wiederherstellung muss sich jeder neu anmelden
- Bibliotheken aktualisiert (keine bekannten Sicherheitslücken mehr), Diagramme sehen aus wie bisher

### Behoben
- Anmelde-Token stand in der Adresse der Live-Verbindung und damit im Zugriffsprotokoll
- Tokens von vor einem Passwortwechsel blieben gültig; offene Live-Verbindungen enden jetzt bei Passwortwechsel, Sperre und Löschen
- Nach einem Stromausfall konnte eine leere Schlüsseldatei den Start dauerhaft verhindern
- Hängende Datenbank hielt den Regeltakt an, die Wallbox lud so lange mit dem letzten Strom weiter
- Hängender Zähler: Regelung lief bis zu 18 s mit einem alten Messwert, jetzt Sicherheits-Stopp nach 12 s
- Hängende Geräte bremsten den Regeltakt um je 5 Sekunden
- Großer Rückstand an Messwerten wurde nach einem Abbruch nie fertig nachgeschrieben
- Weiterleitungen und DNS-Namen konnten den Schutz vor Metadatendiensten umgehen
- Zugangsdaten in Fehlermeldungen mit Traceback standen im Klartext im Protokoll
- Ladevorgang überlebt Neustart und Geräteänderung
- Jahresauswertung zählt eingespielte Stundenwerte, Bezug und Einspeisung stimmen
- Treiber nach Herstellerdoku korrigiert: Sungrow, my-PV, go-e, Fronius, Huawei, SMA, Tesla BLE, OCPP
- Hardy Barth Salia zeigte die 10-fache Ladeleistung
- Wallboxen mit kurzem Watchdog-Timeout (KEBA, Webasto, Vestel, Heidelberg, Amperfied, EM2GO, Pulsares, OBO) fielen auf ihren Sicherheitsstrom zurück; das Lebenszeichen richtet sich jetzt nach dem Timeout im Gerät
- Mennekes Amtron 4You/4Business: Verbindung brach in jedem Takt ab (Ladestand-Register)
- Bender: ungültige Zählerwerte nach einem Neustart der Box wurden als Leistung angezeigt
- KEBA P40: Freigabe wurde falsch erkannt; P40 mit Produktcode 0 lässt sich als P40 einstellen
- Alfen meldete ohne Fahrzeug einen Fehler
- Mennekes Amtron Compact bleibt nicht mehr im Fallback-Zustand hängen
- ABL eMH1: Freischalten nach dem Aufwachen ging manchmal verloren

## 3.2.0 (2026-10-21)

### Neu
- Tarif: Automatische Grenze. Die Preisgrenze liegt immer auf dem tiefsten Preis der nächsten 24 Stunden, Auto, Warmwasser und Netzladen laden genau dann
- Automatische Grenze einstellbar: Mindestdauer des günstigen Fensters (Standard 2 Stunden) und Toleranz
- Tarif-Seite zeigt die wirksame Grenze, den Tiefstpreis und wie lange es günstig ist
- iOS-App für iPhone und iPad (Quellcode im Ordner ios)

### Geändert
- Fehlen Preise für die nächsten 6 Stunden, gilt weiter die feste Grenze

### Behoben
- Tarif-Einstellungen (Anbieter, Grenze, Automatik) wirkten erst nach bis zu 30 Minuten; jetzt sofort nach dem Speichern
- KI-Zugangsschlüssel (MCP) gingen verloren, wenn die Datenbank aus der automatischen Sicherung wiederhergestellt wurde; die Sicherung enthält jetzt ihre Prüfsummen (nie den Schlüssel selbst)

## 3.1.1 (2026-10-15)

### Behoben
- Strompreis fehlte nach dem Update: Schlüssel für Zugangsdaten ging ohne Volume für /app/data verloren
- Schlüssel liegt jetzt zusätzlich im Sicherungsordner und überlebt Updates
- Nicht mehr lesbare Zugangsdaten erscheinen leer statt als gesetzt, mit Hinweis im Ereignisprotokoll
- Batterie: Werte in der Übersicht überlappten bei schmaler Breite

## 3.1.0 (2026-10-15)

### Neu
- KI-Assistenten über MCP (Model Context Protocol): Werte lesen, Geräte steuern und einrichten
- MCP-Funktionen: Ladeliste als CSV mit Summen, Zeitfenster, Betriebsarten, Batterie, Einstellungen
- Einstellungen: Tab KI-Assistent mit Zugangsschlüsseln je Anwendung und Rechtestufe
- Anleitungen für Claude, ChatGPT, Grok, Le Chat, Codex, Cursor, VS Code, Windsurf, Gemini CLI, LM Studio, Open WebUI, Continue
- Adresse mit Schlüssel für Konnektoren, die nur eine URL annehmen
- Batterie: Restzeit bis voll bzw. bis zur Reserve

### Geändert
- Batterie: waagerechte Füllstandsanzeige mit Flussrichtung
- Fahrzeug wird schon ab drei Vierteln der Mindestleistung geweckt

### Behoben
- Verschenkter Strom wurde der Batterie zugeschrieben statt dem eigentlichen Grund (z. B. Fahrzeug nicht erreichbar)
- Diagnose meldete bei Geräteprogrammen 'Batterie wird nicht entladen', auch wenn sie mitlief
- Regelung pausieren war auch mit der Rolle 'Nur lesen' möglich
- Unbekannte Betriebsarten wurden ohne Fehlermeldung gespeichert

## 3.0.0 (2026-10-09)

### Neu
- Treiber: HTTP/JSON für Netzzähler, Wechselrichter, Batterie und Schaltaktor
- Treiber: MQTT für Netzzähler, Wechselrichter, Batterie und Schaltaktor
- Treiber: Home Assistant für Netzzähler, Wechselrichter, Batterie, Schaltaktor und Wallbox
- Treiber: Tasmota für SML-Lesekopf und Schaltaktor
- Treiber: Modbus TCP mit Registerprofil für Wechselrichter und Batterie
- Treiber: Victron GX (Modbus TCP)
- Treiber: KEBA KeContact P30 (UDP)
- Treiber: Wärmepumpe über SG-Ready (Shelly, Home Assistant)
- Treiber: Wallbox generisch über HTTP und MQTT
- Treiber: cFos Power Brain, Alfen Eve, Amperfied, Heidelberg Energy Control
- Treiber: Webasto Next, Ampure Unite, Vestel EVC04
- Treiber: Bender CC612/CC613 (Mennekes Amtron, Walther, Ubitricity)
- Treiber: Mennekes Amtron Compact 2.0s
- Treiber: Phoenix Contact CHARX und EV-ETH (Wallbe, ESL Walli)
- Treiber: KEBA P30 x und P40 über Modbus TCP
- Treiber: ABL eMH1, EM2GO, innogy/E.ON eBox, KSE, OBO Bettermann, Peblar, Pulsares
- Treiber: Siemens VersiCharge, SolaX EVC
- Treiber: Hardy Barth eCB1 und Salia, SMA EV Charger, EVSE-WiFi
- Treiber: openWB Pro (HTTP) und openWB 1.9 'Nur Ladepunkt' (MQTT)
- Treiber: Fronius Wattpilot Home/Go
- Treiber: Easee und Zaptec über die offizielle Cloud-API
- Modbus: RS485-Geräte über TCP-Gateway (RTU und ASCII)
- Changelog in der App
- Hinweisfenster nach Updates mit den Änderungen seit dem letzten Besuch
- Einstellung: Phasen des Hausanschlusses
- Einstellung: Batteriekapazität, falls das Gerät sie nicht meldet
- Einrichtung: Hinweis, wenn keine Netzmessung eingerichtet ist
- Seitenleiste: Link zum Projekt auf GitHub
- Changelog: Hinweis zum Melden von Fehlern mit Diagnosebericht
- Gerätekonfiguration: Feldprüfung mit Feldname und Ursache

### Geändert
- Lizenz: MIT
- Zugangsdaten werden verschlüsselt gespeichert
- Zugangsdaten werden in der Oberfläche nur noch maskiert angezeigt
- Export: ohne Zugangsdaten
- Netzzähler: höchstens 1 aktives Gerät
- Batterie: höchstens 1 aktives Gerät; zusätzliche Geräte werden beim Update deaktiviert
- Mehrere Hybrid-Wechselrichter: Batteriewerte werden summiert
- Übersicht: eine Karte je Wallbox und je Warmwassergerät
- Treiberauswahl: Hersteller alphabetisch, generische Treiber am Ende
- Prioritätskette in der Einrichtung: nur Lasten
- Diagnose: Hinweise aus den Treiberdaten statt Herstellernamen im Kern
- Versionsnummer aus einer Datei für Backend, Oberfläche und Image
- Image ohne Tests und Entwicklungswerkzeuge
- Texte der Oberfläche gekürzt
- Beispieladressen auf Dokumentationsbereich 192.0.2.x umgestellt
- Browser-Speicher: Schlüssel umbenannt, Anmeldung bleibt erhalten

### Behoben
- Einrichtung: Prioritäts-Schritt schrieb die Batterie in die Kette
- Unbekannte Batteriekapazität wurde als 10 kWh angenommen
- Netzanschluss wurde immer als dreiphasig gerechnet
- Gerätekonfiguration wurde beim Anlegen nicht geprüft
- Zugangsdaten von Geräten waren über die API im Klartext lesbar
