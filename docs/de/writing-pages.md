# Eigene Seiten schreiben

Es gibt zwei Wege, eigene Inhalte aufs Display zu bringen: Du richtest den Server auf eine Webseite (`url`-Seite), oder du schreibst einen kleinen Seitentyp aus einer Python-Datei und einem HTML-Template (Skript-Seite). Der erste Weg braucht gar keine Programmierung.

## Zwei Arten von Seiten

| | `url`-Seite | Skript-Seite |
| --- | --- | --- |
| Was du schreibst | nichts, oder eine Webseite, die du selbst betreibst | `page.py` und `template.html` |
| Geeignet für | Dashboards oder Statusseiten, die es schon gibt | Daten aus einer API, einer Datei oder einem Sensor, in deinem eigenen Layout |
| Konfiguration | `type: url` und `url: ...` | `type: <Ordnername>` |

## Der Vertrag einer Seite

Eine Skript-Seite ist ein Ordner mit zwei Dateien. Der Ordnername ist der Seitentyp:

```
pages-custom/
  mypage/
    page.py
    template.html
```

### page.py

```python
def fetch(options: dict, ctx) -> dict:
    return {"title": "Hallo", "clock": ctx.clock()}
```

- `fetch(options, ctx)` ist **Pflicht**. Es gibt ein Dict zurück. Jeder Schlüssel wird im Template zu einer Variablen. Die Funktion läuft in einem Worker-Thread (blockierende Aufrufe wie HTTP-Anfragen sind in Ordnung) und muss innerhalb von 20 Sekunden fertig sein.
- **Gib jedem Netzwerkaufruf ein Timeout mit**, zum Beispiel `requests.get(url, timeout=10)`. Besser: `from glancebox import http` und `http.get_json(url, params=..., headers=...)`. Das setzt ein Timeout von 10 Sekunden und den User-Agent `glancebox/<Version>`, wirft bei HTTP-Fehlern und gibt das geparste JSON zurück. Für ein Bild gibt es `http.get_bytes(url, max_bytes=..., headers=...)`: Es gibt `(bytes, mime)` zurück, folgt keinen Weiterleitungen und wirft `ValueError` bei einem anderen Typ als `image/png` oder `image/jpeg` und bei einem Inhalt über `max_bytes`. Die 20-Sekunden-Grenze beendet nur das Warten auf das Ergebnis: Ein hängender Aufruf hält seinen Worker-Thread belegt, und schon wenige davon können alle Skript-Seiten blockieren.
- `validate(options)` ist optional. Wirf `ValueError("...")`, um eine fehlerhafte Konfiguration abzulehnen. Der Server startet dann nicht und zeigt deine Meldung mit der Seitennummer.
- `MIN_REFRESH = 60` ist optional (eine ganze Zahl). Es legt das kleinste erlaubte `refresh` für deine Seite fest, zum Beispiel um ein Anfragelimit einzuhalten.
- `DEFAULT_REFRESH = 5` ist optional (eine ganze Zahl). Es ist das `refresh` deiner Seite, wenn der Seiteneintrag in der `config.yaml` keins setzt; ohne den Wert gilt `duration`. Liegt es unter `MIN_REFRESH`, gilt `MIN_REFRESH`.
- `LIVE_POLL = 3` ist optional (eine ganze Zahl von 2 bis 30). Solange deine Seite auf dem Display steht, fragt das Display spätestens nach so vielen Sekunden nach einem neuen Bild, damit eine Änderung schnell ankommt. Solange das Bild gleich bleibt, ist die Antwort ein kurzes „nicht geändert“. Nimm es nur für Seiten, die sich wirklich innerhalb von Sekunden ändern, wie `pet`.
- Andere `.py`-Dateien im selben Ordner kannst du mit `from .helper import etwas` importieren.

Zwei Schlüssel im Ergebnis von `fetch` sind für den Server, nicht für das Template. Beide sind optional:

- `"_next_change": <Unix-Zeit>`: Deine Daten ändern sich zu diesem Zeitpunkt auch ohne neue Eingabe, zum Beispiel wenn ein Zustand abläuft. Der Server rendert die Seite dann spätestens neu, auch wenn `refresh` noch nicht um ist. Der Zeitpunkt muss mindestens eine Sekunde in der Zukunft liegen; ein früherer wird mit einer Warnung im Log übergangen, und die Seite rendert nach ihrem normalen `refresh`. Lass den Schlüssel weg, wenn es keinen solchen Zeitpunkt gibt.
- `"_attention": True`: Deine Seite bittet darum, jetzt gezeigt zu werden. Ein Seiteneintrag mit [`takeover: true`](configuration.md#optionen-die-jede-seite-hat) wird dann anstelle der Seite gezeigt, die dran wäre, bis ein späteres Ergebnis `False` sagt oder den Schlüssel weglässt. Ohne `takeover` ändert es nichts.

Beide Schlüssel wirken erst, wenn das Bild zum selben Ergebnis fertig ist. Schlägt `fetch` oder das Rendern fehl, bittet die Seite nicht mehr darum, gezeigt zu werden, und der Server versucht es beim normalen `refresh` erneut.

Ein Wert vom falschen Typ (ein Text statt einer Zahl, eine Zahl statt `True`/`False`) wird mit einer Warnung im Log übergangen.

`options` enthält alle Schlüssel des Seiteneintrags in der `config.yaml` außer `type`, `duration`, `refresh`, `time_format` und `takeover`. `ctx` hat diese Felder:

| Feld | Bedeutung |
| --- | --- |
| `ctx.now` | die aktuelle Zeit als datetime mit der Zeitzone aus der `config.yaml` |
| `ctx.lang` | das `lang` von oberster Ebene (`de` oder `en`) |
| `ctx.timezone` | der Name der Zeitzone |
| `ctx.time_format` | `24h` oder `12h`: das eigene `time_format` der Seite, sonst das von oberster Ebene |
| `ctx.clock(when=None)` | eine Uhrzeit als Text in diesem Format, `14:05` oder `2:05 PM`; ohne `when` die aktuelle Zeit (`ctx.now`) |
| `ctx.pushed(kanal)` | die letzten Daten, die an den Server geschickt wurden, siehe [Daten, die an den Server geschickt werden](#daten-die-an-den-server-geschickt-werden) |
| `ctx.agents` | die Zustände der Sitzungen von Claude Code und Codex, die der Hook `glancebox-agent` auf dem Push-Kanal `agent` gemeldet hat, zum Beispiel `ctx.agents.state("any", ctx.now.timestamp())` → `("working", "claude")`. Nutzt `pet`; siehe `server/glancebox/agents.py`. Leer ohne Push-Eingang |

Nimm `ctx.clock()` für jede Uhrzeit, die du zeigst, dann folgt die Seite `time_format`. Bestehende Seiten, die die Zeit selbst formatieren, etwa mit `strftime("%H:%M")`, funktionieren weiter und bleiben einfach bei 24 Stunden. Dauern wie „in 2:13“ sind keine Uhrzeiten; formatiere sie selbst.

Wirft `fetch` einen Fehler, behält die Seite bis zu 10 Minuten ihr letztes gutes Bild, und der Fehler erscheint im Log und auf der Vorschauseite. Ein Fehler in `page.py` beim Laden (ein Tippfehler) stoppt den Server beim Start mit einer klaren Meldung.

Eine Seite kann den Fehler stattdessen abfangen und Daten für ein Bild zurückgeben, das ihn anzeigt. Die eingebaute Seite `bahn` macht das absichtlich: Ist DBF nicht erreichbar, zeigt sie sofort „Keine Daten“, statt ihr letztes Bild zu behalten, denn 10 Minuten alte Abfahrtsminuten wären falsch.

### template.html

Ein Jinja2-Template. Erweitere `base.html`. Es richtet die 240x240-Fläche, den schwarzen Hintergrund, die mitgelieferten DejaVu-Schriften (mit Umlauten) und diese CSS-Variablen ein: `--bg`, `--header-bg`, `--fg`, `--muted`, `--divider`, `--orange`, `--red`, `--yellow`, `--green`, `--blue`, `--header-alert`.

```html
{% extends "base.html" %}
{% block head %}<style>h1{font-size:28px;margin:20px}</style>{% endblock %}
{% block body %}<h1>{{ title }}</h1>{% endblock %}
```

Werte werden automatisch HTML-maskiert. Die Fläche ist genau 240x240 Pixel groß und nichts scrollt, was nicht passt, wird abgeschnitten. Beim SmallTV Ultra verdeckt das Gehäuse die untersten etwa 6 Pixelreihen. Lass deshalb unten mindestens 8 px frei. Die Schriften heißen „DejaVu Sans“ und „DejaVu Sans Condensed“ (normal und fett). Die schmale Variante bringt mehr Zeichen in eine Zeile.

## Bausteine

`base.html` bringt außerdem fertige Teile für das übliche Aussehen mit. Importiere die Makros in deinem Template:

```html
{% extends "base.html" %}
{% import "ui.html" as ui %}
{% block body %}
{{ ui.header("Server", clock, alert=False) }}
<div style="position:absolute;top:50px;left:7px;right:7px">{{ ui.bar(82, "82 %") }}</div>
{% endblock %}
```

- `ui.header(title, clock, alert=False)`: die 34 px hohe Titelleiste mit dem Titel links und der Uhr rechts. `clock` ist der Text aus `ctx.clock()`, den `fetch` zurückgibt (wie im Beispiel `page.py` oben). `alert=True` färbt sie rot (`--header-alert`).
- `ui.clock(text)`: eine Uhrzeit; ein ` AM` / ` PM` am Ende wird zu einem kleinen Zusatz, jeder andere Text bleibt, wie er ist. `ui.header` nutzt es für seine Uhr.
- `ui.notice(message, sub=None, tone="muted")`: eine zentrierte Meldung unter der Titelleiste. `tone` ist `muted`, `warn` (orange) oder `bad` (rot).
- `ui.bar(percent, text, height=30)`: ein Balken, gefüllt bis `percent` (begrenzt auf 0 bis 100), mit `text` rechts darin. Grün unter 75 %, orange ab 75 %, rot ab 90 %.
- `ui.level(percent)`: nur der Klassenname (`ui-ok`, `ui-warn` oder `ui-bad`), um eigene Elemente einzufärben.

Neue CSS-Variablen: `--green` (`rgb(48,209,88)`), `--blue` (`rgb(64,156,255)`) und `--header-alert` (`rgb(200,25,30)`).

## Bewegte Bereiche

Eine Skript-Seite kann kleine Teile ihres Bilds bewegen: einen blinkenden Punkt, ein drehendes Icon, einen kleinen Zug. Du schreibst eine normale CSS-Animation und markierst das Element mit `data-loop`. Der Server nimmt die Animation als einige Einzelbilder auf und schickt sie einmal an das Display. Das Display legt sie in seinem Flash-Speicher ab und spielt sie in einer Endlosschleife ab. Firmware-Code schreibst du dafür nicht.

![Die Wetterseite mit bewegtem Symbol, so wie das Display sie abspielt](../img/loops/weather.gif){ width="240" }

Bewegung braucht Firmware 0.10.0 oder neuer. Ältere Firmware zeigt die Seite als Standbild, ohne Fehler.

### Einen Bereich markieren

Setze diese Attribute an das Element, das sich bewegt. Seine CSS-Animationen und die seiner Kinder bilden die Schleife.

| Attribut | Bedeutung | Standard | Erlaubt |
| --- | --- | --- | --- |
| `data-loop` | Länge der Schleife in Millisekunden | Pflicht | 80 bis 60000 |
| `data-fps` | Bilder pro Sekunde | 8 | 0,5 bis 12 |
| `data-bpp` | Farben: `4` (16 Farben) oder `8` (256 Farben) | 4 | 4 oder 8 |
| `data-scale` | Pixelgröße für Pixelkunst, eine ganze Zahl | 1 | 1 bis 8 |

Die Zahl der Bilder ist `data-loop` × `data-fps` / 1000, gerundet. Sie muss zwischen 2 und 48 liegen, und ein Bild muss zwischen 40 und 2000 ms dauern. Weitere Grenzen:

- Höchstens 4 Bereiche pro Seite.
- Ein Bereich ist mindestens 4x4 Pixel groß und liegt ganz im 240x240-Bild.
- Bereiche dürfen sich nicht überlappen.
- Mit `data-scale` müssen Breite und Höhe des Elements durch den Wert teilbar sein.

Verstößt ein Bereich gegen eine Regel, animiert ihn der Server nicht, und die Seite zeigt ihn als Standbild. Das Log nennt die Seite, den Bereich (gezählt ab 0) und den Grund, zum Beispiel `pages[2] (mypage): loop region 0 ignored: data-fps must be 0.5..12`.

### Beispiel: ein blinkender Punkt

Es nutzt die `page.py` aus dem Abschnitt oben, die `title` zurückgibt.

`template.html`:

```html
{% extends "base.html" %}
{% block head %}<style>
.box{position:absolute;left:104px;top:104px;width:32px;height:32px;background:var(--bg)}
.dot{position:absolute;left:6px;top:6px;width:20px;height:20px;border-radius:50%;
     background:var(--green);animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
</style>{% endblock %}
{% block body %}
<h1 style="margin:20px;font-size:28px">{{ title }}</h1>
<div class="box" data-loop="1000" data-fps="2"><div class="dot"></div></div>
{% endblock %}
```

Die Schleife ist 1000 ms lang mit 2 Bildern pro Sekunde, hat also 2 Bilder: Punkt an, Punkt aus. Die Box hat einen eigenen Hintergrund, damit nichts anderes von der Seite hineinragt. Der Titel gehört nicht zur Schleife und darf sich beliebig ändern.

### Regeln für eine gute Schleife

- **Aufgenommen werden nur CSS-Animationen** (`animation` mit `@keyframes`). JavaScript, das die Seite mit einem Timer ändert, wird nicht aufgenommen.
- **Das Bild zum Zeitpunkt 0 ist das Standbild.** Der Server hält alle Animationen an ihrem Anfang an und macht das normale Bild. Genau das zeigt ältere Firmware, und neue Firmware zeigt es, bis die Schleife bereit ist. Der Anfang sollte also auch allein gut aussehen.
- **Lass die Animation innerhalb von `data-loop` wiederholen.** Ihre Dauer sollte `data-loop` sein oder `data-loop` glatt teilen, sonst springt die Schleife am Ende. Animationen außerhalb eines markierten Bereichs bleiben an ihrem Anfang stehen.
- **Der Bereich ist ein Rechteck des Bildschirms.** Alles in der Box des Elements gehört zur Schleife, auch was dahinter liegt oder hineinragt. Gib dem Element einen eigenen Hintergrund wie im Beispiel.
- **Keine wechselnden Daten im Bereich.** Setze keine Uhrzeit, keinen Messwert und keinen Namen in einen Bereich und lass nichts davon in seine Box ragen. Jeder neue Inhalt ist eine neue Datei auf dem Display, geschrieben in seinen Flash-Speicher. Um den Flash zu schonen, hört der Server auf, eine Seite zu animieren, die mehr als 30 verschiedene Schleifen in 24 Stunden erzeugt. Er schickt für diese Seite dann nur noch Standbilder, bis der Tag um ist, und schreibt `loops dropped: too many new animations today` ins Log. Gleicher Inhalt ergibt immer dieselbe Datei, auch nach einem Neustart des Servers.
- **Halte Bereiche klein.** Die Daten aller Bereiche einer Seite müssen in 160 000 Bytes (etwa 160 kB) passen. Ein Bereich braucht etwa `Bilder × Höhe × Breite × bpp / 8` Bytes, dazu 32 Bytes (4 bpp) oder 512 Bytes (8 bpp) für seine Farben. Mit `data-scale` teilst du Breite und Höhe vorher durch den Wert. Ein Wetter-Icon mit 70x56 Pixeln, 16 Bildern und 8 bpp braucht etwa 63 kB. Der Punkt oben braucht etwa 1 kB. Ein größerer Bereich braucht auch beim ersten Mal länger zum Laden.
- **Nimm `data-scale` für Pixelkunst.** Mit `data-scale="4"` behält der Server nur jedes vierte Pixel in beide Richtungen, und das Display macht daraus wieder je einen 4x4-Block. Zeichne deine Grafik so, dass jedes Grafik-Pixel genau 4x4 Bildschirm-Pixel groß ist (`image-rendering: pixelated`). Die Eule der Seite `pet` (128x128 Pixel) braucht so etwa 6 kB statt etwa 98 kB.
- **Nimm `data-bpp="8"` nur, wenn 16 Farben nicht reichen**, zum Beispiel für weiche Kanten. Es verdoppelt die Größe.

### Was das Display macht

Wird eine Seite mit einer neuen Schleife zum ersten Mal gezeigt, zeichnet das Display das Standbild und lädt danach die Schleife (bis etwa 160 kB). In dieser Zeit steht das Bild still, und die eigene Webseite des Displays antwortet nicht, meist ein bis zwei Sekunden lang, höchstens etwa 20. Danach spielt das Display die Schleife aus seinem Flash-Speicher ab. Es behält bis zu 8 Schleifen und höchstens 600 kB für die ganze Playlist; ist kein Platz mehr, wird die am längsten nicht benutzte gelöscht. Mit mehr Schleifen in der Playlist müsste es sie immer wieder laden, deshalb schreibt es höchstens 12 Downloads pro Stunde in seinen Flash und zeigt darüber hinaus Standbilder. Schlägt das Laden fehl, bleibt das Standbild, und das Display versucht es frühestens nach 30 Sekunden wieder; jeder weitere Fehlschlag verdoppelt die Wartezeit, bis zu 30 Minuten.

Die Geräteseite `/status` zeigt die Schleifen: `loop_active` (Bereiche, die gerade laufen), `loop_cache_files`, `fs_free` (freier Flash in Bytes), `loop_fetch_fails`, `loop_writes_hour` (Downloads, die in der letzten Stunde in den Flash geschrieben wurden, höchstens 12), `loop_last_fetch_ms` und unter `loops` die letzten Schleifen mit Größe, Bildern, Zeichenzeit (`draw_avg_us`, `draw_max_us`) und verspäteten Bildern (`late`: wie oft ein Bild zu spät kam und die nächsten übersprungen wurden, damit das Tempo bleibt).

Mit `animations: false` in der `config.yaml` schaltest du alle Schleifen ab (siehe [Konfiguration](configuration.md)). Das Display zeigt dann nur Standbilder. `url`-Seiten und die Seite `energy` bekommen keine Schleifen; die laufenden Pfeile der Seite `energy` arbeiten anders und haben ihre eigene Option `animate`. Die Vorschau auf der Webseite des Servers zeigt das Standbild.

### Vorschau einer Schleife

In einer Kopie des Repositorys rendert `tools/loop_sim.py` Seiten als animiertes PNG, so wie das Display sie abspielen würde, und gibt die Größe jeder Schleife aus:

```sh
server/.venv/bin/python tools/loop_sim.py /tmp/loops clock weather
```

Es rendert die Beispiele aus `tools/render_previews.py` (alle, wenn du keinen Namen angibst). Um deine eigene Seite dort zu testen, lege ihren Ordner in `pages/` und trage ein Beispiel mit Testdaten in `SAMPLES` in dieser Datei ein.

## Daten, die an den Server geschickt werden

Manche Daten kann der Server nicht selbst abholen, weil es sie nur auf einem anderen Rechner gibt. Dieser Rechner kann sie stattdessen an den Server schicken, und deine Seite liest die jeweils letzte Sendung. Das ist nur für dein Heimnetz (LAN) gedacht.

Lege in `page.py` fest, welche Kanäle deine Seite liest und welche JSON-Schlüssel der obersten Ebene der Server behält:

```python
PUSH_KEYS = {"claude": ("rate_limits",)}


def fetch(options, ctx):
    pushed = ctx.pushed("claude")
    if pushed is None:
        return {"text": "Noch keine Daten"}
    return {"text": str(pushed.data["rate_limits"]), "at": pushed.received_at}
```

- `PUSH_KEYS` ordnet jedem Kanalnamen ein Tupel von Schlüsselnamen zu. Kanalnamen passen auf `^[a-z0-9_-]{1,32}$`. Ein fehlerhaftes `PUSH_KEYS` stoppt den Server beim Start mit einer klaren Meldung.
- `ctx.pushed(kanal)` gibt die letzte Sendung zurück, oder `None`, wenn seit dem Start des Servers nichts angekommen ist. `.data` ist ein Dict mit nur den angegebenen Schlüsseln. `.received_at` ist der Zeitpunkt des Eingangs in Sekunden seit der Epoche (Unix-Zeit).
- Alle anderen Schlüssel einer Sendung werden verworfen. Nichts wird auf die Festplatte geschrieben: Die Daten liegen nur im Arbeitsspeicher und sind nach einem Neustart weg.
- Eine Sendung, die einen der Schlüssel ändert, die dein Seitentyp für diesen Kanal angibt, rendert die Seite innerhalb von etwa einer Sekunde neu, höchstens einmal alle 2 Sekunden je Seite und nie früher als `MIN_REFRESH` nach ihrem letzten Rendern. Eine Sendung mit denselben Werten wie zuvor rendert nichts. Gibt dein Typ für den Kanal keine Schlüssel an (`()`), zählt jede Sendung, denn ihre Ankunft ist schon die Nachricht. Das Display bekommt das neue Bild trotzdem erst, wenn es das nächste Mal fragt; nimm `LIVE_POLL`, wenn das innerhalb von Sekunden passieren soll. Ohne Sendung übernimmt die Seite neue Daten bei ihrem nächsten `refresh`. Seiten, die nur Sendungen lesen, brauchen kein Netz, daher ist `refresh: 30` günstig und empfohlen.

Der Endpunkt ist aus, bis du `push_key` setzt (siehe [Konfiguration](configuration.md)). Leg den Schlüssel in `.env` neben `docker-compose.yml` ab und verweise in der `config.yaml` darauf:

```
# .env
GLANCEBOX_PUSH_KEY=<mindestens 16 Zeichen, z. B. aus openssl rand -hex 24>
```

```yaml
push_key: ${GLANCEBOX_PUSH_KEY}
```

Dann schickt ein Rechner in deinem Heimnetz die Daten so:

```sh
curl -X POST "http://192.168.1.20:8080/api/v1/push/claude" \
  -H "Authorization: Bearer $GLANCEBOX_PUSH_KEY" \
  -H "Content-Type: application/json" \
  -d '{"rate_limits": {"five_hour": {"used_percentage": 12}}}'
```

| Status | Bedeutung |
| --- | --- |
| 204 | gespeichert |
| 404 | kein `push_key` gesetzt, oder keine Seite gibt diesen Kanal an |
| 401 | `Authorization: Bearer <Schlüssel>` fehlt oder ist falsch |
| 413 | Inhalt größer als 65 536 Byte |
| 422 | Inhalt ist kein JSON-Objekt |

Lass den Server in deinem Heimnetz. Der Endpunkt ist nur durch den Schlüssel geschützt und nicht dafür gedacht, aus dem Internet erreichbar zu sein. Der Server schreibt weder den Inhalt noch den Schlüssel ins Log.

## Beispiel: die Seite clock

Die mitgelieferte Seite `clock` ist das kleinste sinnvolle Beispiel (`pages/clock/`). Ihre `page.py` macht drei Dinge:

1. `validate` lehnt jede andere `lang` als `de` oder `en` ab.
2. `fetch` nimmt die Sprache (die eigene Option `lang` der Seite oder die von oberster Ebene), holt die Uhrzeit aus `ctx.clock()`, trennt ein AM/PM am Ende mit `split_suffix` aus `glancebox.timefmt` ab, formatiert das Datum aus `ctx.now` und gibt `{"time": "14:05", "ampm": "", "weekday": "Dienstag", "date": "14.11.2026"}` zurück (bei 12 Stunden `"time": "2:05", "ampm": "PM"`).
3. Mehr nicht: kein Netzwerk, kein Zustand.

Ihr `template.html` erweitert `base.html` und nutzt `{{ time }}`, `{{ ampm }}`, `{{ weekday }}` und `{{ date }}`, zentriert in der 240x240-Fläche mit einer großen, fetten Uhrzeit. Kopiere sie und ändere sie ab:

```sh
mkdir -p pages-custom
cp -r pages/clock pages-custom/mypage
```

Bearbeite `pages-custom/mypage/page.py` und `template.html`, trage die Seite in die `config.yaml` ein:

```yaml
pages:
  - type: mypage
    refresh: 30
```

und starte mit `docker compose restart` neu. Eine Seite in `pages-custom` mit dem Namen einer mitgelieferten Seite (`clock`, `bahn`) ersetzt die mitgelieferte.

## Die url-Seite und ihre Tipps

```yaml
- type: url
  url: http://homeserver.lan/status-240
  wait_for: "#ready"
```

Der Server lädt die Adresse in einem Headless-Chromium mit einem Fenster von genau **240x240 Pixeln** und Skalierungsfaktor 1 und macht einen Screenshot. Deshalb:

- **Gestalte für 240x240.** Eine auf diese Größe geschrumpfte Desktop-Seite ist unlesbar. Baue eine Seite extra fürs Display: große Schrift (mindestens 18 px), wenige Elemente, hoher Kontrast, keine Scrollbalken. Nutze `html, body { width: 240px; height: 240px; overflow: hidden; }`.
- **Nimm einen rein schwarzen Hintergrund.** Auf dem Panel sehen Seiten mit reinem Schwarz am besten aus (`#000`, auf Vorlagen-Seiten `var(--bg)`), denn sehr dunkle Farben zeigt das Panel als grauen Schleier.
- **Nutze `wait_for`**, wenn sich die Seite per JavaScript füllt. Gib dem fertigen Inhalt ein Element (zum Beispiel `<div id="ready">`) und setze `wait_for: "#ready"`. Nimm `wait_ms` nur für eine feste Extra-Pause, zum Beispiel bei einer Animation.
- **Halte das Bild einfach.** Ein Bild muss als JPEG in 24 576 Bytes passen. Flächen und einfacher Text lassen sich sehr gut komprimieren, Fotos und feine Farbverläufe schlecht. Muss der Server die Qualität stark senken, wird Text unscharf.
- **Der Server muss die Adresse aus dem Container heraus erreichen.** Nimm die LAN-Adresse oder den Namen, nicht `localhost`.
- **Keine Anmeldeseiten.** Der Browser des Servers hat keine gespeicherten Anmeldungen. Eine Seite mit Anmeldung zeigt die Anmeldung. Baue eine schreibgeschützte Seite fürs Display, und stelle sie nicht ins Internet, denn das Display-Bild wird ohne jedes Passwort ausgeliefert.
- Jede Aktualisierung lädt die Seite neu, also bedeutet `refresh: 30` alle 30 Sekunden eine Anfrage an deine Seite.

Manche Ziele sind für alles gesperrt, was der Browser lädt, bei `url`-Seiten wie bei Vorlagen-Seiten: die internen Namen von Home Assistant (`supervisor`, `hassio`, `homeassistant`, `observer`, jeder Name, der auf `.local.hass.io` endet), `localhost` und jeder Name, der auf `.localhost` endet, und die Adressen `0.0.0.0/8`, `127.0.0.0/8`, `169.254.0.0/16`, `172.30.32.0/23` und `fd0c:ac1e:2100::/48` (das Add-on-Netz), `172.30.232.0/23` (das Docker-Netz von Home Assistant OS), `::`, `::1` und `fe80::/10`. Adressen in deinem eigenen LAN, auch die LAN-Adresse deines Home-Assistant-Rechners, bleiben erreichbar. Der gesamte Verkehr einer Seite, auch Weiterleitungen und WebSockets, läuft über einen kleinen filternden Proxy im Server. Er prüft den Namen und jede Adresse, in die der Name aufgelöst wird, und verbindet nur zu der Adresse, die er geprüft hat. Ein öffentlicher Name, der auf eine interne Adresse zeigt, wird also ebenfalls abgewiesen. Eine abgewiesene Anfrage der Seite scheitert wie bei einem nicht erreichbaren Server (ein Bild bleibt leer), und im Log steht `page request blocked: <host>`. Wird die Adresse einer `url`-Seite selbst abgewiesen oder ist sie nicht erreichbar, schlägt die Aktualisierung fehl, und das Display behält das letzte gute Bild. Eine Ausnahme: Eine `url`-Seite darf alles von ihrem eigenen Host laden, `url: http://homeassistant:8123/...` funktioniert also weiter samt eigenen Bildern und Skripten. Ist dieser Host ein Name mit Punkt (keine IP-Adresse und keiner der internen Namen oben), werden die Adressen, in die er aufgelöst wird, trotzdem geprüft. Ein Name, der auf `127.0.0.1` zeigt, öffnet also nicht den Loopback. Ein Name ohne Punkt, etwa der Hostname eines anderen Add-ons (`a0d7b954-grafana`, `core-mosquitto`), wird nicht nach Adresse geprüft, eine `url`-Seite kann also ein anderes Add-on zeigen.

## Vorschau im Browser

Öffne `http://<server>:8080/`. Dort siehst du jede Seite deiner Playlist als 240x240-Bild mit Alter und letztem Fehler, und die Seite aktualisiert sich alle 30 Sekunden selbst. Starte nach einer Änderung an `page.py` oder `template.html` den Server neu (`docker compose restart`) und lade die Seite neu. Erscheint deine Seite nicht als Bild, sagt dir der Fehlertext darunter, warum. Die Einzelheiten stehen in `docker compose logs`.

## Der Befehl render

Um eine Seite ohne Display auszuprobieren, rendere eine Seite einmal in eine Datei:

```sh
docker compose exec glancebox python -m glancebox render 0 -o /tmp/page0.png
docker compose cp glancebox:/tmp/page0.png .
```

`0` ist die Nummer der Seite in `pages:` (ab 0 gezählt). Die Ausgabe ist ein PNG, wenn der Name auf `.png` endet, sonst ein JPEG, genau so, wie es das Display bekäme. Der Befehl nutzt die Konfiguration des laufenden Servers (`--config` wählt eine andere Datei) und endet mit einer Fehlermeldung, wenn Konfiguration oder Rendern scheitern. Außerhalb von Docker installierst du den Server (`pip install -e server` in einer Python-3.12-Umgebung mit dem Chromium von Playwright) und führst `python -m glancebox render 0 -o page0.png --config config.yaml` aus.
