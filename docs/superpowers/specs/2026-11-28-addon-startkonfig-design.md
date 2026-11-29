# Add-on: Start-`config.yaml` unter Home Assistant OS anlegen – Design

Stand: 2026-11-28 · Branch `fix/addon-starter-config` (von `main` f5a583a = 0.8.1) ·
Ziel-Version: 0.8.2 · Größe: kleine Änderung (Fehlerbehebung), nur Server-Image und Add-on,
keine Firmware

Dieses Design entstand ohne Rückfragen an Robin. Jede Stelle, an der eine Rückfrage nötig
gewesen wäre, steht unter [Offene Fragen](#offene-fragen) mit Optionen und Empfehlung; das
Design baut auf der jeweiligen Empfehlung auf. Geprüft wurde es von mir selbst mit dem Blick
eines Umsetzers, nicht von einem zweiten Agenten.

## Absicht

Wer das Add-on installiert, soll beim ersten Start eine `config.yaml` im Konfigurationsordner
des Add-ons vorfinden und sie nur noch bearbeiten müssen. Heute klappt das unter Home Assistant
OS nie: Der Ordner ist leer, der Nutzer muss die Datei mit einem Editor-Add-on selbst anlegen,
und die Anleitung beschreibt diesen Umweg.

## Befund

Belegt bei der Abnahme von 0.8.1 auf der Test-VM (Home Assistant OS 18.4, 2026-11-28, PR #38)
und aus dem Code:

- Der Supervisor legt den Ordner an (`/app_configs/<id>_glancebox/`, im Container `/config`,
  über `map: - type: app_config, read_only: false`). Er gehört root, Modus 755.
- Das Image läuft als `pwuser` (`USER pwuser` im `Dockerfile`). `ensure_config`
  (`server/glancebox/addon.py`) scheitert mit `[Errno 13] Permission denied`, schreibt den
  Starter nach `/tmp/glancebox` und die Oberfläche zeigt Hinweis und Startinhalt.
- **Der Server schreibt sonst nirgends nach `/config`.** Gesucht nach `write_text`,
  `write_bytes`, `mkdir`, `open(…"w")` in `server/glancebox/`: nur `ensure_config` (und
  `render -o`, das im Add-on nicht läuft). Die Oberfläche speichert nichts, `/config/pages` wird
  nur gelesen. Eine von Hand angelegte Datei (root, 644) muss also nur **lesbar** sein, und das
  ist sie; das hat die Abnahme gezeigt („wird nach Neustart gelesen“). Eine nicht lesbare Datei
  beendet den Server schon heute mit `…: cannot read config: …` (`load_config`).
- `/data` ist für `pwuser` ebenfalls nicht nutzbar (`/data/options.json` ist root, 0600; darum
  fragt `addon_setup` die Optionen beim Supervisor ab) und für Nutzer nicht sichtbar.
- Ein Add-on kann den Benutzer des Containers nicht einstellen; `ha-addon/config.yaml` kennt
  dafür keinen Schlüssel. Der Benutzer kommt allein aus dem Image.
- Aus dem Quelltext des Supervisors gelesen (Zweig `main`, `supervisor/docker/app.py`,
  2026-11-28), **nicht** auf der VM nachgemessen: Add-on-Container bekommen die
  Docker-Standard-Capabilities (also `CHOWN`, `SETUID`, `SETGID`, `SETPCAP`), kein
  `no-new-privileges`; hinter Entwickler-Schaltern fallen höchstens `NET_RAW`, `AUDIT_WRITE`,
  `MKNOD`, `SETFCAP` weg. Bei einem Update mit geändertem `image:` zieht der Supervisor das
  neue Image und räumt das alte ab (`supervisor/apps/app.py`, `update`).
- `init: true` ist Dockers `tini`, kein s6: Es gibt keine Stelle für ein Init-Skript außerhalb
  des Images.

## Ziele

- Nach dem ersten Start des Add-ons liegt `config.yaml` mit dem Starter im Konfigurationsordner;
  das Protokoll zeigt `wrote starter playlist to /config/config.yaml`.
- Server und Chromium laufen im Add-on weiter als `pwuser`, nie als root.
- Die Docker-Variante ändert sich nicht: dasselbe Image `ghcr.io/robinlanger/glancebox`, weiter
  `USER pwuser`, kein Entrypoint, `docker-compose.yml` und der CI-Lauf `pytest -m browser` im
  Image unverändert.
- Kann der Server trotzdem nicht schreiben, greift der heutige Ausweichweg (temporärer Starter,
  Hinweis und Startinhalt in der Oberfläche).

## Nicht-Ziele

- Bearbeiten der `config.yaml` in der Oberfläche.
- Eigentümer oder Rechte von Dateien ändern, die der Nutzer angelegt hat.
- Firmware. Sie bleibt gegenüber 0.8.1 unverändert (das Release baut sie mit neuer
  Versionsnummer).

## Anti-Ziele

- Kein `chown -R`, kein Folgen von Symlinks, kein Pfad aus einer Umgebungsvariable oder einem
  Argument: root fasst genau `/config` an, sonst nichts.
- Der Server startet nie als root, auch nicht „ersatzweise“, wenn das Abgeben der Rechte
  scheitert. Dann endet der Container mit einer klaren Zeile.
- Keine neuen Pakete im Image (`gosu`, `su-exec`).
- Keine Aussage in Doku oder CHANGELOG, die nicht auf der VM oder im Test gesehen wurde.

## Ansätze

**A – Eigene Image-Stufe `addon` mit Entrypoint (gewählt).** Das `Dockerfile` bekommt eine
Stufe `addon` auf `runtime`: `USER root`, ein kleines Skript als `ENTRYPOINT`. Das Skript gibt,
nur wenn es als root im Add-on läuft, den Ordner `/config` an `pwuser` und wechselt dann mit
`setpriv` (util-linux, im Basis-Image vorhanden) zu `pwuser`. Die Standard-Stufe bleibt
`runtime`. Das Release veröffentlicht die Stufe als zweites Image
`ghcr.io/robinlanger/glancebox-addon`, ebenfalls mit Herkunftsnachweis; `ha-addon/config.yaml`
zeigt darauf. Preis: ein zweites Paket in GHCR (muss einmal öffentlich geschaltet werden, siehe
Offene Frage 1), ein zweiter Build-Schritt im Release (teilt alle Schichten bis auf eine).
Gewinn: Für Docker-Nutzer ändert sich kein Byte am Verhalten, und die Root-Phase gibt es nur
dort, wo sie gebraucht wird.

**B – Ein Image, das als root startet.** Wie A, aber `USER root` und Entrypoint im einzigen
Image. Verworfen: `docker-compose.yml` läuft mit `cap_drop: ALL` und `no-new-privileges`; root
ohne `CAP_SETUID` kann die Rechte nicht abgeben. Wer das GHCR-Image mit einer älteren oder
eigenen Compose-Datei ohne `user:` zieht, bekäme einen Container, der nicht mehr startet (oder
als root liefe). Dazu müssten Compose-Datei und CI `--user pwuser` bekommen, und das
Docker-Image wäre standardmäßig root.

**C – Add-on baut lokal (`ha-addon/Dockerfile` mit `FROM ghcr.io/…:<version>`, kein `image:`).**
Kein zweites Paket, aber jede Installation und jedes Update baut auf dem Gerät des Nutzers, die
Version stünde an einer dritten Stelle, und das Add-on-Image hätte keinen Herkunftsnachweis.
Verworfen.

**D – Woanders hinschreiben (`/data`).** Verworfen: für `pwuser` genauso wenig beschreibbar und
für Nutzer unsichtbar; der Sinn ist gerade, dass die Datei im Konfigurationsordner liegt.

**E – Init-Skript des Add-ons.** Gibt es nicht: `init: true` ist `tini`, und ohne root im Image
könnte auch ein Skript nichts ändern. Läuft auf A hinaus.

**F – Setuid-Helfer oder Datei-Capabilities.** Verworfen: neue dauerhafte Angriffsfläche im
Image, und `no-new-privileges` schaltet beides ab.

## Entwurf

### Entrypoint `docker/addon-entrypoint.sh`

POSIX-`sh`, `set -eu`, im Image unter `/usr/local/bin/glancebox-addon-entrypoint` (root, 0755).
Ablauf:

1. Nicht root (`id -u` ≠ 0): `exec "$@"`, sonst nichts. (Das Skript ist damit harmlos, falls
   jemand das Add-on-Image mit `--user pwuser` startet.)
2. Root, und `SUPERVISOR_TOKEN` ist gesetzt, und `/config` ist ein Ordner und kein Symlink:
   `chown -h pwuser /config`. Nur der Ordner, nicht sein Inhalt, nicht die Gruppe. Scheitert
   das (z. B. schreibgeschützt eingebunden), eine Warnzeile auf stderr und weiter; der Server
   nutzt dann den Ausweichweg. Ohne `SUPERVISOR_TOKEN` (Image außerhalb von Home Assistant
   gestartet) wird nichts angefasst.
3. `HOME=/home/pwuser`, `USER` und `LOGNAME` auf `pwuser` setzen (Chromium braucht ein
   beschreibbares `HOME`; als root gestartet stünde dort `/root`).
4. `exec setpriv --reuid=pwuser --regid=pwuser --init-groups --inh-caps=-all
   --bounding-set=-all --no-new-privs -- "$@"`. Scheitert `setpriv`, endet der Container mit
   dessen Fehler (durch `exec` und `set -e`); der Server startet nicht.

Die Pfade `/config` und `pwuser` stehen fest im Skript. Die Root-Phase besteht aus `id`, einem
`chown` und `setpriv`. Danach hat der Prozess keine Capabilities, eine leere Bounding-Menge und
`no_new_privs` – dieselben Einschränkungen wie in der Compose-Variante (`cap_drop: ALL`,
`no-new-privileges`), also mehr als das Add-on heute hat.

### Dockerfile

Neue Stufe zwischen `runtime` und `test` oder direkt vor der letzten Zeile; die letzte Stufe
bleibt `FROM runtime`:

- `FROM runtime AS addon`, `USER root`, `COPY --chmod=0755 docker/addon-entrypoint.sh
  /usr/local/bin/glancebox-addon-entrypoint`, `ENTRYPOINT […]`. `CMD`, `WORKDIR`, Labels
  (`io.hass.*`) kommen aus `runtime`.
- Eigener `HEALTHCHECK`, der denselben Aufruf wie in `runtime` über den Entrypoint startet.
  Sonst liefe die Prüfung alle 30 s als root, weil Docker sie mit dem Benutzer des Images
  ausführt.

### Was mit vorhandenen Dateien passiert

- Ordner leer: Der Server (als `pwuser`) legt den Starter an, wie `ensure_config` es schon
  vorsieht. Die Datei gehört dann `pwuser`; Editor-Add-ons laufen als root und können sie
  bearbeiten.
- `config.yaml` von Hand angelegt (root): bleibt unverändert, mit Eigentümer und Rechten. Der
  Server liest sie nur.
- Der Ordner selbst gehört danach `pwuser`. Supervisor (Sicherung) und Editor-Add-ons laufen
  als root und sind davon nicht betroffen. Nach einem Wiederherstellen kann er wieder root
  gehören; der nächste Start gibt ihn erneut ab.

### Server und Oberfläche

`ensure_config` und der Ausweichweg bleiben. Zwei Texte werden angepasst:

- Hinweis beim Ausweichweg (`addon_setup`): nennt den Ordner statt „(File editor)“.
- Fußzeile (`templates/index.html`): zusätzlicher Satz, dass das Add-on die Datei beim ersten
  Start anlegt – nur, wenn der Ausweichweg nicht aktiv ist.

### Release-Ablauf und Add-on-Datei

- `release.yml` baut nach dem bisherigen Image die Stufe `addon` für amd64 und arm64, schiebt
  sie als `ghcr.io/robinlanger/glancebox-addon:<version>` (kein `:latest`, der Supervisor zieht
  immer die Versionsmarke) und erstellt dafür einen eigenen Herkunftsnachweis.
- `ci.yml` (Job `server-image`) baut die Stufe und lässt `tools/check-addon-image.sh` laufen
  (siehe Prüfung).
- `ha-addon/config.yaml`: `image: ghcr.io/robinlanger/glancebox-addon`, zusammen mit der
  Version 0.8.2 im selben Commit (auf `main` darf nie eine Add-on-Version stehen, deren Image
  es nicht gibt).
- `docs/RELEASING.md` und `SECURITY.md` nennen das zweite Image.

### Prüfung

- **Unit (pytest, ohne Docker):** Aufbau des `Dockerfile` (letzte Stufe `runtime`, `runtime`
  ohne Entrypoint und mit `USER pwuser`, `addon` mit Entrypoint und Healthcheck darüber);
  Regeln im Skript (genau ein `chown`, ohne `-R`, feste Pfade, `setpriv`-Schalter); Durchreichen
  ohne root samt Exit-Code; Texte der Oberfläche; Release-Workflow.
- **Im Image (`tools/check-addon-image.sh`, CI und jeder Docker-Rechner):** als root mit
  root-eigenem `/config`: Prozess ist `pwuser`, Ordner gehört `pwuser` und ist beschreibbar,
  `NoNewPrivs: 1`, `CapEff` und `CapBnd` null, `HOME` stimmt; ohne `SUPERVISOR_TOKEN` bleibt
  der Ordner root; root-eigene Datei im Ordner bleibt root; `/config` als Symlink oder fehlend:
  kein `chown`; `/config` schreibgeschützt: Warnung, Start geht weiter; root mit `--cap-drop
  ALL`: Container endet mit Fehler, der Befehl läuft nicht; `--user pwuser --cap-drop ALL
  --security-opt no-new-privileges`: läuft durch. Standard-Image: Benutzer `pwuser`, kein
  Entrypoint.
- **Auf der Test-VM (Home Assistant OS):** Branch als lokales Add-on mit eigenem Slug; Punkte
  im Plan. Erst danach werden die Anleitungen umgeschrieben.

### Nicht vorab prüfbar

- Das Update des Store-Add-ons von 0.8.1 auf 0.8.2 mit geändertem Image-Namen (lokale Add-ons
  haben kein `image:`). Es wird nach dem Release auf der VM nachgeholt; bis dahin steht es als
  ungeprüft im CHANGELOG.
- Ob GHCR das neue Paket öffentlich anlegt. Direkt nach dem Release-Lauf prüfen (anonymes
  `docker manifest inspect`), sonst in den Paket-Einstellungen öffentlich schalten.
- Hardware: kein Smoketest, kein 24-h-Lauf, weil die Firmware unverändert ist. Das steht so im
  CHANGELOG.

## Dem Umsetzer überlassen

- Genaue Formulierungen der Anleitungen (en, de, `ha-addon/DOCS.md`) nach dem Ergebnis der VM.
- Aufbau des Prüfskripts, solange es die genannten Fälle abdeckt.

## Offene Fragen

1. **Zweites Image oder ein Image, das als root startet?** Empfehlung: zweites Image
   `glancebox-addon` (Ansatz A). Es kostet einen einmaligen Handgriff (Paket in GHCR öffentlich
   schalten, falls es privat angelegt wird) und einen Build-Schritt mehr, lässt aber die
   Docker-Variante vollständig in Ruhe. Alternative B spart das zweite Paket und ändert am
   Add-on nichts außer der Version, kann aber Docker-Nutzern mit eigener Compose-Datei den Start
   brechen.
2. **Nur den Ordner abgeben, oder auch vorhandene Dateien?** Empfehlung: nur den Ordner. Der
   Server liest die Datei nur; fremde Dateien anzufassen wäre mehr root-Arbeit ohne Nutzen.
3. **Gilt 0.8.2 ohne Hardware-Smoketest und 24-h-Lauf als freigegeben** (wie bei den reinen
   Server-Releases davor)? Empfehlung: ja, mit dem ehrlichen Vermerk im CHANGELOG.
4. **Soll das Store-Update 0.8.1 → 0.8.2 vor der Ankündigung auf der VM geprüft werden?**
   Empfehlung: ja, direkt nach dem Release-Lauf, danach CHANGELOG/Release-Notiz ergänzen.

## Entscheidungen (2026-11-28)

Robin hat Frage 1 und 2 nach der Empfehlung entschieden: zweites Image `glancebox-addon`
(Ansatz A) und nur den Ordner abgeben. Frage 3 und 4 folgen dem Auftrag für 0.8.2: kein
Hardware-Smoketest (ehrlich vermerkt), das Store-Update wird nach dem Release auf der VM geprüft.
