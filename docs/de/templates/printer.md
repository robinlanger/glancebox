# printer

![Vorschau der Drucker-Seite: druckt bei 47 % mit Slicer-Vorschaubild, Restzeit und Temperaturen](../../img/templates/printer-printing.png)

!!! warning "An einem echten Drucker nur mit Klipper geprüft"
    Stand 2026-11-27 lief diese Seite an einem echten Drucker nur über Moonraker: direkt und über die Moonraker-Integration von Home Assistant, an einem Creality Ender 5 mit eigener Klipper-Firmware. Alle anderen Quellen und Integrationen liefen nur gegen Antworten, die aus Doku und Quellcode des jeweiligen Systems nachgebaut sind (Fixtures); OctoPrint lief zusätzlich gegen seinen Virtual Printer (1.11.8 und 2.0.2), an keinem echten Drucker. Siehe [Getestet mit](#getestet-mit). Wenn du sie mit deinem Drucker nutzt, schreib bitte in einem [GitHub-Issue](https://github.com/robinlanger/glancebox/issues), was geht und was nicht.

## Was sie zeigt

Einen 3D-Drucker auf einen Blick: druckt er, wie weit ist er, wann ist er fertig, ist etwas schiefgegangen, sind Düse und Bett heiß. Der Zustand kommt entweder direkt vom Drucker (Moonraker für Klipper, OctoPrint, PrusaLink) oder aus den Entitäten des Druckers in [Home Assistant](https://www.home-assistant.io/) (Moonraker, OctoPrint, PrusaLink, Bambu Lab, Creality oder eigene Entitäten).

| | |
| --- | --- |
| ![Druckt](../../img/templates/printer-printing.png){ width="240" } | ![Fertig](../../img/templates/printer-finished.png){ width="240" } |
| ![Fehler](../../img/templates/printer-error.png){ width="240" } | ![Bereit](../../img/templates/printer-idle.png){ width="240" } |

Die Bilder rendert der Server mit Beispieldaten (auf Englisch); das Slicer-Vorschaubild darin ist eine eigene Zeichnung.

- **Druckt** (grün): Prozent, Balken, Restzeit (`noch 1:23 h`), Fertig-Uhrzeit (`fertig 15:55`, mit Wochentag, wenn es nicht heute ist), Schicht (`Schicht 112/240`), wo die Quelle sie kennt, Dateiname ohne Pfad und Endung und das Vorschaubild des Slicers, wo es eins gibt. Ohne Bild steht die Prozentzahl groß links.
- **Pausiert** (orange): dasselbe, die Restzeit grau, weil sie steht, und `seit 14:05`, wo die Quelle sagt, seit wann.
- **Fertig** (grün): die Uhrzeit des Endes groß, `Dauer 3:12 h` und `vor 4 min`, Balken voll.
- **Fehler** (roter Kopf): Fortschritt in Rot und die Meldung des Druckers in bis zu drei Zeilen, wo die Quelle eine liefert.
- **Bereit**: `Bereit` groß, `Zuletzt: <Datei>` und `fertig <Zeit>`, wenn der letzte Druck bekannt ist.
- **Drucker nicht erreichbar** (grau, kein Alarm): ein ausgeschalteter Drucker ist normal.
- **Drucker aus** (grau, kein Alarm): Moonraker läuft (direkt oder über die Moonraker-Integration von Home Assistant), aber Klipper hat die Druckerplatine verloren („Lost communication with MCU“); das meldet Klipper, wenn der Drucker ausgeschaltet ist und sein Rechner weiterläuft. Darunter `Zuletzt: <Datei>`, wenn der letzte Druck erfolgreich fertig wurde. Klipper aktualisiert die Temperaturen dann nicht mehr, deshalb stehen keine da.
- Unten Düse und Bett: Symbol orange und `214°/215`, solange die Heizung an ist, grau und nur der Ist-Wert, wenn sie aus ist; `Düse heizt`, solange sie mehr als 5 °C unter ihrem Ziel liegt.

**Fertig** bleibt `finished_for` Minuten (Standard 120) nach dem Ende des Drucks stehen, danach zeigt die Seite **Bereit** mit dem Druck als `Zuletzt:`. Klipper bleibt auf `complete` und Bambu Lab auf `finish`, bis der nächste Druck beginnt; sonst stünde tagelang „Fertig“ da. Wo die Quelle nicht sagt, wann der Druck geendet hat (OctoPrint, PrusaLink, Moonraker ohne seine History-Komponente), zählt die Seite ab dem Moment, an dem sie „Fertig“ zuerst gesehen hat; nach einem Neustart des Servers beginnt diese Frist neu.

Jedes Feld, das die Quelle nicht liefert (Bild, Schicht, Soll-Temperatur, Restzeit), fällt einfach weg; Pflicht ist nur der Zustand.

Grenzen:

- Nur Werkzeug 0 (die erste Düse, bei Klipper `extruder`). IDEX, Werkzeugwechsler und die zweite Düse eines XL werden nicht gezeigt.
- Kein Webcam-Bild, nur das Slicer-Vorschaubild der Datei.
- Die Seite liest nur. Sie kann einen Druck nicht pausieren oder abbrechen.
- Bambu Lab und Creality nur über Home Assistant, nicht direkt.
- OctoPrint und PrusaLink liefern keine Schicht. OctoPrint 1.x liefert ein Vorschaubild nur mit dem Plugin [Slicer Thumbnails](https://plugins.octoprint.org/plugins/prusaslicerthumbnails/) (Repository OctoPrint-PrusaSlicerThumbnails).
- Elegoo, Anycubic, Snapmaker, Duet und andere haben keine Vorlage: nimm Home Assistant mit `integration: custom` und deinen eigenen Entitäten.

Auf Displays, die Animationen abspielen, bewegt sich während eines Drucks eine kleine Düse links vom Titel hin und her (aus mit [`animations: false`](../configuration.md)).

## Was du brauchst

- **Direkt vom Drucker:** die Adresse von Moonraker (Klipper, meist Port 7125), OctoPrint oder PrusaLink, erreichbar vom Glance-Box-Server, und deren API-Key oder Passwort (siehe [Einrichtung](#einrichtung)).
- **Über Home Assistant:** die Integration deines Druckers in Home Assistant und, bei Docker, `HA_URL` und `HA_TOKEN` in der `.env` wie bei der [Seite homeassistant](homeassistant.md#was-du-brauchst). Im [Home-Assistant-Add-on](../home-assistant.md) brauchst du beides nicht.

## Beispiel

Moonraker (Klipper) direkt:

```yaml
- type: printer
  source: moonraker
  url: http://drucker.local:7125
  # api_key: ${MOONRAKER_KEY}     # nur, wenn Moonraker der Adresse des Servers nicht vertraut
```

OctoPrint direkt:

```yaml
- type: printer
  source: octoprint
  url: http://drucker.local
  api_key: ${OCTOPRINT_KEY}
```

PrusaLink direkt (MK4, XL, Mini, MK3.9, Core One):

```yaml
- type: printer
  source: prusalink
  url: http://drucker.local
  password: ${PRUSALINK_PASSWORD}  # Benutzer ist maker, außer du setzt user:
```

Über Home Assistant (Docker):

```yaml
- type: printer
  source: hass
  url: ${HA_URL}
  token: ${HA_TOKEN}
  integration: moonraker
  device: voron
```

Im Home-Assistant-Add-on `url` und `token` weglassen:

```yaml
- type: printer
  source: hass
  integration: bambu_lab
  device: x1c_0000000000          # Entitäts-Präfix deines Druckers, siehe Einrichtung
  title: Bambu
```

Keys und Passwörter gehören nie in die `config.yaml`. Bei Docker kommen sie in die `.env` (`OCTOPRINT_KEY=...`), danach `docker compose up -d`. Im Add-on trägst du sie im Tab Konfiguration unter **Weitere Geheimnisse** (`extra_secrets`) mit demselben Namen ein.

## Optionen

| Schlüssel | Standard | Bedeutung |
| --- | --- | --- |
| `source` | | `moonraker`, `octoprint`, `prusalink` oder `hass`. Pflicht. |
| `url` | | Adresse des Druckers (Moonraker meist `http://drucker.local:7125`) oder, bei `hass`, von Home Assistant. Beginnt mit `http://` oder `https://`. Pflicht, außer bei `hass` im Add-on. |
| `api_key` | | `moonraker`: optional, wird als `X-Api-Key` geschickt. `octoprint`: Pflicht. `prusalink`: statt `password`, wenn du am Drucker einen API-Key eingerichtet hast. Immer als `${NAME}` aus der `.env`. |
| `password` | | `prusalink`: das PrusaLink-Passwort aus dem Menü des Druckers (HTTP Digest). Entweder `password` oder `api_key`. |
| `user` | `maker` | `prusalink`: Benutzer zum Passwort. Nur zusammen mit `password`. |
| `token` | | `hass`: langlebiger Zugangstoken. Pflicht, außer im Add-on. Als `${HA_TOKEN}`. |
| `integration` | | `hass`: `moonraker`, `octoprint`, `prusalink`, `bambu_lab`, `creality` oder `custom`. Pflicht. |
| `device` | | `hass`: das Entitäts-Präfix deines Druckers, zum Beispiel `voron` für `sensor.voron_progress`. Pflicht, außer bei `octoprint` (Standard `octoprint`); ohne Wirkung bei `custom`. Kleinbuchstaben, Ziffern und `_`. |
| `entities` | | `hass`: ersetzt einzelne Entitäten der Vorlage, siehe unten. Bei `custom` Pflicht, mindestens `state`. |
| `states` | | `hass`: zusätzliche rohe Zustandswörter je Zustand, siehe unten. |
| `title` | `Drucker` / `Printer` | Text der Kopfzeile. |
| `thumbnail` | `true` | `false` zeigt nie das Slicer-Vorschaubild. |
| `finished_for` | `120` | Minuten, die **Fertig** nach dem Ende eines Drucks stehen bleibt, danach **Bereit**. `0` zeigt nie **Fertig**. |
| `lang` | `lang` der obersten Ebene | `de` oder `en`. |
| `refresh` | `10` | Sekunden zwischen zwei Abfragen. **Mindestens 5.** Die Seite fragt den Drucker (oder Home Assistant) bei jedem Refresh, auch während eine andere Seite auf dem Display ist; ein unverändertes Bild wird nicht noch einmal geschickt. |
| `duration` | `interval` | Wie viele Sekunden die Seite auf dem Display bleibt. |
| `time_format` | oberstes `time_format` | `24h` oder `12h`. Mit `12h` lauten Fertig-Zeit, „seit“ und das Ende des letzten Drucks `4:47 PM`. Eine Zeit an einem anderen Tag zeigt den Wochentag (`Di 9:14 PM`) statt „gestern“, mehr als 6 Tage entfernt nur das Datum (`10.11.`). Restzeit, Dauer und „vor 4 min“ bleiben, wie sie sind. |

Die Seite nimmt nur die Schlüssel ihrer `source` an (dazu `title`, `thumbnail`, `finished_for`, `lang`, `refresh`, `duration`, `time_format`); ein Schlüssel einer anderen Quelle, etwa `password` bei `source: octoprint`, stoppt den Server mit einer Meldung, die die erlaubten Schlüssel nennt.

**Vorlagen für Home Assistant:**

| `integration` | Integration | Woher | Restzeit | Schicht | Bild |
| --- | --- | --- | --- | --- | --- |
| `moonraker` | [Moonraker](https://github.com/marcolivierarsenault/moonraker-home-assistant) | HACS | ja | ja | ja, nur während des Drucks |
| `octoprint` | [OctoPrint](https://www.home-assistant.io/integrations/octoprint/) | Home Assistant Core | aus der Fertig-Uhrzeit | nein | nein (nur die Webcam) |
| `prusalink` | [PrusaLink](https://www.home-assistant.io/integrations/prusalink/) | Home Assistant Core | aus der Fertig-Uhrzeit | nein | ja |
| `bambu_lab` | [Bambu Lab](https://github.com/greghesp/ha-bambulab) | HACS | ja | ja | ja |
| `creality` | [Creality](https://github.com/3dg1luk43/ha_creality_ws) | HACS | ja | ja | ja |
| `custom` | beliebig | | was du einträgst | was du einträgst | was du einträgst |

Feldnamen von `entities:` und die Entität der Vorlage bei `device: voron` (`<d>`):

| Feld | Bedeutung | Vorlage `moonraker` |
| --- | --- | --- |
| `state` | Zustand des Druckers (Pflicht) | `sensor.<d>_current_print_state` |
| `progress` | Fortschritt in % | `sensor.<d>_progress` |
| `remaining` | Restzeit; braucht eine Einheit `s`, `min`, `h` oder `d` | `sensor.<d>_print_time_left` |
| `eta` | Fertig-Uhrzeit (Zeitstempel) | `sensor.<d>_print_eta` |
| `filename` | Dateiname | `sensor.<d>_filename` |
| `nozzle`, `nozzle_target` | Düsentemperatur und Ziel | `sensor.<d>_extruder_temperature`, `number.<d>_extruder_target` |
| `bed`, `bed_target` | Betttemperatur und Ziel | `sensor.<d>_bed_temperature`, `number.<d>_bed_target` |
| `layer`, `layer_total` | aktuelle Schicht und Gesamtzahl | `sensor.<d>_current_layer`, `sensor.<d>_total_layer` |
| `thumbnail` | Vorschaubild, eine `camera.`- oder `image.`-Entität | `camera.<d>_thumbnail` |

Die Entitäten aller Vorlagen stehen in den [Entwicklernotizen](https://github.com/robinlanger/glancebox/blob/main/pages/printer/README.md#presets) (Englisch). `sensor.name#attribut` liest ein Attribut statt des Zustands, zum Beispiel `nozzle_target: sensor.k1_nozzle_temperature#target`. Eine Entität in `entities:` ersetzt nur dieses Feld; die anderen bleiben bei der Vorlage.

`states:` ordnet rohe Zustandswörter deiner Entität den Zuständen der Seite zu: `printing`, `paused`, `finished`, `error`, `idle` und `offline`. Verglichen wird in Kleinbuchstaben:

```yaml
  states:
    printing: [running, calibrating_extrusion]
    idle: [standby]
```

Diese sechs Wörter zählen immer als sie selbst. Ein Wort, das die Seite nicht kennt, erscheint als **Bereit** mit dem Wort als kleiner Zeile, und das Log nennt es einmal.

Eine andere Marke über Home Assistant, mit `integration: custom`:

```yaml
- type: printer
  source: hass
  integration: custom
  entities:                       # deine eigenen Entity-IDs
    state: sensor.elegoo_print_status
    progress: sensor.elegoo_print_progress
    remaining: sensor.elegoo_time_left
    nozzle: sensor.elegoo_nozzle_temperature
    bed: sensor.elegoo_bed_temperature
  states:
    finished: [complete]
    idle: [standby]
```

## Einrichtung

### Moonraker (Klipper)

Moonraker lässt den Server ohne Key zu, wenn seine Adresse unter `trusted_clients` im Abschnitt `[authorization]` der `moonraker.conf` steht, zum Beispiel das Netz `192.168.x.0/24`. Dann brauchst du kein `api_key`. Sonst lies den API-Key von Moonraker aus, zum Beispiel mit `curl http://drucker.local:7125/access/api_key` von einem vertrauten Rechner, trag ihn als `MOONRAKER_KEY=...` in die `.env` ein und setz `api_key: ${MOONRAKER_KEY}`.

Restzeit, Schicht und Vorschaubild liest die Seite aus den Metadaten der Datei, wie Mainsail und Fluidd. Die Schicht braucht Schicht-Angaben in diesen Metadaten oder `SET_PRINT_STATS_INFO` im G-Code; das Vorschaubild braucht einen Slicer, der eins einbettet (PNG, oder JPEG, wenn es kein PNG gibt). „Zuletzt:“ und die End-Uhrzeit nach einem Druck kommen aus der History von Moonraker (`[history]` in der `moonraker.conf`); „Zuletzt:“ nennt nur einen Druck, der erfolgreich fertig wurde, nach einem abgebrochenen oder fehlgeschlagenen Druck steht es nicht da. Läuft Moonraker, aber Klipper ist nicht verbunden, zeigt die Seite **Drucker nicht erreichbar** mit „Klipper nicht verbunden“. Läuft Klipper, hat aber die Druckerplatine verloren (Drucker ausgeschaltet), zeigt sie **Drucker aus**; jeder andere Klipper-Shutdown zeigt rot **Fehler** mit seiner Ursache.

### OctoPrint

Leg in OctoPrint einen Anwendungsschlüssel an: **Settings → Application Keys** (oder derselbe Abschnitt in deinen Benutzereinstellungen), „Manually generate an application key“, einen Namen wie `glancebox` eintragen und **Generate** klicken. Trag ihn als `OCTOPRINT_KEY=...` in die `.env` ein und setz `api_key: ${OCTOPRINT_KEY}`.

Zum Vorschaubild: OctoPrint 2.x hat eigene Vorschaubilder; OctoPrint 1.x nur mit dem Plugin „Slicer Thumbnails“. Ein Bild gibt es nur für Dateien, die auf OctoPrint liegen, nicht für Drucke von der SD-Karte des Druckers. Hinter einem Reverse Proxy, der OctoPrint unter einem anderen Hostnamen oder Schema als `url` ausliefert, fällt das Bild weg, damit der Key nie an eine andere Adresse geht. OctoPrint hat im Kern keine Druck-History; die Ansicht Bereit zeigt deshalb nur dann „Zuletzt:“, wenn die Seite das Ende des Drucks selbst gesehen hat.

### PrusaLink

Am Drucker unter **Settings → Network → PrusaLink** (englische Menünamen der Buddy-Firmware 8.0.2; in anderen Versionen oder Sprachen eventuell anders) stehen Benutzer (`maker`) und Passwort. Trag das Passwort als `PRUSALINK_PASSWORD=...` in die `.env` ein und setz `password: ${PRUSALINK_PASSWORD}`. Lässt deine Firmware stattdessen einen API-Key zu, nimm `api_key:`.

Ist ein Druck fertig, vergisst der Drucker den Job. Die Seite merkt sich deshalb den letzten Job, den sie während des Drucks gesehen hat (Dateiname, Dauer, Bild), und zeigt ihn bei **Fertig**; die Dauer kann bis zu einen Refresh zu kurz sein. Startet der Server genau dann neu, zeigt **Fertig** keinen Dateinamen.

### Home Assistant

1. Richte die Integration deines Druckers in Home Assistant ein: Moonraker, Bambu Lab und Creality über [HACS](https://hacs.xyz/), OctoPrint und PrusaLink gehören zu Home Assistant (**Einstellungen → Geräte & Dienste → Integration hinzufügen**). Die Tabelle der Vorlagen unter [Optionen](#optionen) verlinkt jede.
2. Das Präfix für `device:` finden: öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche die Zustands-Entität deiner Integration, zum Beispiel `current_print_state` (Moonraker), `print_status` (Bambu Lab, Creality) oder `progress` (PrusaLink). Das Präfix ist der Teil zwischen `sensor.` und dieser Endung: aus `sensor.voron_current_print_state` wird `device: voron`. Bei PrusaLink ist die Zustands-Entität `sensor.<präfix>` selbst.
   - Bambu Lab nimmt meist Druckertyp und Seriennummer ins Präfix (`x1c_<seriennummer>`).
   - Creality nimmt den Hostnamen des Druckers oder das Modell.
   - OctoPrint braucht kein `device:`: seine Entitäten beginnen mit `octoprint`. Eine zweite OctoPrint-Instanz in Home Assistant bekommt `octoprint_2`, also `device: octoprint_2`.
   - Ein Gerät lässt sich in Home Assistant umbenennen; dann ändert sich auch das Präfix.
3. PrusaLink: die vier Temperatursensoren sind ab Werk **deaktiviert**. Aktiviere sie auf der Geräteseite unter Entitäten, sonst fehlt die Temperaturzeile.
4. Docker: `HA_URL` und `HA_TOKEN` in die `.env` eintragen wie bei der [Seite homeassistant](homeassistant.md#was-du-brauchst). Add-on: `url` und `token` weglassen.

Hinweise: Die Moonraker-Integration liefert ein Vorschaubild nur während des Drucks. Die Integration gibt Klippers Meldung (`sensor.<device>_printer_message`) und die Meldung eines fehlgeschlagenen Drucks (`sensor.<device>_current_print_message`) weiter; über Home Assistant zeigt ein ausgeschalteter Drucker deshalb ebenfalls **Drucker aus**, mit `Zuletzt: <Datei>`, solange die Integration den letzten Druck noch als fertig meldet (nach einem abgebrochenen oder fehlgeschlagenen Druck steht kein „Zuletzt:“ da); jeder andere Klipper-Shutdown zeigt rot **Fehler** mit seiner Ursache und ohne Temperaturen. Sobald Klipper nicht druckt, auch in einer Pause, meldet die Integration Fortschritt, Restzeit und Schicht als 0; die Seite zeigt diese Werte deshalb nur beim Drucken, pausiert stehen nur Datei, Temperaturen und „seit …“ da. Beim Aufheizen meldet die Integration eine Restzeit von 0; unter 1 % zeigt die Seite deshalb die Schätzung des Slicers (`sensor.<device>_slicer_print_time_left_estimate`), wie direkt über Moonraker. Ab 1 % kommt die Restzeit von der Integration; sie rechnet anders als Mainsail, die Werte von direkt und über Home Assistant gleichen sich im Lauf des Drucks an. Die Schicht kann beim Schichtwechsel eine niedriger stehen als in Mainsail und direkt über Moonraker (gesehen: 13/15 gegen 14/15): Die Integration rechnet sie aus der tatsächlichen Höhe des Druckkopfs und rundet ab, Mainsail aus der Z-Höhe im G-Code und rundet auf. Am Testdrucker kam über Home Assistant ein Wechsel des Zustands etwa 30–35 s später an als direkt, einmal gemessen (ausgeschaltet nach etwa 35 s; nach einem Neustart von Klipper etwa 30 s **Drucker nicht erreichbar**, dann **Bereit**); das ist eine Beobachtung, keine feste Zeit.

Docker und Namen auf `.local`: ein Docker-Container löst sie oft nicht auf. Sagt die Seite **Drucker nicht erreichbar**, obwohl der Drucker an ist, trag stattdessen die Adresse ein, zum Beispiel `http://192.168.x.x:7125`.

## Getestet mit

Stand 2026-11-27. An einem echten Drucker lief nur Moonraker, direkt und über die Moonraker-Integration von Home Assistant (Zeilen „Moonraker direkt“ und „Home Assistant `moonraker`“). Alle anderen Quellen und Integrationen liefen nur mit Fixtures; Moonraker und OctoPrint liefen zusätzlich gegen Simulatoren.

| Quelle | Wie geprüft | Stand |
| --- | --- | --- |
| Moonraker direkt | am echten Drucker: Creality Ender 5 mit eigener Klipper-Firmware (Klipper, Moonraker und Mainsail in Docker über prind), Moonraker ohne API-Key (vertrauter Client), Testdrucke aus OrcaSlicer mit eingebettetem Vorschaubild, darunter ein 17-Minuten-Druck. Dazu Fixtures aus Moonraker master b559b9a8, Klipper 7558e8c2, Mainsail ce96e4d7 und Fluidd 8509fc70. Geprüft: Drucker ausgeschaltet, sein Rechner läuft weiter (Klipper-Shutdown „Lost communication with MCU“) → grau `Drucker aus` ohne Temperaturen, `Zuletzt:` nur, wenn der neueste Job der History erfolgreich fertig wurde; Druckfehler von Klipper (`BLTouch failed to raise probe`) → rot `Fehler` mit dieser Meldung, Vorschaubild und Dateiname; nach dem Einschalten `Bereit` mit Temperaturen; Aufheizen am Start → `Druckt 0 %`, Restzeit aus der Schätzung des Slicers, Düse und Bett `heizt` mit Sollwert; Druckt: Prozent bezogen auf die Datei (Klipper roh 14 %, angezeigt 10 % wie in Mainsail), Restzeit (Mittel aus Slicer- und Datei-Schätzung), Fertig-Uhrzeit, Schicht aus Z (2/10, 14/15), Vorschaubild aus OrcaSlicer; abgebrochen → `Bereit` ohne `Zuletzt:` (der letzte Job wurde nicht fertig); fertig → `Fertig <Uhrzeit>`, `Dauer 21 min` (gesamt mit Aufheizen), `gerade eben`, Vorschaubild; nach `finished_for` (für den Test 3) → `Bereit`, `Zuletzt: <Datei>`, `fertig <Uhrzeit>`. Daraus kam eine Korrektur: ein ausgeschalteter Drucker zeigt `Drucker aus` statt rot `Fehler` mit eingefrorenen Temperaturen. Nicht geprüft: eine echte Pause mit Fortsetzen (nur im Simulator), `Klipper nicht verbunden` (Moonraker läuft, Klipper nicht), API-Key und Reverse Proxy, Fluidd als Oberfläche (es lief nur Mainsail) | 2026-11-27 |
| Moonraker-Simulator (virtual-klipper-printer) | per Docker auf einem Mac gegen virtual-klipper-printer e272bcd (Image `sha256:84da96e5`, Moonraker b559b9a, Klipper v0.14.0, simulierte AVR-MCU) mit einer Probedatei im PrusaSlicer-Format. Geprüft: Druckt (Prozent steigt, Restzeit, Fertig-Uhrzeit, Schicht aus Metadaten und Z, Dateiname, Vorschaubild aus `.thumbs`, Temperaturen), pausiert und fortgesetzt, Fertig mit Ende-Uhrzeit und Dauer, `Bereit` mit `Zuletzt:` nach `finished_for` (laufender Server), abgebrochen → `Bereit`, Klippy-Shutdown (Not-Aus; MCU `Timer too close`) → rot mit der Ursache, Druckfehler (`Must home axis first`) → rot mit Fortschritt und Meldung, Klippy startet → `Klipper startet`, Moonraker gestoppt → `Drucker nicht erreichbar` mit einer Logzeile. Daraus kamen zwei Korrekturen: keine Datei-Schätzung der Restzeit vor der ersten Extrusion, und von Klippys Shutdown-Meldung nur die erste Zeile. Gesehen: Während Moonraker selbst startet, antwortet es etwa eine Sekunde lang mit 404; ein Abruf in dem Moment zeigt einmal `Antwort nicht lesbar`. Nicht geprüft: echte Heizkurven (der Simulator misst konstant 103 °C, Sollwerte bleiben 0), der API-Key (der Simulator vertraut jedem Client), eine Schicht aus `SET_PRINT_STATS_INFO`, JPEG-Vorschaubilder, Moonraker ohne History-Komponente, die Antwort 503 (`Klipper nicht verbunden`), eine neu geslicte Datei gleichen Namens bei laufendem Server | 2026-11-25 |
| OctoPrint direkt | nur Fixtures aus Doku und Quellcode von OctoPrint 2.0.2 und dem Plugin Slicer Thumbnails (OctoPrint-PrusaSlicerThumbnails) 1.2.4 | 2026-11-25 |
| OctoPrint-Simulator (Virtual Printer, 1.11.8) | per Docker auf einem Mac gegen das Image `octoprint/octoprint:1.11.8` (`sha256:5ea0181e`) mit OctoPrints Virtual Printer und der Probedatei des Moonraker-Laufs, ohne Plugins. Geprüft: nicht verbunden → `Drucker nicht erreichbar` (HTTP 409), verbunden → `Bereit` mit Temperaturen, Druckt (Prozent, Restzeit, Fertig-Uhrzeit, Dateiname, Düse `heizt`, keine Schicht, ohne Plugin kein Bild), pausiert gerade und pausiert → `Pausiert`, fortgesetzt → `Druckt`, fertig bei 100 % → `Fertig` mit Dauer, `Bereit` mit `Zuletzt:` nach `finished_for` (laufender Server), bricht ab und abgebrochen → `Bereit`, Firmware-Fehler (simuliertes Thermal Runaway des Virtual Printer) → rot mit der Ursache, sowohl solange `/api/printer` noch mit den Fehler-Flags antwortet als auch, sobald es 409 antwortet (`Offline after error`), getrennt → `Drucker nicht erreichbar`, falscher Key → `Zugang abgelehnt` (HTTP 403, kein Key in der Logzeile). Keine Korrektur nötig. Nicht geprüft: ein Druck von der SD-Karte, echte Heizkurven, ein Reverse Proxy | 2026-11-25 |
| OctoPrint 1.11.8 mit Slicer Thumbnails 1.2.4 | derselbe Container mit dem Plugin: die Antwort zur Datei trägt `thumbnail` (`plugin/prusaslicerthumbnails/thumbnail/<name>.png?<zeitstempel>`), die Seite zeigt das Bild beim Drucken und bei Fertig; das Bild braucht den API-Key, die Seite schickt ihn mit. Gesehen: das Plugin 1.2.4 verlangt Pillow 13 oder neuer, das Python 3.11 braucht; das Image hat Python 3.10, ein einfaches `pip install` von 1.2.4 scheitert daher. Für diesen Lauf wurde es mit `--no-deps` neben Pillow 12.3.0 installiert | 2026-11-25 |
| OctoPrint 2.0.2 (Virtual Printer) | auf einem Mac aus PyPI (Python 3.12) mit dem Virtual Printer und derselben Probedatei. Geprüft: Druckt mit dem Vorschaubild aus OctoPrints eigenen Vorschaubildern (`refs.thumbnail`, braucht und bekommt den API-Key), pausiert, fortgesetzt, Fertig mit Dauer, abgebrochen → `Bereit`, getrennt → `Drucker nicht erreichbar`, falscher Key → `Zugang abgelehnt`, Firmware-Fehler → rot `Fehler`. Gesehen: Nach einem Firmware-Fehler schließt OctoPrint 2.0.2 die Verbindung, und seine API nennt den Fehlertext nicht mehr (`/api/job` `error` ist `null`); die Seite zeigt dann `Fehler` ohne Ursache. Nicht geprüft unter 2.0.2: `Bereit` mit `Zuletzt:` nach `finished_for`, ein Druck von der SD-Karte | 2026-11-25 |
| PrusaLink direkt | nur Fixtures aus Doku und Quellcode von Prusa-Firmware-Buddy v8.0.2 und der OpenAPI-Beschreibung von Prusa-Link-Web | 2026-11-25 |
| Home Assistant `moonraker` | am selben echten Drucker: Home Assistant 2026.11.2 (Testinstanz) mit moonraker-home-assistant 1.14.0, von Hand in `custom_components` installiert, ohne HACS. Dazu Fixtures aus Doku und Quellcode von moonraker-home-assistant v1.14.0. Geprüft: ausgeschaltet → `Drucker aus`, etwa 35 s nach der direkten Quelle; Neustart von Klipper → Entitäten etwa 30 s `unavailable` → `Drucker nicht erreichbar`, danach `Bereit`; Druckfehler → rot `Fehler` mit Klippers Meldung, ohne Vorschaubild (das Bild der Integration gibt es nur während des Drucks); Aufheizen am Start → Restzeit aus der Schätzung des Slicers (`noch 17 min`); Druckt: Prozent wie direkt, Vorschaubild, Schicht; die Restzeit gleicht sich der direkten an (1 %: 1:25 gegen 1:42 h, 5 %: 1:18 gegen 1:27 h, 17 %: 1:09 gegen 1:10 h, 89 %: beide 1 min); abgebrochen → `Bereit`; fertig → `Fertig <Uhrzeit>`, `gerade eben`, ohne Dauer und ohne Vorschaubild (die Integration leert sie); nach `finished_for` → `Bereit`, `Zuletzt: <Datei>`, `fertig <Uhrzeit>`. Gesehen: beim Schichtwechsel kann die Schicht eine niedriger stehen als direkt (13/15 gegen 14/15), eine Eigenschaft der Integration (siehe die Hinweise oben). Daraus kamen drei Korrekturen: ausgeschaltet `Drucker aus`; beim Aufheizen meldet die Integration eine Restzeit von 0, darum unter 1 % die Schätzung des Slicers; in einer Pause (gesehen in der Pause des Abbruch-Makros) meldet sie Fortschritt, Restzeit und Schicht als 0, darum zeigt die Seite sie nur beim Drucken. Nicht geprüft: eine echte Pause mit Fortsetzen, die Installation über HACS | 2026-11-27 |
| Home Assistant `octoprint` | nur Fixtures aus Doku und Quellcode von Home Assistant Core (dev, `components/octoprint` 5f380806) | 2026-11-25 |
| Home Assistant `prusalink` | nur Fixtures aus Doku und Quellcode von Home Assistant Core (dev, `components/prusalink` 8dbdb49d) | 2026-11-25 |
| Home Assistant `bambu_lab` | nur Fixtures aus Doku und Quellcode von ha-bambulab v2.4.1 | 2026-11-25 |
| Home Assistant `creality` | nur Fixtures aus Doku und Quellcode von ha_creality_ws v0.9.10 | 2026-11-25 |

„Nur Fixtures“ heißt: Die Tests der Seite füttern sie mit Antworten, die von Hand aus Doku und Quellcode dieser Version nachgebaut sind. Ob ein echter Drucker oder eine echte Integration so antwortet, ist nicht geprüft. Wenn du eine davon betreibst, schreib bitte in einem [GitHub-Issue](https://github.com/robinlanger/glancebox/issues), was funktioniert hat, mit der Version deiner Firmware oder Integration.

## Wenn etwas nicht stimmt

- **`Drucker nicht erreichbar`:** Drucker oder sein Rechner ist aus, Adresse oder Port stimmen nicht, oder der Container löst einen Namen auf `.local` nicht auf (trag stattdessen die Adresse `http://192.168.x.x:7125` ein). Bei Moonraker mit „Klipper nicht verbunden“: Moonraker läuft, Klipper nicht; prüfe Klipper in Mainsail oder Fluidd.
- **`Drucker aus`, obwohl der Drucker an ist:** Klipper hat die Verbindung zur Druckerplatine verloren (USB-Kabel, Strom der Platine). Ist der Drucker an, führ in Mainsail oder Fluidd `FIRMWARE_RESTART` aus; die Seite folgt beim nächsten Abruf.
- **`Zugang abgelehnt`** mit `API-Key prüfen` oder `Passwort prüfen`: der Drucker hat Key oder Passwort abgelehnt. Moonraker: steht die Adresse des Servers unter `trusted_clients`, oder ist der Key aktuell? OctoPrint: gibt es den Anwendungsschlüssel noch? PrusaLink: Passwort und Benutzer aus dem Menü des Druckers.
- **`Token abgelehnt`, `Keine Verbindung zu Home Assistant`:** dieselben Ursachen und Abhilfen wie bei der [Seite homeassistant](homeassistant.md#wenn-etwas-nicht-stimmt).
- **`Entität fehlt: sensor.…`:** die Zustands-Entität der Vorlage gibt es nicht. Prüfe `device:` gegen die Entitätenliste in Home Assistant (siehe [Einrichtung](#home-assistant)) und die `integration:`. Fehlt die Entität eines anderen Felds, fällt nur dieses Feld weg.
- **`Antwort nicht lesbar`:** unter der Adresse antwortet etwas, aber nicht die Drucker-API, die die Seite erwartet. Prüfe `source:` und den Port in `url`.
- **Eine kleine Zeile mit unbekanntem Wort unter `Bereit`:** deine Integration meldet ein Zustandswort, das die Vorlage nicht kennt. Trag es unter `states:` ein, zum Beispiel `states: {printing: [calibrating]}`.
- **Kein Vorschaubild:** der Slicer schreibt keins in die Datei (PrusaSlicer: Printer Settings → General → Firmware → G-code thumbnails, sichtbar im Expertenmodus, zum Beispiel `300x300/PNG`; OrcaSlicer: die Option „G-code thumbnails“ in den Druckereinstellungen), OctoPrint 1.x hat das Plugin „Slicer Thumbnails“ nicht, die Datei wurde von der SD-Karte gedruckt, das Bild ist weder PNG noch JPEG (PrusaLink schickt eventuell QOI) oder größer als 512 KiB, oder `thumbnail: false` ist gesetzt. Über Home Assistant: die Integration hat keine Bild-Entität (OctoPrint) oder liefert sie nur während des Drucks (Moonraker).
- **Keine Restzeit:** die Quelle hat in dem Moment keine (Moonraker: die Slicer-Schätzung zählt nur, bis der Druck so lange gelaufen ist, die Schätzung aus der Datei erst ab 1 % Fortschritt und der ersten Extrusion), der Home-Assistant-Sensor hat keine Einheit (`s`, `min`, `h`, `d`) oder ist deaktiviert, oder die Fertig-Uhrzeit liegt in der Vergangenheit.
- **Keine Temperaturen:** PrusaLink über Home Assistant: die Temperatursensoren aktivieren (siehe [Einrichtung](#home-assistant)).
- **„Fertig“ bleibt zu lange oder zu kurz:** setz `finished_for` (Minuten; `0` zeigt nie „Fertig“).
- **Der Server startet nicht und nennt eine Option dieser Seite:** die Meldung nennt die Stelle und was falsch ist, zum Beispiel ein Schlüssel einer anderen Quelle, fehlendes `api_key` bei OctoPrint, `password` und `api_key` zugleich bei PrusaLink, fehlendes `device` bei `hass` oder `refresh` unter 5.
