# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). Firmware and server share one version (`VERSION`).

## [0.11.0]

The `pet` owl now shows within seconds what Claude Code or OpenAI Codex is doing: working, needs
you, done or asleep. A new small hook script, `glancebox-agent`, reports each change of state
from your computer; the server draws the page again as soon as a report arrives, and while the
owl is on the display, the display asks for a new picture every 3 seconds. With `takeover: true`
the owl comes to the front of a mixed playlist while the agent needs you. Server only: the
firmware is unchanged from 0.10.0. The release still ships a firmware file with the new version
number; flashing it is optional. Without the new hook the owl behaves as in 0.10.0.

Checked with server tests, browser tests and tests of the hook scripts. The Codex hook was
checked only with simulated hook data, not with a real Codex. The PowerShell script
`glancebox-agent.ps1` has not been run at all yet.

Measured once on a GeekMagic SmallTV Ultra (firmware 0.10.0) in a mixed playlist with
`takeover: true`, with simulated hook data: "needs you" was on the display 2.3 s after the
report, the owl left again 3.8 s after the next tool report, and "done" appeared after 5.2 s.
No new frame errors, no late loop frames. Not measured: a playlist of only `pet`, and a long
run.

### Added

- `tools/statusline/glancebox-agent.sh` and `glancebox-agent.ps1`: a hook for Claude Code
  (`~/.claude/settings.json`) and Codex (`~/.codex/hooks.json`), called as
  `glancebox-agent.sh claude` or `glancebox-agent.sh codex`. It maps the hook events to
  `working`, `tool` (a finished tool step), `waiting`, `done` and `end` and posts them to the new
  push channel `agent`. It sends only the agent name, the session ID and the state: no prompt,
  path or tool name leaves the computer. It uses the same `push.env` as the usage hook, prints
  nothing and always returns at once. `tool` is sent at most every 15 seconds per session, every
  other state always. Setup with ready JSON
  blocks: [pet: Setup](docs/en/templates/pet.md#setup).
- `pet`: new states `waiting` ("needs you": the owl waves, a red `!` blinks) and `done` (happy
  eyes and a green check mark, for one minute). New option `agent` (`any`, `claude`, `codex`);
  the text names the agent, for example `Codex is done`. `state` also accepts `waiting` and
  `done`. In `auto` the owl follows the new hook once it has reported within 12 hours; the most
  urgent session wins (needs you before working before done before asleep). Without the new
  hook the old rule with the Claude usage hook still applies.
- New page key `takeover` (every page, default `false`): a page that asks for attention is shown
  in place of the page whose turn it is. Today only `pet` asks, while the agent needs you (at
  most 5 minutes in a row) and for 20 seconds after it is done. With any `takeover` page the
  display asks for a new picture at least every 5 seconds. See
  [Server configuration](docs/en/configuration.md#options-every-page-has).
- Your own pages: `LIVE_POLL` (2 to 30 seconds) makes the display ask that often while the page
  is shown; `fetch` may return `_next_change` (render again at this time at the latest) and
  `_attention` (for `takeover`); `ctx.agents` holds the agent states. See
  [Writing your own pages](docs/en/writing-pages.md#pagepy).

### Changed

- A push now renders a page whose type reads that channel again within about a second, instead
  of waiting for its next `refresh`, but only when the push changes something the page reads:
  for the `ai` page with provider `claude`, a push whose `rate_limits` or `usage_report` differ
  from the previous push; for `pet`, every push of the usage hook (only its arrival counts) and
  every report on channel `agent` that the server does not ignore (it ignores a repeated `done`
  within 5 minutes and a `tool` within 3 seconds after `waiting`). At most every 2 seconds per
  page, and never sooner than the page type's `MIN_REFRESH` after its last render.

## [0.10.0]

Pages can move. A page marks small parts of its picture with `data-loop`; the server records
their CSS animation as frames, and the display keeps them in its flash memory and plays them in
an endless loop. The clock, weather, bahn, kuma and printer pages got small, calm animations, and
the new `pet` page shows a pixel owl. Update the server and the firmware: movement needs firmware
0.10.0. Older firmware keeps showing every page as a still picture, without errors.

The first time a page with a new animation is shown, the display downloads it (up to about
160 kB). Meanwhile it shows the still picture, and the display's own web page does not answer,
usually for one or two seconds, at most for about 20. After that the loop plays from the
display's flash memory.

Checked with server tests, browser tests and firmware tests, and on one SmallTV Ultra: the loops of
`clock`, `weather`, `bahn`, `kuma` and `pet` played from the display's flash memory without a late frame (2 to 20 ms drawing
time per frame, about 29 kB free memory), and the OTA smoketest passed with 0.9.0 as the previous
version. Both mixed setups were tried for a few minutes each and show still pictures without
errors: firmware 0.10.0 with a 0.9.0 server, and firmware 0.9.0 with a 0.10.0 server. There was
no 24 h soak for this release; the longest run was about 80 minutes. Not tried on a device: a
failed download, a full flash memory and the `printer` animation.

### Added

- Animated regions for script pages: mark an element with `data-loop` (loop length in ms,
  80 to 60000) and optionally `data-fps` (0.5 to 12, default 8), `data-bpp` (`4` or `8`,
  default 4) and `data-scale` (1 to 8 for pixel art, default 1). At most 4 regions per page,
  2 to 48 frames per region, together at most 160 000 bytes. A region that breaks a rule is not
  animated; the page shows it as a still picture and the log says why. See
  [Writing your own pages](docs/en/writing-pages.md#animated-regions).
- The server sends a frame's animated regions in the `X-Loop` response header and serves their
  data at `GET /api/v1/loop/<hash>`, without a login like the frame itself. Same content always
  has the same hash, also after a restart. A page that makes more than 30 different loops in
  24 hours gets only still pictures until the day is over, to spare the display's flash memory.
- Firmware: plays the loops. It keeps up to 8 of them in flash (at most 600 kB for the whole
  playlist, the one not used for the longest time goes first) and checks length and checksum
  before a download is used. It writes at most 12 downloads per hour to flash; a playlist with
  more loops than fit shows still pictures beyond that. A failed download is tried again after
  30 seconds at the earliest, and each further failure doubles the wait, up to 30 minutes. Any
  failure leaves the still picture. The loop stops on a page change, the status screen and
  during a firmware update.
- New page `pet`: a pixel owl that types while Claude Code works and sleeps when it is quiet.
  Options `state` (`auto`, `working`, `sleeping`), `scale` (3 to 6) and `lang`. `auto` needs the
  Claude usage hook of the `ai` page and a `push_key`. See [pet](docs/en/templates/pet.md).
- New option `animations` in `config.yaml` (default `true`). `false` turns all loops off; the
  display then shows only still pictures. The moving arrows of the `energy` page are a separate
  mechanism and keep their own option `animate`.
- `/status` on the device: `loop_active`, `loop_fetch_fails`, `loop_writes_hour`,
  `loop_last_fetch_ms`, `fs_free`, `loop_cache_files` and `loops`, a list of the last loops with
  size, frames, drawing time (`draw_avg_us`, `draw_max_us`), late frames (`late`, played late or
  skipped), run time and download time.
- `tools/loop_sim.py` renders the sample pages as animated PNGs, the way the display would play
  them.

### Changed

- `clock`: the colon blinks once a second.
- `weather`: the icon moves: sun rays turn, clouds and fog drift, rain and snow fall, the bolt
  flickers and stars twinkle.
- `bahn`: a small train runs along a strip under the title bar.
- `kuma`: the ring around the green check pulses; when something is down, the red dots of the
  failed services blink.
- `printer`: while a print runs, a small nozzle moves left of the title, and the title starts a
  little further right. The progress bar does not move.
- Template pages, also your own: the server now stops all CSS animations at their start (time
  0) before it takes the picture. A page with an animation therefore always shows the same
  moment of it; before, the picture showed whatever moment the screenshot happened to catch.
  Nothing moves unless the page uses `data-loop`. `url` pages are unchanged.

## [0.9.0]

A new look for all built-in pages. On the real panel the old very dark blue-grey background
showed as a grey veil and colours looked pale, and frames used only about half of the allowed
size. Pages now have a pure black background and a stronger palette, and frames are encoded at
the highest quality that fits. Server only; the firmware is unchanged and no firmware update is
needed.

### Changed

- All built-in pages have a pure black background and a stronger palette: the header blue is
  much brighter (`rgb(0,88,200)` instead of `rgb(0,55,110)`), the red alert header as well,
  and orange, red, green and blue are more saturated. The `energy` page's flow colours are
  easier to tell apart: export green, battery turquoise, PV yellow and import a darker orange.
  The `bahn` badges, the `kuma` tick, the `weather` icons and the Claude look of the `ai` page
  follow the new colours.
- Frames are encoded at the highest JPEG quality that fits the 24 576-byte limit (at most 95),
  with full colour resolution. Only very detailed pictures fall back to half colour resolution
  and lower quality (down to 40). Frames are up to about twice as large as before (about 10 to
  24 KB instead of 6 to 17 KB). No firmware update is needed.
- Text is antialiased in greyscale. Chromium on Linux used LCD subpixel antialiasing, which left
  coloured fringes on text that full colour resolution would have made visible.
- Your own pages: pages that extend `base.html` and use its colour variables (`var(--bg)` and
  the others) change their look automatically. Pages with their own hardcoded colours stay as
  they are.

## [0.8.2]

Fix for the Home Assistant add-on: on Home Assistant OS it could not save its starter
`config.yaml`. The add-on now uses its own image, `ghcr.io/robinlanger/glancebox-addon`: the same
content as the Docker image plus an entrypoint that makes the add-on's config folder writable
(see Fixed). The Docker image `ghcr.io/robinlanger/glancebox` and `docker-compose.yml` are
unchanged. The firmware is unchanged from 0.8.1 apart from its version number; there was no
smoketest on hardware and no 24 h soak for this release.

Not tried before the release: the update of an installed store add-on to 0.8.2 (new image name).
That the Supervisor grants add-on containers the capabilities the entrypoint needs, and that it
handles a changed image name on update, was read from the Supervisor's source. Of the first, only its
effect was seen on the test VM (the entrypoint handed the folder over, see below).

### Changed

- Add-on web UI: the footer adds "The add-on creates the file on its first start." (left out when
  the file could not be saved), and the note shown in that case names the add-on's config folder
  (`/app_configs/…_glancebox/`, older versions: `/addon_configs/…`) instead of File editor and
  points to the starter content below it. Checked with unit tests; not seen in Home Assistant.
- The Home Assistant guide (English and German) and the add-on's documentation now describe the
  starter `config.yaml` as created by the add-on on its first start (from 0.8.2); an empty folder
  is the exception, with the starter content in the web UI to create the file by hand. The add-on
  documentation's "Security" section names the one step the add-on image runs as root.

### Fixed

- The Home Assistant add-on could not save its starter `config.yaml` on Home Assistant OS: the
  Supervisor creates the add-on's config folder as root, and the add-on runs as an unprivileged
  user. The add-on image (new Dockerfile stage `addon`) now starts through an entrypoint that
  hands that one folder to the unprivileged user and then drops root for good before the server
  starts. The standalone Docker image is unchanged.

  Checked with unit tests (Dockerfile stage and entrypoint script) and with
  `tools/check-addon-image.sh` on a Linux Docker host (Docker 29.10, amd64): all 12 cases passed,
  among them: the process runs as `pwuser` with no capabilities and `NoNewPrivs: 1`; without
  `SUPERVISOR_TOKEN`, or with `/config` as a symlink, nothing is chowned; started as root with
  `--cap-drop ALL` the container exits before the command runs; the default image still runs as
  `pwuser` without an entrypoint.

  Checked on 2026-11-29 on the project's Home Assistant OS test VM (Home Assistant OS 18.4,
  Supervisor 2026.11.0, Core 2026.11.2, amd64) with this branch built as a local add-on:
  - First start with the empty, root-owned config folder: the Log tab shows
    `wrote starter playlist to /config/config.yaml` and no `cannot write` line. The file is in
    the add-on's config folder with the starter content; folder and file belong to the add-on's
    user (uid 1001), not to root.
  - `/healthz` and `/api/v1/frame` on the display port answer (`image/jpeg`); the log shows
    `Chromium sandbox enabled`.
  - The file edited as root from Terminal & SSH is not overwritten after a restart (same
    checksum, no `wrote starter playlist` line).
  - A `config.yaml` created by hand as root (mode 644, one `clock` page): the add-on starts
    with it and a frame is served; owner, mode and content stay unchanged.

  The first VM run found a bug that the image checks had missed (the `addon` stage lost the
  server command because it sets its own entrypoint); it is fixed and the runs above are from the
  fixed image. Not checked: the process's user and capabilities inside the add-on on the VM
  (only on the Docker host above), the web UI of the add-on, the update of an installed store
  add-on to 0.8.2 (new image name), a Raspberry Pi/arm64, File editor and Studio Code Server, a
  real display.

## [0.8.1]

### Added

- Option `time_format: 24h | 12h` (issue #36). `24h` is the default; without the key every page
  looks as before. Set it at the top of `config.yaml` (an empty value means `24h`) or on a single
  page, where it overrides the top-level value. Any other value stops the server with
  `time_format must be '24h' or '12h', got ...`. In 12 hours a time of day reads `2:05 PM`, the
  same for `lang: de` and `en`. It applies to the header clock of every built-in page, the
  `clock` page (smaller digits with AM/PM beside them, new preview `clock-12h.png`), `bahn`
  (departures an hour or more away and the scheduled time), `weather` (the four hours as
  `3 PM`), `printer` (finish time, "since", end of the last print; another day shows the weekday
  instead of "yesterday", more than 6 days away the date only), `ai` (resets a day or more away
  such as `Thu 9:00 AM`, "As of") and the "As of" texts of `kuma`, `homeassistant` and `energy`.
  It does not touch durations and countdowns (`in 2:13`, `12 min`, `4 min ago`), the "Local
  time" row of the device page, `url` pages or custom pages that format times themselves. For
  custom pages: `ctx.time_format`, `ctx.clock()` and the macro `ui.clock(text)`. In the Home
  Assistant add-on there is no form field; set it in the add-on's `config.yaml` (the starter
  playlist mentions it). No firmware change.

  Checked with unit tests and browser render tests (Chromium); the `clock` page with
  `time_format: 12h` also in the Home Assistant add-on on the test VM (see the add-on guide entry
  below). Not checked on the real display.

### Changed

- `printer` page without a preview picture: the first small line now steps down to 11 px from
  16 characters in 24-hour mode too. Lines that long were mostly cut with "…" before. The
  shipped preview pictures are unchanged.
- Add-on web UI footer: it now names the config folder as `/app_configs/…_glancebox/` (older
  Home Assistant versions: `/addon_configs/…`) and no longer ties it to File editor.
- Home Assistant add-on guide (issue #37): `docs/en/home-assistant.md` and
  `docs/de/home-assistant.md` are now a step-by-step guide (install, start and open the web UI,
  connect the display, choose the pages), with copy-ready examples for the pages that read from
  Home Assistant without `url`/`token`, a "More secrets" example, how to update, and a
  troubleshooting table. The add-on's Documentation tab (`ha-addon/DOCS.md`) is a short version
  that links to it. A test loads every YAML example of the three documents in add-on mode.

  Checked on 2026-11-28 on the project's Home Assistant OS test VM (Home Assistant OS 18.4,
  Core 2026.11.2, amd64) with this branch built as a local add-on and driven through the `ha`
  command line in Terminal & SSH. Checked there: on the first start the add-on could not write
  the starter `config.yaml` (permission denied, the fallback text appears in the log) and the
  log shows the two `Uvicorn running on` lines; the config folder is
  `/app_configs/<id>_glancebox/` (the guide said `/addon_configs/`); a hand-made `config.yaml`
  is read after a restart and a change without restart has no effect; every YAML example of the
  guide starts the add-on (`homeassistant` and `energy` with the instance's test entities, the
  `printer` with `source: hass` shows its "entity missing" error because the VM has no printer,
  the OctoPrint example stops with `environment variable OCTOPRINT_KEY is not set` until the
  secret is added under "More secrets"); a wrong page type, a YAML error and a missing secret
  stop the add-on with the log lines now quoted in the guide; a second add-on on port 8090 is
  refused by the Supervisor with `port 8090 is already in use`; with the display port switched
  off the add-on keeps running and nothing answers on the network; port 8090 answers `/healthz`
  with `{"version":...}` and `/` with `{"detail":"Not Found"}`; "Show in sidebar" is off after
  the install; an add-on update keeps `config.yaml` (tried with a local add-on); and
  `time_format: 12h` shows the clock page as `9:27 PM` (picture fetched from the display port).
  Menu and button names (Settings → Apps, App store, ⋮ → Repositories → Add, Install app, Open
  Web UI, Show in sidebar, Log/Protokoll, Configuration → Network, Settings → Devices & services
  → Entities, English and German) were read from the interface texts and page code that this
  Home Assistant serves, not clicked through: there was no login for the test instance. File
  editor's "Enforce basepath" is described from File editor's own documentation. Not checked:
  the web UI inside Home Assistant (the box "Connect your display", "no picture yet", the
  starter content, the "server address could not be determined" warning, the red error under a
  preview, the 12-hour preview there), File editor and Studio Code Server themselves, the
  install time of the store add-on, and a real display.

## [0.8.0]

New page `printer`: one 3D printer at a glance, with state, progress, time left, finish time,
layer, file name, the slicer's preview picture and nozzle/bed temperatures. The status comes
directly from Moonraker (Klipper), OctoPrint or PrusaLink, or from the printer's entities in
Home Assistant. Server only; no firmware change.

Checked (2026-11-25) with fixtures, answers rebuilt by hand from the documentation and
source code of Moonraker master b559b9a8 (with Klipper 7558e8c2, Mainsail ce96e4d7, Fluidd
8509fc70), OctoPrint 2.0.2 with the Slicer Thumbnails plugin
(OctoPrint-PrusaSlicerThumbnails) 1.2.4, Prusa-Firmware-Buddy v8.0.2 and,
for Home Assistant, moonraker-home-assistant v1.14.0, the core integrations OctoPrint and
PrusaLink (dev), ha-bambulab v2.4.1 and ha_creality_ws v0.9.10; the layout in the browser
render tests. The Moonraker source also ran against the simulator virtual-klipper-printer
e272bcd (Moonraker b559b9a, Klipper v0.14.0) in Docker: printing with preview picture, time
left and layer, paused, finished, ready with the last print, cancelled, Klippy shutdown, print
error, Klippy starting and Moonraker stopped; two fixes came from it (time left before the
first extrusion, only the cause of a shutdown message). The OctoPrint source ran against
OctoPrint's Virtual Printer, in Docker with OctoPrint 1.11.8 and from PyPI with OctoPrint 2.0.2:
not connected, ready, printing, paused, resumed, finished, ready with the last print (1.11.8),
cancelled, firmware error, disconnected and a wrong key; the preview picture with the Slicer
Thumbnails plugin 1.2.4 on 1.11.8 (installed with `--no-deps`, its Pillow 13 needs Python 3.11)
and from OctoPrint's own thumbnails on 2.0.2; no fix was needed. OctoPrint 2.0.2 drops the
error text once it closes the connection after a firmware error, so the page shows "Error"
without the cause there.
Checked on a real printer (2026-11-25 and 2026-11-27): a Creality Ender 5 with its own Klipper
firmware (Klipper, Moonraker and Mainsail in Docker through prind, Moonraker without API key),
test prints from OrcaSlicer. Moonraker directly: switched off while the host runs ("Printer
off", "Last:" only after a completed print), a print error from Klipper (red with its message
and the preview picture), ready, heating at the start, printing (percentage, time left, finish
time, layer, preview picture), cancelled, finished with duration, ready with the last print
after `finished_for`. Through Home Assistant 2026.11.2 with moonraker-home-assistant 1.14.0
(installed by hand, without HACS) the same print: switched off (about 35 s after the direct
source), a Klipper restart ("Printer not reachable" for about 30 s), print error, heating,
printing, cancelled, finished (without duration and picture, the integration empties them),
ready with the last print. Four fixes came from it: a switched-off Klipper printer shows
"Printer off" directly and through Home Assistant; through Home Assistant the slicer's estimate
below 1 % (the integration reports 0 while heating), and progress, time left and layer only
while printing (the integration reports 0 otherwise). Seen: through Home Assistant the layer
can be one lower than in Mainsail at a layer change (the integration's own calculation).
Not checked: any other real printer (OctoPrint, PrusaLink) and any other Home Assistant
integration, the display itself, and the Home Assistant add-on; on the Klipper printer not a
real pause and resume, "Klipper not connected", an API key, a reverse proxy, Fluidd and an
install through HACS; in the Moonraker simulator not JPEG previews and Moonraker without
history; with OctoPrint not a print from the SD card or a reverse proxy.

### Added
- Page `printer` with `source: moonraker | octoprint | prusalink | hass`. With `hass`,
  `integration:` picks a preset for `moonraker` (HACS), `octoprint`, `prusalink` (core),
  `bambu_lab`, `creality` (HACS) or `custom`; `device:` is the entity prefix, `entities:`
  replaces single entities (also `sensor.x#attribute`), `states:` maps extra raw state words.
  Options `api_key`, `user`/`password` (PrusaLink, HTTP Digest), `token`, `title`,
  `thumbnail`, `finished_for` (minutes "Finished" stays, default 120, 0 = never) and `refresh`
  (default 10 s, at least 5). The slicer preview (at most 512 KiB, PNG or JPEG) is scaled
  down and embedded in the page; an unreadable image only leaves the picture out. A refused key
  or password shows "Access denied", a switched-off printer "Printer not reachable" in grey;
  a Klipper printer switched off while its host runs ("Lost communication with MCU") shows
  "Printer off" in grey with the last print, without the frozen temperatures, directly and
  through the Home Assistant Moonraker integration (which also passes on Klipper's message).
  In the add-on, `source: hass` needs neither `url` nor `token`. Docs: `printer` in the
  template catalog, with an honest "Tested with" table.
- `glancebox.http.get_bytes(url, max_bytes=...)` for your own pages: fetches an image and
  returns `(bytes, mime)`, only `image/png` and `image/jpeg`, with a size limit and without
  following redirects. `get_json` and `get_bytes` take `auth=` (for example HTTP Digest), and
  `get_json` returns `None` on HTTP 204.

## [0.7.1]

The `ai` page with `provider: claude` now also gets its limits when you use Claude Code without
its terminal view (T3 Code, the desktop app, an IDE extension): a hook script asks Claude Code
for its usage report after an answer and sends it. Server and scripts only; no firmware change.
If you use the status-line script, replace your copy of `glancebox-statusline.sh` (see Security).

Checked on macOS with Claude Code 2.1.330 (2026-11-24): a headless session (`claude -p`) fires
the hooks `Stop` and `PostToolUse`; the real script, started by a real `Stop` hook, delivered a
real usage report to a local test listener; a session with a tool call sent one report at once
and a second one a minute later, and left no process or marker file behind; the provider turned
a real report into the two rows.
Not checked: the PowerShell scripts (the new hook and the stamp line added to the status-line
script; never run, no Windows available), the changed status-line script in a live terminal
session, Linux, a live session in T3 Code or the desktop app, the display itself, and the Home
Assistant add-on.

### Added
- Hook scripts `tools/statusline/glancebox-usage.sh` (macOS, Linux) and `glancebox-usage.ps1`
  (Windows) for the Claude Code hooks `Stop` and `PostToolUse`. They return at once and print
  nothing; in the background they run `claude -p "/usage"` (about 3 seconds, no tokens, no saved
  session) and post the line with the usage report to `/api/v1/push/claude` with the same
  `push.env`. At most one fetch per minute (`usage.stamp` beside `push.env`); a hook inside
  that minute leaves one fetch waiting for its end, so the last answer of a burst is sent too.
  The status-line scripts write the same stamp when they send, and a waiting fetch is dropped
  when the stamp changes. The usage report is marked experimental by Anthropic; without one
  (older Claude Code, API key, error) nothing is sent and the page keeps its last values. Docs:
  "Claude Code in other apps" on the `ai` page.
- Second push format for `provider: claude`: the server now also keeps the key `usage_report`
  of a push and shows its 5-hour window (`session`) and week (`weekly_all`). The weekly limit
  per model is not shown. Pushes with `rate_limits` from the status line work as before.

### Security
- `glancebox-statusline.sh` no longer passes the push key on curl's command line, where other
  users of the same computer could read it with `ps` during a request. The key now goes to curl
  through its standard input. Replace your copy of the script.

## [0.7.0]

New page type `energy` with moving arrows drawn by the display. Update the server and the
firmware together: the arrows need the new firmware. With older firmware the page works as a
still picture.

Checked on one GeekMagic SmallTV Ultra against a Home Assistant with simulated sensors
(2026-11-23 to 2026-11-24): how the arrows look and move on both energy pages, no visible edge
around the tracks, the device page and an OTA update while the arrows run, the offline screen
when the server goes away, and a run of 20 hours (ended early, after the beta had run with no
problems): no restart, free memory stable, in 5.6 hours of animation 3 pauses over 100 ms and
none over 250 ms. A network outage of the server during the run did not need a restart. Night mode
with brightness 0 while the arrows run: checked afterwards, the display stays dark (2026-11-24).
Home Assistant add-on with the arm64 image, checked afterwards (2026-11-24): installed from the
add-on store on a Raspberry Pi 4 (Home Assistant OS 18.5), both energy pages read the simulated
sensors directly from this Home Assistant (no token in the config), and the display ran the arrows
from the add-on for almost 10 minutes with no pause over 100 ms. After a changed grid value the add-on sent that arrow in the other direction.

### Added
- Page type `energy`: energy flow from Home Assistant in 1 to 4 rows of the types `grid`, `pv`,
  `battery`, `gas`, `water` and `wallbox`, each with an icon, a track, the value and a status
  line (direction, battery level). Options: `title`, `animate`, `url`, `token` (not needed in
  the add-on), `lang`, `refresh` (default 5, at least 2) and per row `type`, `entity`, `soc`
  (battery level, battery only), `invert`, `full` (value for full arrow speed) and `min`
  (smaller values count as 0). Signs follow the Home Assistant energy dashboard: grid positive
  = import, battery positive = discharging.
- Firmware: draws moving arrows on the tracks described by the new `X-Anim` response header of
  the frame, also while the next frame is fetched and decoded. Frames without the header are
  shown as before.
- Firmware: `/status` has the new fields `frame_errors` (failed frame requests since boot),
  `anim_tracks` (tracks animated now), `anim_gaps_100` and `anim_gaps_250` (pauses of the
  animation longer than 100 or 250 ms) and `anim_run_s` (seconds of animation since boot).
- Own pages: `DEFAULT_REFRESH` in `page.py` sets the page's default `refresh` when the page
  entry has none.

## [0.7.0-beta.1]

**Beta (pre-release).** Try it if you like to test new things; the stable version stays 0.6.3.
Docker: use the image `ghcr.io/robinlanger/glancebox:0.7.0-beta.1` (`:latest` stays on 0.6.3).
Display: upload `glancebox-ultra-0.7.0-beta.1.bin` on the device page. The Home Assistant add-on
store does not offer betas.

First beta of 0.7.0. The changes are listed under 0.7.0.

## [0.6.3]

Firmware update for the device web page and the setup portal. The server and the Home Assistant
add-on are unchanged apart from the version number; update the display.

### Fixed
- Device web page: after the browser's password prompt, a slider no longer keeps following the
  pointer. Dragging a slider no longer brings up the prompt; it comes with the save when you let
  go. Until the browser knows the password, the display changes only on release (#20).
- Setup portal: a device with a valid update password but an invalid stored server URL now
  shows "Current update password" and keeps its password when the new-password fields are
  empty. On 0.6.2 such a device was stuck with "wrong password" (#22).

### Changed
- An empty Server URL field now reports "Server URL is required" instead of "host is missing",
  in the setup portal and on the device web page (#22).
- The setup portal checks server URL, update password, brightness and current password before
  it connects to Wi-Fi. An invalid form comes back at once with the error; before, the portal
  connected first, reported success and reopened with the error afterwards. The Server URL
  field shows the example `http://192.168.x.x:8090` and is marked as required (#22).
- A new update password is asked for twice: in the setup portal and on the device web page,
  with and without JavaScript. It is stored only when both entries match. `POST /api/settings`
  now needs `password_repeat` next to `password` to set a new password; a call with only
  `password` gets HTTP 400 (#21).

### Security
- The setup portal no longer writes entered passwords back into the page source (before, they
  appeared there after a failed Wi-Fi connection). WiFiManager's separate parameter pages
  `/param` and `/paramsave`, which took the same fields without the check, are blocked (#22).

## [0.6.2]

Security release for server, Home Assistant add-on and firmware, after a review of the whole
project. Update the server or add-on and the display. The firmware changes passed the unit tests
and the build; they were not yet tested on a real device when this version was tagged.

### Security
- Chromium (which renders the pages) now starts with only a short list of harmless environment
  variables (`PATH`, `HOME`, locale, time zone and similar). Tokens and keys are no longer
  inherited by it.
- Chromium first tries to start with its sandbox. Where the container does not allow it (usual
  under Docker's default seccomp profile and in the add-on), it starts without it as before and
  logs one warning.
- Pages can no longer make the browser reach Home Assistant internal targets (`supervisor`,
  `homeassistant`, `localhost`, any `*.localhost` or `*.local.hass.io` name, the Home Assistant
  internal networks `172.30.32.0/23`, `172.30.232.0/23` and `fd0c:ac1e:2100::/48`, loopback,
  link-local, `0.0.0.0/8`, `::`). All page traffic, including redirects and WebSockets, goes
  through a filtering proxy inside the server that checks the name and every address it resolves
  to and connects only to the address it checked, so a name that resolves to an internal address
  is refused too. Addresses in your own LAN, including the LAN address of the Home Assistant host,
  stay reachable. A `url` page may still load everything from its own host; if that host is a
  name with a dot, it must not resolve to one of the blocked addresses. A host name without a
  dot is not checked by address, so a `url` page may show another add-on by its host name (for
  example `http://a0d7b954-grafana:3000/`). If the `url` page itself is refused or cannot be
  reached, the refresh fails and the display keeps its last picture. Service workers are
  disabled, and a proxy connection lasts at most 120 seconds.
- Addresses in error texts and logs no longer show credentials or query strings: in every
  `http(s)://` address, `user:password@` becomes `***@` and `?…` or `#…` becomes `?***`; the
  `url: /path?…` form in connection errors is masked the same way. This covers the last error
  shown on the overview page, the server log, invalid-YAML and invalid `url` messages, and the
  logs of the `homeassistant`, `kuma` and `bahn` pages. A secret that is part of the path itself
  (webhook-style addresses) is not masked. A failed page refresh logs one warning: the error
  line followed by the traceback, both masked the same way.
- The overview page sends a Content Security Policy: only its own inline script (with a fresh
  nonce on every load) may run, images only from the server itself, no forms, no `<base>`. In
  Docker mode no other site may embed it in a frame; the add-on page stays embeddable so Home
  Assistant can show it in the sidebar. The page and the previews also send
  `X-Content-Type-Options: nosniff`, the page `Referrer-Policy: no-referrer`.
- The server ignores `X-Forwarded-For` and similar proxy headers, so a client cannot claim a
  different address, and sends no `Server` header.
- The supplied `docker-compose.yml` drops all Linux capabilities (`cap_drop: [ALL]`) and sets
  `no-new-privileges`. CI runs the browser tests in the image with the same restrictions. If you
  keep your own compose file, you can add the same two settings.
- Supply chain: the image installs the server's Python dependencies from a lock file with a hash
  for every package, and no longer contains the test tools (`pytest`, `ruff`, `httpx`). Not every
  download is hashed: installing the server package itself fetches its build tool (`setuptools`)
  without a hash, and CI pins its tools `uv` and `pip-audit` by version only. The base image and
  all GitHub Actions are pinned by digest or commit. CI checks the dependencies for known
  vulnerabilities (`pip-audit`), and Dependabot proposes updates weekly. Release images and
  firmware files carry a signed build provenance attestation; `SECURITY.md` shows how to check it
  with `gh attestation verify`.
- Firmware: on a device that is already set up, the setup Wi-Fi `GlanceBox-XXXX` is now protected
  with WPA2; its Wi-Fi password is the update password. Before, anyone in range could join it while
  the saved network was gone and store new Wi-Fi credentials without the password. The first setup
  still uses an open Wi-Fi. The setup portal also no longer offers WiFiManager's restart, exit,
  close and info pages.
- Firmware: a server URL typed in the setup portal or on the device web page may no longer contain
  quotes, `<`, `>`, a backtick, inner spaces, control characters or non-ASCII characters. A URL
  already stored on the device keeps working, and other settings can still be saved with it.
- Firmware: the display no longer shows a user name and password that are part of the server URL
  (`http://user:password@host`); the boot and offline screens show the URL without them.
- Firmware: the reply header of the frame request must now be complete within 8 seconds of
  starting the request, and it may be at most 1024 bytes long. Before, a wrong or
  impersonated server could send header lines slowly without end; the display then hung and its
  web page (settings, updates) no longer answered, even after a restart. The offline screen now
  shows "server too slow", "reply too large" or "bad reply" in these cases.
- Firmware: after five wrong passwords in a row the device web page refuses every password for
  30 seconds (HTTP 429, the page says how long to wait). The lock applies to all clients at once.
  The page also answers only when it is opened by the device's IP address or its own device name;
  any other name gets "open this page by the device's IP address". This blocks websites that try to
  reach the device through DNS rebinding. Open the page by its IP address, as before.

### Changed
- Home Assistant add-on: the secrets from the Configuration tab are available only as `${NAME}`
  in `config.yaml`, no longer as environment variables. Your own `page.py` that reads one with
  `os.environ` must get it through a `${NAME}` option instead. `SUPERVISOR_TOKEN` is removed from
  the environment at start; the `homeassistant` page still gets it automatically, and
  `${SUPERVISOR_TOKEN}` in `config.yaml` still works.

## [0.6.1]

Server and add-on update; the firmware is unchanged (no need to update the display).

### Changed
- The example configuration is now `config-example.yaml` (was `config.example.yaml`): Home
  Assistant read every `config.*.yaml` in the repository as an add-on and logged a warning.
  Existing `config.yaml` files are not affected.

### Fixed
- Home Assistant add-on: a refused API access (HTTP 401/403) now stops at once with "refused
  access" instead of being retried and reported as "not reachable".
- Home Assistant add-on: a repeated name under "More secrets" is ignored with a warning (the first
  one counts) instead of silently replacing the earlier value.
- Home Assistant add-on: `timezone:` or `lang:` left empty in `config.yaml` now uses the value from
  Home Assistant instead of failing.

## [0.6.0]

Server update with a new way to run it: the Home Assistant add-on. The firmware is unchanged
(no need to update the display). Docker users update the image as described in
docs/en/updating.md; Home Assistant OS users can install the add-on, see
docs/en/home-assistant.md.

### Added
- Home Assistant add-on (`ha-addon/`, repository file `repository.yaml`): the server installs from
  the add-on store, starts with a clock + weather playlist using Home Assistant's time zone,
  language and home location, keeps secrets in the add-on form, and shows the display address and
  page previews in the add-on's web UI (Ingress, behind the HA login). A `homeassistant` page needs no
  token there. In add-on mode the LAN port serves only frames, push and health.
- New look for the server overview (light and dark, same style as the device page). In the
  add-on it opens with a "Connect your display" card: the address to copy, three setup steps and
  a live status that shows whether a display is fetching pictures.

## [0.5.1]

Server update; the firmware is unchanged (no need to update the display). Update the Docker
image as described in docs/en/updating.md.

### Added
- ai page: option `show: remaining` shows how much of a limit is left instead of used. The bar
  starts full at 100 % and drains towards 0 %; the color still follows what is used, so red
  always means little is left. Over-use shows `0 %`, a reset window `100 %`, copilot shows what
  is left of the allowance (`88 / 300`). Default stays `used`. (#6)
- Project website at https://robinlanger.github.io/glancebox/ (English) and `/de/` (German):
  a landing page and a guided five-step setup, built from `docs/` with MkDocs Material and
  published by `.github/workflows/pages.yml`. It loads nothing from other hosts.
- The docs parity check also compares front-matter keys between English and German.

### Changed
- ai page: `claude` and `anthropic-api` appear in Claude's colors, dark like claude.ai: warm
  charcoal background, the title in Claude orange (serif), orange bars that turn red from 75 %
  used. Colors only, no logo. The other providers and pages keep their look.

## [0.5.0]

Firmware update for the display; the server is unchanged (no need to update the Docker image).
Update the display over the air as described in docs/en/updating.md.

### Added
- New device web page in an Apple-like look: status tiles (connection, last image, Wi-Fi in
  words, uptime) that refresh every 5 s, grouped settings, light and dark mode, one column on
  phones and two on wide screens. Nothing is loaded from the internet.
- Brightness and night brightness are sliders: the display follows while you drag
  (`POST /api/brightness-preview`, never saved), and the value is saved when you let go.
- Every setting is saved on its own (`POST /api/settings` with any subset of the fields), with a
  check mark or an error message per row; the server address offers Undo. Night mode has a
  switch. The password has its own Change button.
- Firmware upload in the browser computes the MD5 itself and shows a progress bar.

### Security
- Device pages can no longer be framed by other sites (`X-Frame-Options: DENY`,
  `frame-ancestors 'none'`), so the auto-saving controls cannot be clickjacked.
- The embedded CSS/JS are revalidated on every load (`no-cache` + `ETag`) instead of being cached
  for a year, so a script injected once over plain HTTP cannot persist.

### Changed
- The safe-mode page and the message pages use the same look (still no JavaScript in safe mode).
- CSS and JavaScript live in `firmware/web/` and are minified, gzipped and embedded at build time
  (`firmware/scripts/embed_web.py`, `tools/webasset.py`).

### Fixed
- Brightness settings now visibly dim the display. The backlight used a linear duty, so
  20 % looked about half as bright as 100 % and 5 % was only slightly darker. It now follows
  a quadratic curve with a finer PWM range (0 % is still off).

## [0.4.0]

### Added
- `homeassistant` page: live values of up to six Home Assistant entities (REST API with a
  long-lived access token from `.env`) as tiles (1–4) or a list (up to 6). Numbers are rounded,
  W/Wh from 1000 become kW/kWh, on/off becomes words such as `open`/`closed` with colours,
  unavailable entities show `n/a`, unknown ones `missing`. Own notices for no connection and a
  rejected token. Texts in `de` and `en`.
- `tools/ha-sim/`: a simulated Home Assistant (Docker Compose, template entities that change
  over the day) to develop and test the `homeassistant` page without a real smart home.

### Notes
- The firmware code is unchanged from 0.3.0; only its version number changes. This release is
  about the server and its pages.

## [0.3.0]

### Added
- Template library: the `weather` (Open-Meteo forecast), `kuma` (Uptime Kuma status page) and
  `ai` pages. `ai` selects its source with `provider:`: `claude` (5-hour and weekly limits,
  pushed from a Claude Code status line), `anthropic-api`, `openai-api` and `xai-api` (cost or
  balance, optional budget bar) and `copilot` (official GitHub billing usage, needs
  `monthly_allowance`, unit `ai-credits` or `premium-requests`). All pages support `de` and `en`.
- `${VAR}` in `config.yaml` (whole value only, an empty variable is an error) and an optional
  `.env` file that Docker Compose passes to the server, so secrets stay out of the config.
- Top-level `push_key` and `POST /api/v1/push/<channel>`: a key-protected inbox on the home
  network that pages use to receive data. It answers 404 without `push_key`.
- Shared UI macros (`ui.html`) for the page templates and the `glancebox.http.get_json` helper
  with timeout and `glancebox/<version>` User-Agent.
- Status-line scripts for Claude Code in `tools/statusline/` (shell and PowerShell) that push
  the rate limits to the server.
- Template catalog in the docs (`docs/en/templates/`, `docs/de/templates/`) with preview images
  in `docs/img/templates/`; the EN/DE docs parity check now covers subfolders.

## [0.2.0]

### Added
- Night mode: on the device web page set a nightly window (for example 22:00–07:00, may span
  midnight) and a night brightness from 0 to 100 %; 0 % turns the backlight off. `/status`
  reports `local_time` and `night`.
- Server: every frame response carries `X-Local-Time: HH:MM:SS` in the configured `timezone`;
  the display uses it as its clock. Night mode needs both firmware and server 0.2.0.

### Fixed
- The backlight is now fully dark while the display initialises (it was at 5 %).

## [0.1.0]

First release of Glance Box: a Docker server that renders pages to 240x240 JPEG frames and
firmware for the GeekMagic SmallTV Ultra (ESP8266) that shows them.

### Added
- Server (multi-arch image, amd64 and arm64, runs as non-root on port 8080): playlist of pages
  with per-page `duration` and `refresh`, headless rendering to baseline JPEG (240x240, at most
  24 576 bytes), frame endpoint `GET /api/v1/frame` with `ETag`/`304` and a clamped `X-Next-In`,
  last-good-frame fallback (600 s) and an error frame instead of a black screen.
- Built-in `bahn` page that respects the 60 s minimum refresh.
- Built-in `clock` page; host port of the Docker setup configurable with `GLANCEBOX_PORT` in `.env`.
- Firmware: Wi-Fi setup portal (`GlanceBox-XXXX` access point), stream-decoded JPEG frame loop,
  offline status screen after 120 s without a frame, DE/EN device web UI with `/status`.
- OTA updates over HTTP with Basic auth and a mandatory MD5; a wrong checksum or a bad image is
  rejected and the running image stays untouched.
- Boot-loop protection: boot counter in RTC memory, safe mode after 3 failed boots.
- Release pipeline (firmware `.bin` with `.md5`/`.sha256`, GHCR image, GitHub release) and the
  on-hardware OTA smoketest (`tools/ota-smoketest.sh`).
