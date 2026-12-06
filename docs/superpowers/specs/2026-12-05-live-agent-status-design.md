# Live-Status für KI-Agenten (Eule reagiert in Sekunden)

Stand: 2026-12-05. Zielversion 0.10.1. Firmware bleibt unverändert.

## Absicht

Wer das Display nur als KI-Anzeige nutzt, soll auf einen Blick den echten Zustand sehen:
arbeitet, braucht dich, fertig, schläft. Für Claude Code (auch in T3 Code, Desktop-App, IDE)
und für OpenAI Codex. Vom Ereignis bis zum Display sollen wenige Sekunden vergehen.

Heute ist die Eule träge, an drei Stellen: der Usage-Hook meldet nur nach Werkzeugen und am
Ende und höchstens einmal pro Minute; der Server rendert die Seite nur alle 30 s; das Display
fragt erst nach `X-Next-In` (bis 30 s) wieder.

## Ziele

- Neuer kleiner Hook `glancebox-agent` (sh und PowerShell) für Claude Code und Codex, der
  Zustandswechsel sofort meldet.
- Der Server rendert eine Seite sofort neu, wenn eine Meldung für sie eintrifft.
- Das Display fragt bei einer „Live“-Seite alle 3 s nach (nur 304-Antworten, solange sich
  nichts ändert).
- Seite `pet`: neue Zustände „braucht dich“ und „fertig“, Option `agent`, Option `takeover`.
- Ohne neuen Hook verhält sich `pet` wie in 0.10.0.

## Nicht-Ziele

- Keine Firmware-Änderung, kein neues Protokoll zum Gerät.
- Kein Zustand auf der Seite `ai`. Keine Regie für andere Seiten.
- Keine Unterscheidung einzelner Sitzungen auf dem Display.

## Anti-Ziele

- Ein Hook darf Claude Code oder Codex nie bremsen, nichts ausgeben und nie fehlschlagen.
- Es werden keine Inhalte gemeldet (kein Prompt, kein Pfad, kein Werkzeugname), nur
  Agent, Sitzungs-ID und Zustand.
- „Braucht dich“ darf nicht stundenlang stehen bleiben, wenn niemand mehr da ist.

## Ansätze

1. **Nur Hook erweitern** (verworfen): Server und Display bleiben bei 30 s, das Ziel wird
   verfehlt.
2. **Hook + Server weckt Seite + kurzes Nachfragen des Displays** (gewählt): nutzt das
   vorhandene `X-Next-In`, braucht keine Firmware, wenige Sekunden Verzögerung.
3. **Server schiebt zum Display (WebSocket o. ä.)** (verworfen): neue Firmware, mehr Speicher
   auf dem ESP8266, für 2 s Gewinn.

## Entwurf

### Meldung

`POST /api/v1/push/agent` (vorhandene Push-API, gleicher `push_key`), Body:

```json
{"agent": "claude", "session": "<id>", "state": "working"}
```

`agent`: `claude` oder `codex`. `state`: `working`, `tool`, `waiting`, `done`, `end`.
`session`: bis 64 Zeichen. Alles andere wird verworfen (204, aber ohne Wirkung).

### Zustandstafel auf dem Server (`agents.py`)

Pro (agent, session) der letzte Zustand mit Zeit, nur im RAM, höchstens 64 Sitzungen (älteste
fällt raus). Regeln beim Auswerten zur Zeit `now`:

| Zustand | gilt | danach |
| --- | --- | --- |
| `working` | 10 min seit der letzten Meldung der Sitzung | Sitzung zählt nicht mehr |
| `tool` | wie `working`; ohne Wirkung, wenn die Sitzung seit weniger als 1 s `waiting` ist | wie `working` |
| `waiting` | 30 min | Sitzung zählt nicht mehr |
| `done` | 60 s als „fertig“; ein weiteres `done` binnen 5 min ändert nichts | Sitzung zählt nicht mehr |
| `end` | sofort | Sitzung gelöscht |

Gesamtzustand für einen Filter (`claude`, `codex`, `any`): `waiting` vor `working` vor `done`
vor `sleeping`. Dazu der Agent der Sitzung, die den Zustand bestimmt (bei Gleichstand die,
die den Zustand zuletzt begonnen hat). `known(filter)`: wahr, wenn in den letzten 12 h irgendeine Meldung dieses Agenten kam.
`next_change(filter, now)`: Zeitpunkt, an dem sich der Gesamtzustand ohne neue Meldung ändert
(oder None).

### Wecken und Live-Abfrage

- Trifft ein Push auf Kanal K ein, werden die konfigurierten Seiten, deren Typ K in
  `PUSH_KEYS` führt, als fällig markiert (höchstens einmal pro 2 s je Seite, nie früher als
  `MIN_REFRESH` nach dem letzten Versuch), aber nur, wenn sich einer ihrer Schlüssel gegenüber
  dem vorigen Push geändert hat. Ohne Schlüssel (`()`) weckt jeder Push; Kanal `agent` weckt,
  wenn `update` True liefert. Der Worker läuft jede Sekunde und rendert sie.
- Seitentyp-Attribut `LIVE_POLL` (Sekunden, 2..30, optional): ist die gezeigte Seite von
  einem solchen Typ, ist `X-Next-In` höchstens dieser Wert. `pet` setzt 3.
- `fetch()` darf `"_next_change": <unix-zeit>` zurückgeben; der Server rendert die Seite dann
  spätestens zu diesem Zeitpunkt neu (damit „fertig“ nach 60 s zu „schläft“ wird). Der
  Schlüssel gehört nicht zu den Daten (wie `ANIM_KEY`).

### Vortritt (`takeover`)

`fetch()` darf `"_attention": true` zurückgeben. Hat eine Seite die Option `takeover: true`
und meldet sie Attention, zeigt der Server sie statt der Seite, die laut Uhr dran wäre, und
`X-Next-In` ist höchstens 3. Bei mehreren gewinnt die erste in der Wiedergabe. Gibt es
mindestens eine Seite mit `takeover: true`, ist `X-Next-In` auf allen Seiten höchstens 5,
damit der Wechsel schnell ankommt. `takeover` ist ein reservierter Seitenschlüssel wie
`duration` und für alle Typen erlaubt, wirkt aber nur, wenn der Typ Attention meldet.

`pet` meldet Attention bei `waiting` (solange es gilt, höchstens 5 min am Stück) und bei
`done` in den ersten 20 s.

### Seite `pet`

- Optionen: `state` (`auto`, `working`, `sleeping`, neu `waiting`, `done`), `agent`
  (`any` Standard, `claude`, `codex`), `scale`, `lang`.
- `auto`: wenn `known(agent)`, gilt die Zustandstafel. Sonst für `any`/`claude` die alte
  Regel (Push auf Kanal `claude` jünger als 180 s), für `codex` „schläft“.
- Texte: „Claude arbeitet / braucht dich / ist fertig / schläft“, mit „Codex“ entsprechend;
  englisch „is working / needs you / is done / is asleep“. Bei festem `state` und `agent: any`
  heißt es „Claude“.
- Zeichnungen: „braucht dich“ gibt es schon (winkt, rotes Ausrufezeichen). Neu „fertig“:
  die Eule schaut zufrieden, daneben ein grüner Haken; ruhig, nichts blinkt schneller als
  zweimal pro Sekunde. 12 Bilder wie die anderen.
- `LIVE_POLL = 3`, `PUSH_KEYS` um `agent: ("agent", "session", "state")` erweitert.

### Hook `tools/statusline/glancebox-agent.sh` und `.ps1`

Aufruf `glancebox-agent.sh claude` oder `codex`. Liest die Hook-Daten von stdin, nimmt daraus
nur `hook_event_name`, `session_id`, bei `Notification` `notification_type` und bei
`PreToolUse` `tool_name`. Liest `push.env` wie der Usage-Hook. Sendet im Hintergrund mit
`curl --max-time 3`, gibt nichts aus, endet sofort mit 0. Beendet sich ohne Meldung, wenn
`GLANCEBOX_USAGE=1` (Abruf des Usage-Hooks).

| Ereignis | Zustand |
| --- | --- |
| `UserPromptSubmit` | `working` |
| `PostToolUse` | `tool` |
| `PermissionRequest` | `waiting` |
| `PreToolUse` mit `tool_name` `AskUserQuestion` (Claude) | `waiting` |
| `Notification` `permission_prompt`, `elicitation_dialog`, `agent_needs_input` (Claude) | `waiting` |
| `Notification` `idle_prompt` (Claude) | `done` |
| `Stop`, `StopFailure`, `Interrupt` | `done` |
| `SessionEnd` | `end` |
| alles andere | keine Meldung |

Drossel: nur `tool` für dieselbe Sitzung wird höchstens alle 15 s gesendet (Stempeldatei
`agent-<agent>.stamp` neben `push.env`, Inhalt: Sitzung, Zustand, Zeit); alle anderen Zustände
werden immer sofort gesendet.

Einrichtung Claude Code (`~/.claude/settings.json`): Hooks für `UserPromptSubmit`,
`PostToolUse`, `PermissionRequest`, `PreToolUse` (Matcher `AskUserQuestion`), `Notification`,
`Stop`, `StopFailure`, `SessionEnd`, jeweils mit `"async": true`. Codex
(`~/.codex/hooks.json`): `UserPromptSubmit`, `PostToolUse`, `PermissionRequest`, `Stop`,
`Interrupt`, `SessionEnd`; Codex verlangt, dass man die Hooks einmal mit `/hooks` freigibt.

## Bekannte Grenzen

- Nach einer erteilten Freigabe bleibt „braucht dich“ stehen, bis das Werkzeug fertig ist
  (es gibt kein Ereignis „Freigabe erteilt“).
- Bricht man Claude Code mit Esc ab, kommt kein Ereignis; die Eule arbeitet weiter, bis
  `idle_prompt` kommt oder 10 min um sind. Codex meldet `Interrupt`.
- Steht `pet` nicht auf dem Display und ist `takeover` aus, sieht man den Wechsel erst, wenn
  die Seite wieder dran ist.
- Das Nachfragen alle 3 s kann eine laufende Animation um ein Bild verzögern.

## Abnahme

- Server-, Browser- und Hook-Tests grün; Doku EN/DE gleich.
- Am Gerät mit einer Wiedergabe nur aus `pet`: vom Absenden einer Nachricht bis „arbeitet“
  und vom Ende bis „fertig“ jeweils höchstens 6 s; `late` der Animationen bleibt klein.
- Mit `takeover: true` in einer gemischten Wiedergabe: „braucht dich“ erscheint in
  höchstens 8 s.
- Codex: nur mit nachgestellten Hook-Daten geprüft, solange kein Codex installiert ist.
