# Bildqualität und Farben: schwarzer Hintergrund, kräftigere Palette, beste Kodierung – Design

Stand: 2026-11-30 · Ziel-Version: 0.9.0 (mein Vorschlag, sichtbare Änderung für alle) · Größe: Projekt (volles Design)

## Absicht

Das Bild auf dem SmallTV Ultra wirkt blass, und feine farbige Details sind matschiger als
nötig. Robin möchte, dass jede Seite so gut aussieht, wie es Panel und Protokoll hergeben,
und zwar für alle Nutzer ohne eigenes Zutun.

Vier Testrunden mit Wegwerfbildern auf dem echten Display haben gezeigt, woran es liegt:

- Der Seitenhintergrund ist ein sehr dunkles Blaugrau (8,10,14). Das Panel zeigt es deutlich
  als Schleier. Reines Schwarz wirkt klar besser („10/10“).
- Die Akzentfarben sind teils pastellig, die Titelleiste hebt sich kaum ab.
- Der Server kodiert immer mit JPEG-Qualität 85 und halber Farbauflösung (4:2:0), obwohl
  das Limit von 24 KB meist nur zur Hälfte genutzt wird.

Die Auflösung selbst (240x240) ist fest und wird schon 1:1 gerendert. Daran ändert sich nichts.

## Ziele

- Alle eingebauten Seiten haben einen rein schwarzen Hintergrund (0,0,0).
- Die Farben bleiben im Charakter, sind aber kräftiger (Werte unten, von Robin am Display
  abgenommen).
- Jedes Bild wird mit voller Farbauflösung und der höchsten Qualität kodiert, die ins
  bestehende Limit passt.
- Eigene Seiten von Nutzern, die `base.html` und die Farbvariablen verwenden, bekommen
  Schwarz und die neuen Farben automatisch.
- Kein Firmware-Update nötig: Geräte mit älterer Firmware zeigen die neuen Bilder.

## Nicht-Ziele

- Änderungen an Firmware, Protokoll oder am Limit von 24576 Bytes.
- Ein verlustfreies Bildformat.
- Nachträgliches Aufdrehen von Sättigung oder Kontrast am fertigen Bild.
- Dickere Linien oder andere Icons (im Test sahen die dünnen Linien besser aus).
- Änderungen am Layout der Seiten, an Schriftgrößen oder an der Web-Oberfläche des Servers
  (`index.html`).
- Neue Fotos vom echten Display für README und Website (die alten bleiben vorerst).

## Anti-Ziele

- Keine neue Einstellung, um das alte Aussehen zurückzuholen oder die Palette zu wählen.
- Keine Kodierung, die ein Gerät mit aktueller oder älterer Firmware nicht dekodieren kann:
  nur Baseline-JPEG, nie progressiv, nie über dem Limit.
- `url`-Seiten (fremde Webseiten) werden farblich nicht angefasst.

## Rahmenbedingungen

- Decoder im Gerät: TJpgDec, Baseline-JPEG, Arbeitsspeicher 4096 Bytes. 4:4:4 ist dort
  getestet (`firmware/test/test_tjpgd`) und lief im Test auf einem Gerät mit Firmware 0.7.0
  fehlerfrei.
- `MAX_JPEG_BYTES = 24576` in `server/glancebox/render.py` muss gleich `kMaxFrameBytes` in
  der Firmware bleiben (`server/tests/test_frame_limit_parity.py`).
- Die Energie-Seite schickt Hintergrund-, Spur- und Pfeilfarben zusätzlich im `X-Anim`-Kopf
  ans Gerät, das die Pfeile selbst malt. Diese Werte kommen aus `pages/energy/page.py` und
  müssen zum Bild passen.
- Stand der Codebasis: `main` bei 0.8.2. Branch `feat/display-quality`.

## Ansätze

**Kodierung.** Ein sinnvoller Weg: im Server die beste Qualität suchen, die ins Limit passt,
mit voller Farbauflösung. Verworfen: das Limit anheben oder ein verlustfreies Format
einführen. Beides braucht neue Firmware auf jedem Gerät und bringt oberhalb von Qualität 90
kaum sichtbaren Gewinn.

**Farben.** Zwei Wege standen zur Wahl:

1. **Palette ändern (gewählt von Robin):** Schwarz und kräftigere feste Farbwerte in der
   gemeinsamen Vorlage und in den Seiten. Exakt festgelegte Farben, Schrift bleibt sauber,
   die vom Gerät gemalten Pfeile der Energie-Seite passen automatisch.
2. **Jedes Bild nachträglich aufdrehen:** Sättigung und Kontrast im Server auf das fertige
   Bild. Verworfen: Ergebnis hängt vom Bildinhalt ab, Weiß und Gelb werden grell, die
   Pfeile der Energie-Seite wären blasser als der Rest, und fremde `url`-Seiten würden
   ungefragt verändert.

## Entschieden: Farben

Alle Werte hat Robin am echten Display gesehen und freigegeben (Runde 4, alle zehn
Beispielseiten).

### Gemeinsame Palette (`server/glancebox/templates/base.html`)

| Variable | heute | neu |
| --- | --- | --- |
| `--bg` | rgb(8,10,14) | rgb(0,0,0) |
| `--header-bg` | rgb(0,55,110) | rgb(0,88,200) |
| `--header-alert` | rgb(150,25,25) | rgb(200,25,30) |
| `--fg` | rgb(235,238,242) | unverändert |
| `--muted` | rgb(140,148,160) | rgb(152,160,174) |
| `--divider` | rgb(38,42,50) | rgb(52,58,70) |
| `--orange` | rgb(255,170,40) | rgb(255,159,10) |
| `--red` | rgb(240,70,60) | rgb(255,69,58) |
| `--yellow` | rgb(255,215,0) | rgb(255,214,10) |
| `--green` | rgb(60,200,110) | rgb(48,209,88) |
| `--blue` | rgb(90,160,255) | rgb(64,156,255) |

Dazu in `base.html`: `html,body{background:…}` auf Schwarz, und der Textschatten von
`.ui-bar-text` (heute mit 8,10,14) auf Schwarz mit gleicher Deckkraft.

### Energie (`pages/energy/page.py`)

| Konstante | heute | neu |
| --- | --- | --- |
| `BG` | #0b0d12 | #000000 |
| `TRACK` | #232a38 | #283040 |
| `INACTIVE` | #6b7280 | #78808e |
| `import` | #ffb020 | #ff9500 |
| `export` | #34d399 | #30d158 |
| `pv` | #ffd040 | #ffd60a |
| `battery` | #2ec4b6 | #00d2c8 |
| `gas` | #ff6b4a | #ff5a3c |
| `water` | #4da3ff | #409cff |
| `wallbox` | #a78bfa | #b478ff |

Grund für die Verschiebungen: Einspeisung und Batterie lagen im Farbton nur 16 Grad
auseinander, Bezug und PV nur 6 Grad. Neu sind es 42 und 15 Grad.

### Bahn (`pages/bahn/template.html`)

| Schild | heute | neu |
| --- | --- | --- |
| `.badge.s` Hintergrund | rgb(0,135,75) | rgb(0,150,70) |
| `.badge.regional` Hintergrund | rgb(190,25,40) | rgb(215,20,40) |
| `.badge.long` Hintergrund / Schrift | rgb(235,235,235) / rgb(200,0,30) | rgb(245,245,245) / rgb(215,0,30) |
| `.badge.other` | rgb(90,95,110) | unverändert |

### Claude-Look der `ai`-Seite (`pages/ai/template.html`)

Hintergrund (`--bg`, `html,body`) und `--header-bg` werden Schwarz (heute #262624 und
#1F1E1D), der Textschatten der Balkenschrift ebenfalls. Alles andere bleibt: Korall #D97757,
Creme #FAF9F5, Nebentext #A8A69C, Linien und Balkenspur #3A3936, Rot #E5534B.

### Übrige Stellen

- `pages/kuma/template.html`: Der Haken im grünen Kreis nutzt fest rgb(8,10,14) und der
  Kreis fest rgb(60,200,110). Neu: Schwarz und das neue Grün.
- `server/glancebox/frames.py`: Das einfarbige Platzhalterbild (24,24,28) wird Schwarz.
- `pages/weather/icons.html` (mein Vorschlag, in Runde 4 noch mit den alten Werten gezeigt):
  Das feste Gelb `#ffd700` (Sonne, Blitz) und das feste Blau `#5aa0ff` (Regen) werden auf das
  neue Gelb und Blau der Palette gesetzt, damit Regenstriche und Regen-Prozente dasselbe
  Blau haben. Die Grautöne von Wolken und Nebel und das Weiß vom Schnee bleiben, wie Robin
  sie in Runde 4 auf Schwarz gesehen hat.
- Uhr, Home Assistant, Drucker, Fehlerbild und der Rest der Wetter-Seite: nur
  Farbvariablen, keine eigene Änderung.

## Entschieden: Kodierung (`encode_jpeg` in `server/glancebox/render.py`)

Robin wollte „maximale Details pro Bild“. Die genaue Regel ist mein Vorschlag:

1. Immer Baseline, `optimize=True`, wie heute.
2. Mit voller Farbauflösung (4:4:4) die höchste Qualität zwischen 40 und 95 suchen, deren
   Datei höchstens `MAX_JPEG_BYTES` groß ist (Intervallhalbierung über ganze Qualitätsstufen;
   das Ergebnis wird am Ende gegen das Limit geprüft).
3. Erreicht 4:4:4 nicht mindestens Qualität 75, dieselbe Suche mit 4:2:0 machen und deren
   Ergebnis nehmen. Das betrifft nur sehr unruhige Bilder (Fotos auf `url`-Seiten), bei
   denen grobe Blöcke mehr stören als halbe Farbauflösung.
4. Passt auch 4:2:0 bei Qualität 40 nicht, `RenderError` wie heute.

Warum Obergrenze 95: Darüber wächst die Datei stark, ohne dass man es auf dem Panel sieht.
Im Test lagen die eingebauten Seiten mit 4:4:4 bei Qualität 90 bis 96 und 17 bis 24 KB.
Bilder werden damit etwa doppelt so groß wie heute; das Gerät holt unveränderte Bilder
ohnehin nicht erneut (ETag).

## Dem Bauenden überlassen

- Aufbau der Suche und ihrer Tests (zum Beispiel: flaches Bild erreicht 95 mit 4:4:4,
  Rauschbild fällt auf 4:2:0 oder wirft, Ergebnis nie über dem Limit, Ausgabe ist Baseline).
- Anpassen der Tests, die alte Farbwerte prüfen (`pages/energy/test_energy.py`,
  `pages/ai/test_ai.py`, `server/tests/test_anim.py` und was sonst auffällt).
- Vorschaubilder in `docs/img/templates/` mit `tools/render_previews.py` neu erzeugen.
- Doku nachziehen, Deutsch und Englisch gleich (`tools/check_docs_parity.py`): Stellen, die
  Qualität, Bildgröße, den „dunklen Hintergrund“ oder Farbwerte nennen (README beider
  Sprachen, `docs/*/writing-pages.md`, Vorlagen-Katalog, Seiten-READMEs).
- `CHANGELOG.md`: Abschnitt für 0.9.0, mit dem Hinweis, dass eigene Seiten mit
  Farbvariablen ihr Aussehen ändern.

## Nicht Teil der Umsetzung

Version hochsetzen, Tag, Release und das Einspielen auf dem Heimserver folgen danach nach
`docs/RELEASING.md` und nur mit Robins Freigabe. Die Firmware ändert sich nicht.

## Abnahme

- Alle Tests und die Doku-Prüfung grün.
- Die neu gerenderten Vorschaubilder zeigen schwarzen Hintergrund und die neuen Farben.
- Nach dem Einspielen auf dem Heimserver: Robins Seiten (`bahn`, `kuma`, `ai`) sehen auf dem
  Display aus wie in Testrunde 4, das Gerät meldet keine Dekodierfehler.
