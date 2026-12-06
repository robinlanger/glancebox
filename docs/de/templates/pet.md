# pet

![Vorschau der Seite pet, während Claude arbeitet](../../img/loops/pet.gif)
![Vorschau der Seite pet, während Claude dich braucht](../../img/loops/pet-waiting.gif)
![Vorschau der Seite pet, wenn Claude fertig ist](../../img/loops/pet-done.gif)
![Vorschau der Seite pet, während Claude schläft](../../img/loops/pet-sleeping.gif)

## Was sie zeigt

Eine kleine Pixel-Eule, die zeigt, was Claude Code oder OpenAI Codex auf deinem Rechner gerade tut.

- **Arbeitet:** Die Eule sitzt an einem Laptop, schlägt beim Tippen mit den Flügeln, schaut nach links und rechts und blinzelt. Darunter steht `Claude arbeitet`.
- **Braucht dich:** Die Eule winkt mit einem Flügel, daneben blinkt ein rotes `!`. Darunter steht `Claude braucht dich`. Der Agent wartet auf deine Freigabe oder hat dir eine Frage gestellt.
- **Fertig:** Die Eule schaut zufrieden und atmet langsam, daneben wird alle zwei Sekunden ein grüner Haken neu gezeichnet. Darunter steht `Claude ist fertig`. Das dauert eine Minute, nachdem der Agent fertig ist; dann schläft die Eule ein.
- **Schläft:** Die Eule hat die Augen zu, atmet langsam, und neben ihr steigt ein `z` auf. Darunter steht `Claude schläft`.

Wenn Codex den Zustand bestimmt, steht im Text `Codex` statt `Claude`.

Auf Displays, die Animationen abspielen (Firmware mit animierten Bereichen), bewegt sich die Eule mit 6 Bildern pro Sekunde; ältere Firmware zeigt ein Standbild von ihr. Mit [`animations: false`](../configuration.md) steht sie ebenfalls still.

**So entscheidet `auto`:** Es gibt zwei Wege, je nachdem, welches Skript auf deinem Rechner Meldungen schickt.

- **Mit dem Agent-Hook** (`glancebox-agent`, neu in 0.10.1, siehe [Einrichtung](#einrichtung)): Claude Code oder Codex meldet jeden Wechsel sofort: einen neuen Prompt, einen Werkzeugschritt, eine Frage an dich, das Ende einer Antwort. Jede Sitzung zählt für sich, und die Eule zeigt den dringendsten Zustand von allen: braucht dich vor arbeitet vor fertig vor schläft. Der Name unter der Eule ist der Agent der Sitzung, die entscheidet. Eine Sitzung gilt nach ihrer letzten Meldung 10 Minuten lang als arbeitend, 30 Minuten als „braucht dich“ und 1 Minute als fertig; danach zählt sie nicht mehr. Eine beendete Sitzung fällt sofort heraus. Die Eule wechselt innerhalb weniger Sekunden: Der Server zeichnet die Seite neu, sobald eine Meldung ankommt, und solange die Seite auf dem Display steht, fragt das Display alle 3 Sekunden nach einem neuen Bild. Solange sich nichts ändert, ist die Antwort ein kurzes „nicht geändert“.
- **Ohne Agent-Hook:** Es gilt die alte Regel aus 0.10.0. Die Eule arbeitet, solange die letzte Meldung des Claude-Nutzungs-Hooks oder Statuszeilen-Skripts der [Seite ai](ai.md#einrichtung) vor weniger als drei Minuten beim Server angekommen ist, sonst schläft sie. Sie kennt nur arbeitet und schläft. Sie kann bis zu drei Minuten weitertippen, nachdem Claude aufgehört hat, und bei einer langen Antwort ganz ohne Werkzeugaufruf zu früh einschlafen.

Sobald der Agent-Hook in den letzten 12 Stunden gemeldet hat, zählt nur noch der Agent-Hook. Mit `agent: codex` gilt die alte Regel nicht: Ohne Agent-Hook schläft die Eule dort immer. Der Server hält die Meldungen nur im Arbeitsspeicher. Nach einem Neustart schläft die Eule, bis die nächste Meldung ankommt.

## Was du brauchst

- Für `state: auto`: Claude Code oder Codex auf einem Rechner im selben Heimnetz und einen `push_key` am Server. Auf diesem Rechner entweder den Agent-Hook (empfohlen, siehe [Einrichtung](#einrichtung)) oder den Nutzungs-Hook oder das Statuszeilen-Skript der [Seite ai](ai.md#einrichtung). Eine `ai`-Seite in der Playlist brauchst du nicht, nur das Skript.
- `curl` auf diesem Rechner (macOS und Linux haben es). Unter Windows reicht PowerShell.
- Für einen festen `state` (`working`, `waiting`, `done`, `sleeping`): nichts. Die Seite zeigt dann immer dieselbe Eule.

## Beispiel

```yaml
- type: pet
  state: auto
  agent: any
  scale: 4
  lang: de
```

**In einer gemischten Wiedergabe** steht die Eule nur auf dem Display, wenn sie dran ist. Mit `takeover: true` kommt sie von selbst nach vorn, solange der Agent dich braucht (höchstens 5 Minuten am Stück) und in den ersten 20 Sekunden, nachdem der Agent fertig ist:

```yaml
pages:
  - type: clock
  - type: weather
    location: Berlin
  - type: pet
    takeover: true
```

`takeover` wirkt nur mit `state: auto`. Solange eine Seite `takeover: true` hat, fragt das Display auf jeder Seite spätestens alle 5 Sekunden nach einem neuen Bild, damit der Wechsel schnell ankommt. Die meisten dieser Antworten sind ein kurzes „nicht geändert“. Mehr zu `takeover` in der [Server-Konfiguration](../configuration.md#optionen-die-jede-seite-hat).

## Optionen

| Schlüssel | Standard | Bedeutung |
| --- | --- | --- |
| `state` | `auto` | `auto` entscheidet nach den Meldungen von Claude Code oder Codex (siehe oben). `working`, `waiting`, `done` oder `sleeping` zeigen immer diese Eule, zum Beispiel zum Ausprobieren. |
| `agent` | `any` | Wessen Meldungen zählen: `any` (Claude Code und Codex), `claude` oder `codex`. Bei festem `state` ändert es nur den Namen: `codex` sagt `Codex`, die anderen `Claude`. |
| `scale` | `4` | Größe eines Eulen-Pixels auf dem Bildschirm, eine ganze Zahl von `3` bis `6`. Die Eule ist 32 Pixel breit, mit `4` also 128 px, mit `6` 192 px. |
| `lang` | oberstes `lang` | `de` oder `en`. Sprache der Zeile unter der Eule. |
| `takeover` | `false` | `true` zeigt die Seite vor den anderen, solange der Agent dich braucht und gleich nachdem er fertig ist (siehe [Beispiel](#beispiel)). |
| `duration` | `interval` | Wie viele Sekunden die Seite auf dem Display bleibt. |
| `refresh` | `30` | Wie oft die Seite nach den Meldungen schaut, wenn keine ankommt. Eine Meldung zeichnet die Seite ohnehin sofort neu. Ein neues Bild entsteht nur, wenn sich der Zustand ändert. |

`duration`, `refresh` und `takeover` gelten für jede Seite, siehe [Server-Konfiguration](../configuration.md#optionen-die-jede-seite-hat).

## Einrichtung

Zuerst brauchen Server und Rechner denselben Schlüssel. Dieser Teil ist derselbe wie bei der Seite `ai`:

1. Setze `push_key` am Server und lege `push.env` auf deinem Rechner an, wie in Schritt 1 und 3 unter [ai: Einrichtung](ai.md#claude). Wenn du den Nutzungs-Hook oder die Statuszeile schon nutzt, hast du beides schon.
2. Füge das Beispiel oben in die Liste `pages:` der `config.yaml` ein und führe `docker compose up -d` aus.

Dann richte den Agent-Hook für Claude Code, für Codex oder für beide ein. Beide nutzen dasselbe Skript, `tools/statusline/glancebox-agent.sh` (unter Windows `glancebox-agent.ps1`), mit dem Agenten als Argument.

### Claude Code

1. **Das Skript.** Unter Windows folge stattdessen [Windows](#windows). Kopiere `tools/statusline/glancebox-agent.sh` an einen Ort deiner Wahl, zum Beispiel `~/.claude/glancebox-agent.sh`, und mach es ausführbar:

   ```sh
   chmod +x ~/.claude/glancebox-agent.sh
   ```

2. **Die Hooks.** Ergänze in `~/.claude/settings.json`:

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PostToolUse": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PermissionRequest": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "PreToolUse": [
         { "matcher": "AskUserQuestion", "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "Notification": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "Stop": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "StopFailure": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ],
       "SessionEnd": [
         { "hooks": [{ "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }] }
       ]
     }
   }
   ```

   `hooks` steht auf der obersten Ebene der Datei, neben deinen anderen Einstellungen. Mit `"async": true` macht Claude Code weiter, ohne auf das Skript zu warten. Das Skript gibt ohnehin nichts aus und kehrt sofort zurück. Der Matcher `AskUserQuestion` beschränkt `PreToolUse` auf den Moment, in dem Claude dir eine Frage stellt.

3. **Neue Sitzung.** Claude Code liest Hooks beim Start einer Sitzung. Öffne eine neue Sitzung oder einen neuen Thread; eine schon offene führt das Skript nicht aus. Die Hooks wirken überall, wo Claude Code Hooks ausführt: im Terminal, in IDE-Erweiterungen, in der Desktop-App und in Apps wie T3 Code.

4. **Prüfen.** Frag Claude Code etwas. Innerhalb weniger Sekunden fängt die Eule an zu tippen, und wenige Sekunden nach der Antwort zeigt sie den Haken.

**Du hast schon den Nutzungs-Hook:** Der Nutzungs-Hook der Seite `ai` (siehe [ai: Claude Code in anderen Apps](ai.md#claude-code-in-anderen-apps)) hängt auch an `Stop` und `PostToolUse`. Schreib beide Befehle in denselben Eintrag; die anderen sechs Ereignisse bleiben wie oben:

```json
{
  "hooks": {
    "Stop": [
      {
        "hooks": [
          { "type": "command", "command": "~/.claude/glancebox-usage.sh" },
          { "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }
        ]
      }
    ],
    "PostToolUse": [
      {
        "hooks": [
          { "type": "command", "command": "~/.claude/glancebox-usage.sh" },
          { "type": "command", "async": true, "command": "~/.claude/glancebox-agent.sh claude" }
        ]
      }
    ]
  }
}
```

Die kurzen eigenen Claude-Code-Sitzungen des Nutzungs-Hooks führen deine Hooks ebenfalls aus. Der Agent-Hook erkennt sie (`GLANCEBOX_USAGE=1`) und schickt für sie nichts.

### OpenAI Codex

1. **Das Skript.** Kopiere `tools/statusline/glancebox-agent.sh` an einen Ort deiner Wahl, zum Beispiel `~/.codex/glancebox-agent.sh`, und mach es mit `chmod +x` ausführbar. Wenn du es schon für Claude Code kopiert hast, kannst du diese Kopie nehmen.

2. **Die Hooks.** Lege `~/.codex/hooks.json` an (oder ergänze sie). Schreib den vollständigen Pfad zum Skript, hier `/path/to/glancebox-agent.sh`:

   ```json
   {
     "hooks": {
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "PostToolUse": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "PermissionRequest": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "Stop": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "Interrupt": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ],
       "SessionEnd": [
         { "hooks": [{ "type": "command", "command": "/path/to/glancebox-agent.sh codex" }] }
       ]
     }
   }
   ```

3. **Hooks freigeben.** In aktuellen Codex-Versionen sind Hooks eingeschaltet, aber Codex bittet dich einmal, neue Hooks zu prüfen und ihnen zu vertrauen. Führe in der Codex-CLI `/hooks` aus und gib sie frei. Bis dahin führt Codex das Skript nicht aus.

4. **Prüfen.** Starte eine neue Codex-Sitzung und frag etwas. Die Eule sollte innerhalb weniger Sekunden tippen und nach der Antwort `Codex ist fertig` zeigen.

Codex hat hier kein Frage-Werkzeug und keine Benachrichtigungen, deshalb kommt „braucht dich“ nur von einer Freigabe-Anfrage. Wenn du Codex abbrichst, meldet es `Interrupt`, und die Eule zeigt „fertig“.

**Was getestet wurde:** Dieses Projekt hat den Codex-Hook nur mit nachgestellten Hook-Daten geprüft, noch nicht mit einem echten Codex. Lehnt deine Codex-Version einen Ereignisnamen in diesem Block ab, nimm `Interrupt` oder `SessionEnd` heraus. Die Eule verlässt sich dann auf `Stop` und die Fristen: „fertig“ nach jeder Antwort, „schläft“ nach 10 Minuten ohne Meldung. Wenn du es ausprobierst, sag uns in einem Issue, ob es funktioniert.

### Windows

1. Lege `%APPDATA%\glancebox\push.env` mit denselben zwei Zeilen an wie in Schritt 3 unter [ai: Einrichtung](ai.md#claude).
2. Kopiere `tools\statusline\glancebox-agent.ps1`, zum Beispiel nach `%USERPROFILE%\.claude\`.
3. Nimm die JSON-Blöcke oben für `%USERPROFILE%\.claude\settings.json` oder `%USERPROFILE%\.codex\hooks.json`, mit diesem Befehl in jedem Eintrag statt des `.sh`-Skripts:

   ```
   powershell -NoProfile -ExecutionPolicy Bypass -File C:/Users/<du>/.claude/glancebox-agent.ps1 claude
   ```

   Für Codex schreib am Ende `codex` statt `claude`. Schreib den Pfad mit Schrägstrichen `/`: Claude Code führt den Befehl unter Umständen über Git Bash aus, das Backslashes verschluckt. Mit installiertem Git Bash kannst du auch das `.sh`-Skript wie unter macOS nehmen.

Das PowerShell-Skript ist unter Windows noch nicht gelaufen. Wenn du es ausprobierst, sag uns in einem Issue, ob die Eule folgt.

## Grenzen

- Nachdem du eine Freigabe erteilt hast, zeigt die Eule weiter „braucht dich“, bis das Werkzeug fertig ist. Für „Freigabe erteilt“ gibt es kein Ereignis.
- Brichst du Claude Code mit Esc ab, kommt kein Ereignis. Die Eule arbeitet weiter, bis Claude Code meldet, dass es untätig ist, oder bis 10 Minuten um sind. Codex meldet `Interrupt`.
- Laufen mehrere Werkzeuge gleichzeitig, kann das Ende des einen „braucht dich“ beenden, während der Dialog eines anderen noch offen ist.
- Ein einzelner Werkzeugschritt, der länger als 10 Minuten ohne Meldung läuft, etwa ein langer Build, lässt die Eule zu früh einschlafen.
- Steht `pet` nicht auf dem Display und ist `takeover` aus, siehst du einen Wechsel erst, wenn die Seite wieder dran ist.
- Das Nachfragen alle 3 Sekunden kann eine laufende Animation um ein Bild verzögern.
- Das Display zeigt eine Eule für alle Sitzungen. Welche Sitzung dich braucht, sagt sie nicht.
- Die Meldungen kommen nur an, solange dein Rechner im Heimnetz ist. Unterwegs schlägt das Senden still fehl.

## Datenschutz & Sicherheit

Die Seite stellt keine Netzwerkanfragen. Der Agent-Hook liest die Hook-Daten von Claude Code oder Codex auf deinem Rechner und schickt nur drei Dinge: den Agentennamen (`claude` oder `codex`), die Sitzungs-ID (nur Buchstaben, Ziffern, `_` und `-`, höchstens 64 Zeichen) und den Zustand. Kein Prompt, kein Pfad und kein Werkzeugname verlässt deinen Rechner. Er nutzt dieselbe `push.env` wie der Nutzungs-Hook und gibt den Schlüssel so an `curl` weiter, dass er nie in der Prozessliste auftaucht. Von den Meldungen des Nutzungs-Hooks nutzt die Seite nur die Uhrzeit, zu der sie ankamen.

Der Server hält die Zustände nur im Arbeitsspeicher, für höchstens 64 Sitzungen, nie auf der Festplatte. Der Push-Endpunkt ist durch den `push_key` geschützt und nur für dein Heimnetz gedacht.

## Wenn etwas nicht stimmt

- **Die Eule schläft immer:** Teste den Weg von deinem Rechner zum Server: `curl -i -X POST -H "Authorization: Bearer <der Schlüssel>" -H "Content-Type: application/json" -d '{"agent":"claude","session":"test","state":"waiting"}' http://<server>:8080/api/v1/push/agent`. `204` ist richtig, und innerhalb weniger Sekunden zeigt die Eule `Claude braucht dich` (schick dasselbe mit `"state":"end"`, um es zu löschen). `401` heißt, der Schlüssel stimmt nicht, `404` heißt, der Server hat keinen `push_key` oder läuft mit einer Version vor 0.10.1. Wenn `curl` klappt, prüfe `push.env` (beide Zeilen, keine Leerzeichen um `=`), den Pfad im Hook-Befehl, und öffne eine neue Sitzung.
- **Die Eule reagiert erst nach einer Minute oder später:** Der Agent-Hook läuft nicht, und die Seite nutzt die alte Regel mit dem Nutzungs-Hook. Richte den Agent-Hook ein wie unter [Einrichtung](#einrichtung).
- **Codex bewegt die Eule nicht:** Führe in Codex `/hooks` aus und prüfe, ob die Hooks freigegeben sind. Prüfe auch, ob der Pfad in `hooks.json` vollständig ist.
- **Die Eule tippt weiter, obwohl Claude fertig ist:** Mit dem Agent-Hook passiert das nach Esc (siehe [Grenzen](#grenzen)). Ohne ihn ist es bis zu drei Minuten lang so gewollt.
- **„Braucht dich“ bleibt, obwohl du geantwortet hast:** Es bleibt, bis das Werkzeug fertig ist, siehe [Grenzen](#grenzen).
- **Die Eule bewegt sich nicht:** Deine Firmware spielt noch keine Animationen ab, oder `animations: false` ist gesetzt.
- **Der Server startet nicht und meldet `state must be one of: auto, working, waiting, done, sleeping`:** Es gibt nur diese fünf Werte.
- **Der Server startet nicht und meldet `agent must be one of: any, claude, codex`:** Prüfe die Schreibweise.
- **Der Server startet nicht und meldet `takeover must be true or false`:** Schreib `true` oder `false` ohne Anführungszeichen.
- **Der Server startet nicht und meldet `scale must be a whole number from 3 to 6`:** Schreib die Zahl ohne Anführungszeichen, zum Beispiel `scale: 5`.
- **Der Server startet nicht und meldet `unknown key ...`:** Die Seite kennt nur `state`, `agent`, `scale` und `lang` (dazu `duration`, `refresh`, `time_format` und `takeover`, die jede Seite hat). Prüfe die Schreibweise und entferne ein übrig gebliebenes `fps`.
