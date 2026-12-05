# Lebendige Seiten: kleine Animationen auf dem Display – Design

Stand: 2026-12-05 · Ziel-Version: 0.10.0 (mein Vorschlag, neue Funktion mit Firmware-Update) · Größe: Projekt (volles Design)

## Absicht

Bisher zeigt das Display Standbilder. Nur die Energie-Seite bewegt sich, weil die Firmware
dort Pfeile selbst malt. Robin möchte, dass sich auf den Seiten etwas bewegt: ein blinkender
Doppelpunkt, ziehende Wolken, ein fahrender Zug. Das soll für jede Seite gehen, auch für
eigene Seiten von Nutzern, ohne dass dafür Firmware-Code geschrieben werden muss.

Ein Wegwerf-Test auf dem echten Display (Branch `spike/animated-loops`, Firmware
`0.9.0-loops1`) hat gezeigt, dass das geht. Robin hat das Ergebnis am Gerät gesehen und
für gut befunden. Messwerte nach zwei vollen Runden mit sieben Seiten:

| Bereich | Größe, Farben, Tempo | Zeichnen pro Bild | Verpasste Bilder | Erstes Laden |
| --- | --- | --- | --- | --- |
| Eule (Pet) | 128x128, 16 Farben, 6 Bilder/s | 18 ms | 0 | 98 kB in 2,1 s |
| Kuma-Ring | 90x90, 16 Farben, 8 Bilder/s | 9 ms | 0 | – |
| Wetter-Icon | 70x56, 256 Farben, 8 Bilder/s | 5 ms | 0 | 63 kB in 1,4 s |
| Zug-Streifen | 240x7, 16 Farben, 10 Bilder/s | 2 ms | 0 | 34 kB in 0,9 s |
| Uhr-Doppelpunkt | 29x84, 16 Farben, 1 Bild/s | 3 ms | 0 | 0,15 s |

Freier Arbeitsspeicher knapp 30 kB (vorher 34 kB), keine Fehler, ab der zweiten Runde kam
alles aus dem Zwischenspeicher. Das Zeichnen ist also billig. Knapp sind die Größe der
Daten, der Platz im Flash und die Zahl der Schreibvorgänge dort.

## Ziele

- Eine Seite kann Bereiche als bewegt markieren, allein im HTML und CSS. Der Server nimmt
  die Bewegung auf, das Gerät spielt sie in einer Endlosschleife ab.
- Die eingebauten Seiten Uhr, Wetter, Bahn, Kuma und Drucker bekommen je eine kleine,
  ruhige Animation.
- Neue Seite `pet`: eine Pixel-Eule, die zeigt, ob Claude gerade arbeitet oder schläft.
- Eigene Seiten von Nutzern können dasselbe Attribut verwenden. Es ist in der Anleitung
  zum Seitenschreiben beschrieben.
- Geräte mit älterer Firmware zeigen die Seiten weiter als Standbild, ohne Fehler.
- Ein Schalter in der Server-Konfiguration stellt alle Animationen ab.

## Nicht-Ziele

- Video oder bildschirmfüllende Animationen. Bewegt werden kleine Bereiche.
- Echte Pet-Zustände über neue Hook-Ereignisse („wartet auf Erlaubnis“, „Fehler“). Die
  Eule kennt in dieser Version nur „arbeitet“ und „schläft“. Das Weitere ist ein eigenes
  Projekt.
- Animierte Vorschau in der Web-Oberfläche des Servers. Dort bleibt das Standbild.
- Animationen auf `url`-Seiten (fremde Webseiten) und auf der Energie-Seite, die ihre
  eigene Technik behält.
- Vorausladen der Schleife für die nächste Seite. Beim allerersten Zeigen steht das Bild
  bis zu etwa zwei Sekunden still, danach nie wieder.
- Töne, Übergänge zwischen Seiten, Reaktion auf Berührung.

## Anti-Ziele

- Keine Figur und keine Grafik aus fremden Projekten (Clawd, token-tv). Die Eule ist selbst
  gezeichnet.
- Kein Schalter pro Seite und keine Einstellung am Gerät. Ein Schalter im Server genügt.
- Kein Bereich, dessen Inhalt von laufenden Messwerten abhängt. Jeder neue Inhalt wäre eine
  neue Datei im Flash des Geräts.
- Eine Animation darf nie die Anzeige der eigentlichen Information verzögern oder
  verhindern. Schlägt irgendetwas an der Schleife fehl, bleibt das Standbild.

## Rahmenbedingungen

- Gerät: ESP8266, ST7789 240x240, kein Bildspeicher, etwa 34 kB freier Arbeitsspeicher,
  1 MB LittleFS. Das JPEG wird beim Empfang direkt aufs Panel gezeichnet.
- Das Gerät kann schon rechteckige „Löcher“ beim JPEG-Zeichnen aussparen (`animClip` für
  die Energie-Pfeile). Die Schleifen nutzen denselben Weg.
- Der Server rendert mit Playwright/Chromium. CSS-Animationen lassen sich dort anhalten und
  auf einen Zeitpunkt stellen (`document.getAnimations()`, `currentTime`).
- Flash verträgt nur begrenzt viele Schreibvorgänge. Dateien dürfen deshalb nur geschrieben
  werden, wenn ein wirklich neuer Inhalt kommt.
- Browser-Tests laufen vor dem Pushen im Linux-Image, weil das Rendering dort leicht anders
  ist als auf dem Mac.
- Stand der Codebasis: `main` bei 0.9.0. Neuer Branch `feat/living-pages`. Der Spike-Branch
  dient nur als Vorlage und wird nicht gemergt.

## Ansätze

1. **Schleifen aus Einzelbildern (gewählt von Robin, im Test bestätigt):** Der Server
   nimmt den markierten Bereich Bild für Bild auf und schickt die Bilder als eine Datei. Das
   Gerät speichert sie und spielt sie ab. Jede Seite kann alles animieren, was CSS kann. Die
   Firmware muss dafür nur einmal erweitert werden.
2. **Bewegung in der Firmware programmieren (verworfen):** wie die Energie-Pfeile. Sehr
   sparsam, aber jede neue Animation braucht neuen Firmware-Code und ein Update auf jedem
   Gerät. Eigene Seiten von Nutzern gingen leer aus.
3. **Schnell hintereinander ganze Bilder schicken (verworfen):** Ein volles JPEG braucht
   etwa eine halbe Sekunde vom Abruf bis zum Bild. Das ruckelt und belastet WLAN und Server
   dauerhaft.

## Entschieden: Markierung in der Seite

Ein Element wird mit Attributen markiert. Seine CSS-Animationen (auch die seiner Kinder)
bilden die Schleife.

| Attribut | Bedeutung | Standard | Grenzen |
| --- | --- | --- | --- |
| `data-loop` | Dauer der Schleife in ms | Pflicht | 80 bis 60000 |
| `data-fps` | Bilder pro Sekunde | 8 | 0,5 bis 12 |
| `data-bpp` | Farbtiefe: `4` (16 Farben) oder `8` (256 Farben) | 4 | – |
| `data-scale` | Pixelgröße für Pixelkunst, ganze Zahl | 1 | 1 bis 8 |

- Höchstens 4 Bereiche pro Seite, höchstens 48 Bilder pro Bereich, zusammen höchstens
  160 kB pro Seite.
- Bei `data-scale="4"` speichert der Server nur jedes vierte Pixel in beide Richtungen, das
  Gerät vergrößert beim Zeichnen. Die Eule mit 128x128 schrumpft damit von 98 kB auf etwa
  6 kB. Breite und Höhe des Elements müssen durch den Wert teilbar sein.
- Verstößt ein Bereich gegen eine Grenze, wird er nicht animiert. Der Server schreibt eine
  Warnung ins Log mit Seite, Bereich und Grund. Die Seite erscheint als Standbild.
- Bereiche dürfen sich nicht überlappen und müssen ganz im Bild liegen.

## Entschieden: Aufnahme im Server

- `render.py` hält alle Animationen an, stellt sie auf Zeitpunkt 0 und macht das normale
  Bild (das JPEG). Dieses Standbild sehen alte Geräte, und es steht, bis die Schleife läuft.
- Dann stellt der Server Bild für Bild den Zeitpunkt ein und schneidet die Bereiche aus.
  Die Bilder eines Bereichs bekommen eine gemeinsame Farbpalette (ohne Rasterung).
- **Aufnahme wiederverwenden:** Der Server merkt sich je Bereich einen Schlüssel aus dem
  HTML des Elements, seiner Lage und den Pixeln des ersten Bilds. Ist der Schlüssel gleich
  wie beim letzten Mal, werden keine neuen Aufnahmen gemacht. Die Uhr nimmt ihren
  Doppelpunkt also einmal auf und nicht jede Minute.
- **Schutz vor Dateiflut:** Erzeugt eine Seite mehr als 30 verschiedene Schleifen in
  24 Stunden, schickt der Server für diese Seite bis zum Ablauf nur noch Standbilder und
  schreibt eine Warnung ins Log. Das schützt den Flash vor einer falsch gebauten Seite.
- Schalter `animations: false` in `config.yaml` (Standard `true`): Der Server nimmt nichts
  auf und schickt keinen `X-Loop`-Kopf.

## Entschieden: Protokoll

Übernommen aus dem Test, ergänzt um Vergrößerung und Prüfsumme.

- Antwortkopf am Bild: `X-Loop: 1;<hash16>;<Bytes>;<crc32>;x,y,w,h,bilder,ms,bpp,scale[;...]`
  mit `ms` als Dauer eines Bilds. `x,y,w,h` sind Bildschirmpixel.
- `GET /api/v1/loop/<hash>` liefert die Datei: je Bereich erst die Palette (16 oder 256
  Farben als RGB565), dann Bild für Bild die Zeilen mit 4 oder 8 Bit pro Pixel.
- Der Hash wird aus dem Inhalt gebildet. Gleicher Inhalt hat immer denselben Hash, auch
  nach einem Neustart des Servers.
- Das ETag des Bilds enthält den Hash, damit ein Gerät eine geänderte Schleife bemerkt.
- Alte Firmware ignoriert den Kopf. Neue Firmware ignoriert eine Versionsnummer, die sie
  nicht kennt, und zeigt das Standbild.
- Der Abruf der Datei ist wie der Abruf des Bilds ohne Anmeldung möglich. Die Datei enthält
  nichts, was nicht auch im Bild zu sehen ist.

## Entschieden: Abspielen im Gerät

- Kommt ein Bild mit `X-Loop`, spart das Gerät die Bereiche beim JPEG-Zeichnen nur dann
  aus, wenn die Datei schon im Speicher liegt. Sonst zeichnet es das volle Standbild, lädt
  die Datei danach und startet die Schleife.
- Speicher: LittleFS unter `/l/<hash>`, höchstens 8 Dateien und 600 kB. Ist kein Platz,
  fliegt die am längsten nicht benutzte Datei raus (im Test: alle). Geschrieben wird erst
  in eine Zwischendatei, die nach Prüfung von Länge und Prüfsumme umbenannt wird.
- Schlägt das Laden fehl, versucht es das Gerät frühestens nach 30 Sekunden wieder.
- Abgespielt wird zeilenweise direkt aus der Datei, ohne Bildspeicher. Kommt das Gerät
  nicht nach, lässt es Bilder aus, statt langsamer zu werden.
- Die Schleife stoppt bei Seitenwechsel, Statusanzeige und während eines Firmware-Updates.
- `/status` meldet je Schleife Größe, Zeichenzeit und verpasste Bilder sowie den freien
  Platz im Flash (wie im Test).

## Entschieden: Animationen der eingebauten Seiten

Alle Bewegungen sind langsam und klein. Keine lenkt vom Lesen ab.

| Seite | Bewegung | Bereich |
| --- | --- | --- |
| Uhr | Doppelpunkt blinkt im Sekundentakt | Doppelpunkt, 1 Bild/s |
| Wetter | Je nach Icon: Sonnenstrahlen drehen, Wolke zieht, Regen und Schnee fallen, Blitz zuckt, Sterne funkeln, Nebel wabert | Icon, 256 Farben |
| Bahn | Kleiner Zug fährt unter der Titelleiste durch | Streifen 240x7 |
| Kuma | Alles in Ordnung: Ring pulsiert. Störung: Punkte der ausgefallenen Dienste blinken | Ring oder Punktspalte |
| Drucker | Während des Drucks bewegt sich ein kleines Zeichen neben dem Titel | festes kleines Feld |
| Pet | Eule tippt (arbeitet) oder schläft mit „z z z“ | 128x128, `data-scale="4"` |

Der Glanz im Fortschrittsbalken aus dem Test entfällt: Der Balken ändert sich mit jedem
Prozent, das gäbe bei jedem Druck Dutzende neue Dateien. Aus demselben Grund blinken bei
Kuma die Punkte in einer eigenen Spalte ohne Text.

### Seite `pet`

- Optionen: `state` (`auto`, `working`, `sleeping`; Standard `auto`), `scale` (3 bis 6,
  Standard 4), `lang`.
- `auto`: „arbeitet“, wenn auf dem Kanal `claude` in den letzten 3 Minuten Daten vom
  Claude-Hook angekommen sind, sonst „schläft“. Das ist grob und so in der Dokumentation beschrieben.
- Der Zustand „wartet“ aus dem Test bleibt als Zeichnung im Code, ist aber nicht wählbar,
  bis es ein Ereignis dafür gibt.

## Dem Bauenden überlassen

- Genaue Form der Animationen (Kurven, Wege, Dauer) innerhalb der Tabelle oben.
- Aufbau der Schlüssel für die Wiederverwendung und wo sie gespeichert werden.
- Ob die Prüfsumme CRC32 oder etwas Kleineres ist, solange das Gerät sie beim Schreiben
  ohne Zusatzspeicher berechnen kann.
- Aufteilung des Firmware-Codes (im Test: `lib/core/loops` für das Lesen des Kopfs,
  `src/loop_player` für Laden und Abspielen).
- Das kleine Zeichen der Drucker-Seite.

## Nicht Teil der Umsetzung

- Rückbau des Tests: Display auf offizielle Firmware und Server `:8090`, Test-Instanz
  `:8092` entfernen. Das passiert davor, getrennt.
- Neue Fotos oder Videos für README und Website.

## Abnahme

1. Server-Tests: Packen der Datei, Grenzen (zu groß, zu viele Bilder, Überlappung),
   Wiederverwendung der Aufnahme, Schutz vor Dateiflut, Schalter `animations: false`.
2. Browser-Tests im Linux-Image: jede eingebaute Seite liefert die erwartete Zahl an
   Bereichen, und das Standbild ist gleich dem ersten Bild der Schleife.
3. Firmware-Tests ohne Gerät: Lesen des Kopfs einschließlich kaputter und unbekannter
   Werte, Größenberechnung, Vergrößerung.
4. Am echten Display, 24 Stunden mit allen sechs Seiten im Wechsel: weniger als 1 % verpasste
   Bilder, kein Neustart, freier Arbeitsspeicher über 24 kB, nach der ersten
   Runde höchstens 5 neue Dateien pro Stunde im Flash.
5. Ein Gerät mit Firmware 0.9.0 zeigt alle Seiten als Standbild ohne Fehler.
6. Robin nimmt jede Animation am Display ab.
