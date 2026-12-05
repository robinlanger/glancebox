# pet

![Vorschau der Seite pet, während Claude arbeitet](../../img/templates/pet.png)
![Vorschau der Seite pet, während Claude schläft](../../img/templates/pet-sleeping.png)

## Was sie zeigt

Eine kleine Pixel-Eule, die zeigt, ob Claude Code auf deinem Rechner gerade arbeitet.

- **Arbeitet:** Die Eule sitzt an einem Laptop, schlägt beim Tippen mit den Flügeln, schaut nach links und rechts und blinzelt. Darunter steht `Claude arbeitet`.
- **Schläft:** Die Eule hat die Augen zu, atmet langsam, und neben ihr steigt ein `z` auf. Darunter steht `Claude schläft`.

Auf Displays, die Animationen abspielen (Firmware mit animierten Bereichen), bewegt sich die Eule mit 6 Bildern pro Sekunde; ältere Firmware zeigt ein Standbild von ihr. Mit [`animations: false`](../configuration.md) steht sie ebenfalls still.

**So entscheidet `auto`:** Die Eule arbeitet, solange die letzte Meldung von Claude Code vor weniger als drei Minuten beim Server angekommen ist, sonst schläft sie. Sie richtet sich nach den Meldungen des Nutzungs-Hooks, deshalb kann sie bis zu drei Minuten weitertippen, nachdem Claude aufgehört hat. Bei einer langen Antwort ganz ohne Werkzeugaufruf kann der Hook länger als drei Minuten still bleiben, dann schläft die Eule zu früh ein. Sie braucht den Claude-Nutzungs-Hook der Seite `ai` (oder deren Statuszeilen-Skript, das dieselben Meldungen schickt).

## Was du brauchst

- Für `state: auto`: [Claude Code](https://code.claude.com/docs) auf einem Rechner im selben Heimnetz, mit eingerichtetem Nutzungs-Hook oder Statuszeilen-Skript der [Seite ai](ai.md#einrichtung), und einen `push_key` am Server. Eine `ai`-Seite in der Playlist brauchst du nicht, nur das Skript.
- Für `state: working` oder `state: sleeping`: nichts. Die Seite zeigt dann immer dieselbe Eule.

## Beispiel

```yaml
- type: pet
  state: auto
  scale: 4
  lang: de
```

## Optionen

| Schlüssel | Standard | Bedeutung |
| --- | --- | --- |
| `state` | `auto` | `auto` entscheidet nach den Meldungen von Claude Code (siehe oben). `working` oder `sleeping` zeigen immer diese Eule, zum Beispiel zum Ausprobieren. |
| `scale` | `4` | Größe eines Eulen-Pixels auf dem Bildschirm, eine ganze Zahl von `3` bis `6`. Die Eule ist 32 Pixel breit, mit `4` also 128 px, mit `6` 192 px. |
| `lang` | oberstes `lang` | `de` oder `en`. Sprache der Zeile unter der Eule. |
| `duration` | `interval` | Wie viele Sekunden die Seite auf dem Display bleibt. |
| `refresh` | `30` | Wie oft die Seite nach den Meldungen von Claude Code schaut. Ein neues Bild entsteht nur, wenn sich der Zustand ändert. |

`duration` und `refresh` gelten für jede Seite, siehe [Server-Konfiguration](../configuration.md#optionen-die-jede-seite-hat).

## Einrichtung

1. Richte den Hook oder das Statuszeilen-Skript ein, wie unter [ai: Einrichtung](ai.md#einrichtung) beschrieben, einschließlich `push_key`.
2. Füge das Beispiel oben in die Liste `pages:` der `config.yaml` ein.
3. Starte den Server neu: `docker compose restart`.
4. Frag Claude Code etwas. Nach etwa einer Minute, sobald Claude geantwortet oder ein Werkzeug benutzt hat, fängt die Eule an zu tippen.

## Datenschutz & Sicherheit

Die Seite stellt keine Netzwerkanfragen. Von jeder Meldung, die Claude Code schickt, nutzt sie nur die Uhrzeit, zu der sie ankam; der Server hält die Meldung nur im Arbeitsspeicher, nie auf der Festplatte. Der Push-Endpunkt ist durch den `push_key` geschützt und nur für dein Heimnetz gedacht.

## Wenn etwas nicht stimmt

- **Die Eule schläft immer:** Prüfe, ob der Hook oder das Statuszeilen-Skript den Server erreicht, wie unter [ai: Wenn etwas nicht stimmt](ai.md#wenn-etwas-nicht-stimmt) beschrieben. Ohne `push_key` nimmt der Server keine Meldungen an.
- **Die Eule tippt weiter, obwohl Claude fertig ist:** Das ist bis zu drei Minuten lang so gewollt, siehe „So entscheidet `auto`“ oben.
- **Die Eule bewegt sich nicht:** Deine Firmware spielt noch keine Animationen ab, oder `animations: false` ist gesetzt.
- **Der Server startet nicht und meldet `state must be one of: auto, working, sleeping`:** Es gibt nur diese drei Werte.
- **Der Server startet nicht und meldet `scale must be a whole number from 3 to 6`:** Schreib die Zahl ohne Anführungszeichen, zum Beispiel `scale: 5`.
- **Der Server startet nicht und meldet `unknown key ...`:** Die Seite kennt nur `state`, `scale` und `lang` (dazu `duration`, `refresh` und `time_format`, die jede Seite hat). Prüfe die Schreibweise und entferne ein übrig gebliebenes `fps`.
