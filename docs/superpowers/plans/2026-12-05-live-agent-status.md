# Plan: Live-Status für KI-Agenten (0.10.1)

Design: `docs/superpowers/specs/2026-12-05-live-agent-status-design.md` (verbindlich; bei
Widerspruch gilt das Design). Branch `feat/live-agent-status`. Firmware wird nicht angefasst.

Regeln für alle Aufgaben:

- Test zuerst (pytest), dann Code. `cd server && .venv/bin/python -m pytest -q -m "not browser"`
  und `.venv/bin/ruff check .` müssen grün sein. Browser-Tests (`-m browser`) laufen, wenn die
  Aufgabe Vorlagen oder das Rendern berührt.
- Code, Kommentare, Commits und Doku im Repo auf Englisch, im Stil der Nachbardateien.
- Keine IP-Adressen, Hostnamen oder E-Mail-Adressen aus dem echten Netz; Beispiele mit
  `192.168.1.10`.
- `server/uv.lock` nie committen. Nur eigene Dateien committen (`git add <pfade>`), nicht
  pushen. Commit-Trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Keine Änderung außerhalb der genannten Dateien ohne Grund; wenn nötig, im Bericht nennen.

## Aufgabe A: Server-Kern

Dateien: `server/glancebox/agents.py` (neu), `push.py`, `app.py`, `frames.py`, `pages.py`,
`config.py`, `schedule.py`, Tests `server/tests/test_agents.py` (neu) und Ergänzungen in
`test_push.py`, `test_frames*.py`, `test_app*.py`, `test_config*.py` (vorhandene Namen nutzen).

1. `agents.py`: `AgentBoard` mit `update(agent, session, state, now) -> bool` (False bei
   ungültigen Werten), `state(filter, now) -> (state, agent | None)`, `known(filter, now)`,
   `next_change(filter, now) -> float | None`. Regeln, Fristen und Obergrenze laut Design.
   Thread-sicher (Lock), wie `PushInbox`.
2. `PushInbox` bekommt ein Attribut `agents: AgentBoard`. Der Push-Endpunkt ruft für Kanal
   `agent` zusätzlich `inbox.agents.update(...)` auf (nur Strings, sonst ignorieren).
   `PageContext` bekommt `agents` (das Board), analog zu `pushed`; Seiten ohne Inbox bekommen
   ein leeres Board.
3. Wecken: nach jedem angenommenen Push werden die Seiten der Konfiguration, deren Typ den
   Kanal in `push_keys` hat, fällig (`FrameStore.wake(index, now)`, höchstens alle 2 s je
   Seite; `refresh_once` behandelt eine geweckte Seite als fällig). Die Meldung selbst
   antwortet weiter sofort mit 204.
4. `_next_change` und `_attention` in `fetch()`-Ergebnissen: wie `ANIM_KEY` aus den Daten
   nehmen. `_next_change` (Zahl, Unix-Zeit): Seite ist spätestens dann fällig. `_attention`
   (bool): im `FrameStore` je Seite merken. Ungültige Werte: Warnung im Log, ignorieren.
5. `PageType.live_poll` aus Modulattribut `LIVE_POLL` (int 2..30, sonst Ladefehler wie bei
   den anderen Attributen).
6. `config.py`: `takeover` als reservierter Seitenschlüssel (bool, Standard false),
   `PageConfig.takeover`.
7. Frame-Endpunkt: zuerst Vortritt (erste verfügbare Seite mit `takeover` und Attention),
   sonst `select()` wie bisher. `X-Next-In`: bisheriger Wert, gedeckelt durch `live_poll` des
   gezeigten Typs, durch 3 bei Vortritt und durch 5, wenn irgendeine Seite `takeover` hat.
   Untergrenze 2 bleibt. Die Übersichtsseite (`_add_overview`) muss weiter funktionieren.
8. Tests: Board (alle Fristen, Vorrang, Obergrenze, `known`, `next_change`), Push →
   Board, Wecken (inkl. 2-s-Bremse und Kanal `claude` weckt `ai`/`pet`), `_next_change`,
   Vortritt und alle `X-Next-In`-Deckel, Konfigurationsfehler.

## Aufgabe B: Hook-Skripte

Dateien: `tools/statusline/glancebox-agent.sh`, `tools/statusline/glancebox-agent.ps1`,
`server/tests/test_agent_hook.py` (Muster: `test_usage_hook.py`, `test_statusline.py`).

1. Verhalten laut Design (Tabelle, Drossel, `GLANCEBOX_USAGE=1`, nichts ausgeben, immer 0,
   `curl --max-time 3` im Hintergrund, `push.env` wie `glancebox-usage.sh` lesen, Schlüssel
   nie in der Prozessliste: curl-Konfiguration über stdin wie im Usage-Hook).
2. Nur `sh` und `curl` (kein jq, kein python). Felder mit `sed` aus dem JSON holen; die
   Sitzungs-ID vor dem Senden auf `[A-Za-z0-9_-]` und 64 Zeichen beschränken. Kein
   Hook-Inhalt außer Agent, Sitzung, Zustand verlässt den Rechner.
3. PowerShell-Fassung mit gleichem Verhalten (Windows PowerShell 5.1 tauglich, wie
   `glancebox-usage.ps1`).
4. Tests mit falschem `curl` im PATH: jede Zeile der Ereignistabelle für beide Agenten,
   Drossel (gleicher Zustand zweimal → eine Meldung; Wechsel → sofort), fehlende `push.env`,
   kaputtes JSON, leere stdin, Ausgabe leer und Exit 0, Laufzeit unter 1 s auch wenn `curl`
   hängt.

## Aufgabe C: Seite `pet` (nach A)

Dateien: `pages/pet/page.py`, `pages/pet/template.html`, `pages/pet/test_pet.py`,
`pages/pet/README.md`, `tools/render_previews.py` (Beispiele `pet-waiting`, `pet-done`),
`docs/img/templates/pet-waiting.png`, `pet-done.png`.

1. Optionen, Texte, `auto`-Regel mit Rückfall, `_next_change`, `_attention`, `LIVE_POLL`,
   `PUSH_KEYS` laut Design. Unbekannte Schlüssel weiter ablehnen.
2. Zeichnung „fertig“ (`_done`), 12 Bilder, mit `tools/loop_sim.py` ansehen. Die
   Animationen müssen die Loop-Regeln einhalten (Blob wie die anderen etwa 6 kB).
3. Tests: Zustände aus dem Board, Rückfall ohne Board, Agentenname im Text, Attention-Fristen
   (5 min bei `waiting`, 20 s bei `done`), `_next_change`, feste Zustände, Browser-Test für
   die vier Loops.

## Aufgabe D: Doku, Version (nach A bis C)

`docs/en|de/templates/pet.md` (Zustände, Optionen, Einrichtung beider Hooks mit fertigen
JSON-Blöcken für Claude Code und Codex, Grenzen), `docs/en|de/templates/ai.md` (Verweis),
`docs/en|de/configuration.md` (`takeover`), `docs/en|de/writing-pages.md` (`LIVE_POLL`,
`_next_change`, `_attention`, Wecken durch Push), README EN/DE, `config-example.yaml`,
`CHANGELOG.md` `## [0.10.1]` (ehrlich, was am Gerät geprüft ist: zu dem Zeitpunkt nichts;
Codex nur mit nachgestellten Daten), `VERSION`, `ha-addon/config.yaml`. GIFs
`docs/img/loops/pet-waiting.gif`, `pet-done.gif`. `python3 tools/check_docs_parity.py` grün.

## Danach (Fable)

Gesamtprüfung des Branches, eine Korrekturrunde, Test am Gerät.
