# Writing your own pages

There are two ways to get your own content on the display: point the server at a web page (`url` page), or write a small page type with a Python file and an HTML template (script page). The first needs no programming at all.

## Two kinds of pages

| | `url` page | script page |
| --- | --- | --- |
| What you write | nothing, or a web page that you host yourself | `page.py` and `template.html` |
| Good for | dashboards or status pages that already exist | data from an API, a file or a sensor, shown in your own layout |
| Configuration | `type: url` and `url: ...` | `type: <folder name>` |

## The page contract

A script page is a folder with two files. The folder name is the page type:

```
pages-custom/
  mypage/
    page.py
    template.html
```

### page.py

```python
def fetch(options: dict, ctx) -> dict:
    return {"title": "Hello", "clock": ctx.clock()}
```

- `fetch(options, ctx)` is **required**. It returns a dict. Every key becomes a variable in the template. It runs in a worker thread (blocking calls such as HTTP requests are fine) and must finish within 20 seconds.
- **Give every network call a timeout**, for example `requests.get(url, timeout=10)`. Better: `from glancebox import http` and `http.get_json(url, params=..., headers=...)`. It sets a 10-second timeout and the User-Agent `glancebox/<version>`, raises on HTTP errors and returns the parsed JSON. For an image use `http.get_bytes(url, max_bytes=..., headers=...)`: it returns `(bytes, mime)`, follows no redirects and raises `ValueError` for a type other than `image/png` or `image/jpeg` and for a body larger than `max_bytes`. The 20-second limit only stops waiting for the result: a call that hangs keeps its worker thread busy, and a few of them can stall all script pages.
- `validate(options)` is optional. Raise `ValueError("...")` to reject a bad configuration. The server then refuses to start and shows your message with the page number.
- `MIN_REFRESH = 60` is optional (an integer). It sets the smallest allowed `refresh` for your page, for example to respect a rate limit.
- `DEFAULT_REFRESH = 5` is optional (an integer). It is your page's `refresh` when the page entry in `config.yaml` sets none; without it `refresh` defaults to `duration`. Below `MIN_REFRESH` it is raised to `MIN_REFRESH`.
- `LIVE_POLL = 3` is optional (an integer from 2 to 30). While your page is on the display, the display asks for a new picture after at most this many seconds, so a change shows up quickly. As long as the picture stays the same, the answer is a short "not modified". Use it only for pages that really change within seconds, like `pet`.
- Other `.py` files in the same folder can be imported with `from .helper import something`.

Two keys in the result of `fetch` are for the server, not for the template. Both are optional:

- `"_next_change": <Unix time>`: your data will change at this moment even without new input, for example when a state runs out. The server renders the page again then at the latest, even if `refresh` has not passed yet. The time must lie at least one second in the future; an earlier one is ignored with a warning in the log, and the page renders on its normal `refresh`. Leave it out when there is no such moment.
- `"_attention": True`: your page asks to be shown now. A page entry with [`takeover: true`](configuration.md#options-every-page-has) is then shown in place of the page whose turn it is, until a later result says `False` or leaves the key out. Without `takeover` it changes nothing.

Both keys take effect only once the picture of the same result is ready. If `fetch` or the rendering fails, the page no longer asks to be shown, and the server tries again on the normal `refresh`.

A value of the wrong type (a text instead of a number, a number instead of `True`/`False`) is ignored with a warning in the log.

`options` holds every key of the page entry in `config.yaml` except `type`, `duration`, `refresh`, `time_format` and `takeover`. `ctx` has these fields:

| Field | Meaning |
| --- | --- |
| `ctx.now` | the current time as a datetime with the time zone from `config.yaml` |
| `ctx.lang` | the top-level `lang` (`de` or `en`) |
| `ctx.timezone` | the time zone name |
| `ctx.time_format` | `24h` or `12h`: the page's own `time_format`, else the top-level one |
| `ctx.clock(when=None)` | a time of day as text in that format, `14:05` or `2:05 PM`; without `when` the current time (`ctx.now`) |
| `ctx.pushed(channel)` | the latest data pushed to the server, see [Data pushed to the server](#data-pushed-to-the-server) |
| `ctx.agents` | the states of Claude Code and Codex sessions that the `glancebox-agent` hook reported on push channel `agent`, for example `ctx.agents.state("any", ctx.now.timestamp())` → `("working", "claude")`. Used by `pet`; see `server/glancebox/agents.py`. Empty without a push inbox |

Use `ctx.clock()` for every time of day you show, so the page follows `time_format`. Existing pages that format the time themselves, for example with `strftime("%H:%M")`, keep working and simply stay in 24 hours. Durations such as "in 2:13" are not times of day; format them yourself.

If `fetch` raises an error, the page keeps its last good picture for up to 10 minutes and the error appears in the log and on the preview page. An error in `page.py` while loading (a typo) stops the server at startup with a clear message.

A page may instead catch the error and return data for a picture that says so. The built-in `bahn` page does this on purpose: when DBF cannot be reached it shows "Keine Daten" right away instead of keeping its last picture, because departure minutes that are 10 minutes old would be wrong.

### template.html

A Jinja2 template. Extend `base.html`, which sets up the 240x240 canvas, the black background, the bundled DejaVu fonts (with umlauts) and these CSS variables: `--bg`, `--header-bg`, `--fg`, `--muted`, `--divider`, `--orange`, `--red`, `--yellow`, `--green`, `--blue`, `--header-alert`.

```html
{% extends "base.html" %}
{% block head %}<style>h1{font-size:28px;margin:20px}</style>{% endblock %}
{% block body %}<h1>{{ title }}</h1>{% endblock %}
```

Values are HTML-escaped automatically. The canvas is exactly 240x240 pixels and nothing scrolls, so anything that does not fit is cut off. On the SmallTV Ultra the housing hides roughly the bottom 6 pixel rows, so keep at least 8 px free at the bottom. The fonts are "DejaVu Sans" and "DejaVu Sans Condensed" (regular and bold). The condensed one gives you more characters per line.

## Building blocks

`base.html` also ships ready-made pieces for the common look. Import the macros in your template:

```html
{% extends "base.html" %}
{% import "ui.html" as ui %}
{% block body %}
{{ ui.header("Server", clock, alert=False) }}
<div style="position:absolute;top:50px;left:7px;right:7px">{{ ui.bar(82, "82 %") }}</div>
{% endblock %}
```

- `ui.header(title, clock, alert=False)`: the 34 px title bar with the title on the left and the clock on the right. `clock` is the text from `ctx.clock()`, returned by `fetch` (as in the `page.py` example above). `alert=True` makes it red (`--header-alert`).
- `ui.clock(text)`: a time of day; a trailing ` AM` / ` PM` becomes a small suffix, any other text is shown as it is. `ui.header` uses it for its clock.
- `ui.notice(message, sub=None, tone="muted")`: a centered message below the header. `tone` is `muted`, `warn` (orange) or `bad` (red).
- `ui.bar(percent, text, height=30)`: a bar filled to `percent` (limited to 0 to 100) with `text` on its right. Green below 75 %, orange from 75 %, red from 90 %.
- `ui.level(percent)`: only the class name (`ui-ok`, `ui-warn` or `ui-bad`) for colouring your own elements.

New CSS variables: `--green` (`rgb(48,209,88)`), `--blue` (`rgb(64,156,255)`) and `--header-alert` (`rgb(200,25,30)`).

## Animated regions

A script page can make small parts of its picture move: a blinking dot, a turning icon, a small train. You write a normal CSS animation and mark the element with `data-loop`. The server records the animation as a few frames and sends them to the display once. The display keeps them in its flash memory and plays them in an endless loop. You do not write any firmware code for this.

![The weather page with a moving icon, as the display plays it](../img/loops/weather.gif){ width="240" }

Movement needs firmware 0.10.0 or newer. Older firmware shows the page as a still picture, without errors.

### Marking a region

Put these attributes on the element that moves. Its CSS animations, and those of its children, become the loop.

| Attribute | Meaning | Default | Allowed |
| --- | --- | --- | --- |
| `data-loop` | length of the loop in milliseconds | required | 80 to 60000 |
| `data-fps` | frames per second | 8 | 0.5 to 12 |
| `data-bpp` | colours: `4` (16 colours) or `8` (256 colours) | 4 | 4 or 8 |
| `data-scale` | pixel size for pixel art, a whole number | 1 | 1 to 8 |

The number of frames is `data-loop` × `data-fps` / 1000, rounded. It must be between 2 and 48, and one frame must last between 40 and 2000 ms. Further limits:

- At most 4 regions per page.
- A region is at least 4x4 pixels and lies fully inside the 240x240 picture.
- Regions must not overlap.
- With `data-scale`, width and height of the element must be divisible by the value.

If a region breaks a rule, the server does not animate it, and the page shows it as a still picture. The log names the page, the region (counted from 0) and the reason, for example `pages[2] (mypage): loop region 0 ignored: data-fps must be 0.5..12`.

### Example: a blinking dot

It uses the `page.py` from the section above, which returns `title`.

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

The loop is 1000 ms long with 2 frames per second, so it has 2 frames: dot on, dot off. The box has its own background, so nothing else on the page reaches into it. The title is not part of the loop and can change freely.

### Rules for a good loop

- **Only CSS animations are recorded** (`animation` with `@keyframes`). JavaScript that changes the page with a timer is not recorded.
- **The picture at time 0 is the still picture.** The server stops all animations at their start and takes the normal picture. Older firmware shows exactly this, and so does new firmware until the loop is ready. Make the start look good on its own.
- **Let the animation repeat within `data-loop`.** Its duration should be `data-loop` or divide it evenly, otherwise the loop jumps at the end. Animations outside a marked region stay still at their start.
- **The region is a rectangle of the screen.** Everything inside the element's box is part of the loop, also what lies behind it or reaches into it. Give the element its own background, as in the example.
- **No changing data in a region.** Do not put a time, a value or a name into a region, and do not let one reach into its box. Every new content is a new file on the display, written to its flash memory. To protect the flash, the server stops animating a page that makes more than 30 different loops in 24 hours. It then sends only still pictures for that page until the day is over and writes `loops dropped: too many new animations today` to the log. Same content always gives the same file, also after a restart of the server.
- **Keep regions small.** The data of all regions of a page must fit into 160 000 bytes (about 160 kB). One region takes about `frames × height × width × bpp / 8` bytes, plus 32 bytes (4 bpp) or 512 bytes (8 bpp) for its colours. With `data-scale`, divide width and height by the scale first. A weather icon of 70x56 pixels with 16 frames at 8 bpp takes about 63 kB. The dot above takes about 1 kB. A larger region also takes longer to load the first time.
- **Use `data-scale` for pixel art.** With `data-scale="4"` the server keeps only every fourth pixel in each direction, and the display makes each one a 4x4 block again. Draw your art so that each art pixel is exactly 4x4 screen pixels (`image-rendering: pixelated`). The owl of the `pet` page (128x128 pixels) needs about 6 kB this way instead of about 98 kB.
- **Use `data-bpp="8"` only when 16 colours are not enough**, for example for soft edges. It doubles the size.

### What the display does

The first time a page with a new loop is shown, the display draws the still picture and then downloads the loop (up to about 160 kB). During this time the picture stands still, and the display's own web page does not answer, usually for one or two seconds, at most for about 20. After that the display plays the loop from its flash memory. It keeps up to 8 loops and at most 600 kB for the whole playlist; when there is no room, the one not used for the longest time is deleted. With more loops in the playlist it would download them again and again, so it writes at most 12 downloads per hour to its flash and shows still pictures beyond that. If a download fails, the display keeps the still picture and tries again after 30 seconds at the earliest; each further failure doubles the wait, up to 30 minutes.

The device page `/status` shows the loops: `loop_active` (regions playing now), `loop_cache_files`, `fs_free` (free flash in bytes), `loop_fetch_fails`, `loop_writes_hour` (downloads written to flash in the last hour, at most 12), `loop_last_fetch_ms`, and under `loops` the last loops with size, frames, drawing time (`draw_avg_us`, `draw_max_us`) and late frames (`late`: how often a frame came late and the next ones were skipped to keep the pace).

Turn all loops off with `animations: false` in `config.yaml` (see [Configuration](configuration.md)). The display then shows only still pictures. `url` pages and the `energy` page get no loops; the moving arrows of the `energy` page work in a different way and have their own option `animate`. The preview in the server's web page shows the still picture.

### Previewing a loop

In a copy of the repository, `tools/loop_sim.py` renders pages as an animated PNG, the way the display would play them, and prints the size of each loop:

```sh
server/.venv/bin/python tools/loop_sim.py /tmp/loops clock weather
```

It renders the samples from `tools/render_previews.py` (all of them when you give no name). To try your own page there, put its folder into `pages/` and add a sample with test data to `SAMPLES` in that file.

## Data pushed to the server

Some data cannot be fetched by the server, because it only exists on another computer. Such a computer can push it to the server instead, and your page reads the latest push. This is meant for your home network (LAN) only.

Declare in `page.py` which channels your page reads and which top-level JSON keys the server keeps:

```python
PUSH_KEYS = {"claude": ("rate_limits",)}


def fetch(options, ctx):
    pushed = ctx.pushed("claude")
    if pushed is None:
        return {"text": "No data yet"}
    return {"text": str(pushed.data["rate_limits"]), "at": pushed.received_at}
```

- `PUSH_KEYS` maps each channel name to a tuple of key names. Channel names match `^[a-z0-9_-]{1,32}$`. A malformed `PUSH_KEYS` stops the server at startup with a clear message.
- `ctx.pushed(channel)` returns the latest push or `None` if nothing arrived since the server started. `.data` is a dict with only the declared keys. `.received_at` is the time of arrival in seconds since the epoch (Unix time).
- Every other key of a push is dropped. Nothing is written to disk: the data lives in RAM only, so it is gone after a restart.
- A push that changes one of the keys your page type declares for that channel renders the page again within about a second, at most once every 2 seconds per page and never sooner than `MIN_REFRESH` after its last render. A push that repeats the same values renders nothing. If your type declares no keys for the channel (`()`), every push counts, since the arrival itself is the news. The display still gets the new picture only when it asks next; add `LIVE_POLL` if that should happen within seconds. Without a push the page picks up data on its next `refresh`. Pages that only read pushes need no network, so `refresh: 30` is cheap and recommended.

The endpoint is off until you set `push_key` (see [Configuration](configuration.md)). Put the key in `.env` next to `docker-compose.yml` and refer to it in `config.yaml`:

```
# .env
GLANCEBOX_PUSH_KEY=<at least 16 characters, e.g. from openssl rand -hex 24>
```

```yaml
push_key: ${GLANCEBOX_PUSH_KEY}
```

Then a computer on your home network sends the data like this:

```sh
curl -X POST "http://192.168.1.20:8080/api/v1/push/claude" \
  -H "Authorization: Bearer $GLANCEBOX_PUSH_KEY" \
  -H "Content-Type: application/json" \
  -d '{"rate_limits": {"five_hour": {"used_percentage": 12}}}'
```

| Status | Meaning |
| --- | --- |
| 204 | stored |
| 404 | no `push_key` set, or no page declares this channel |
| 401 | `Authorization: Bearer <key>` missing or wrong |
| 413 | body larger than 65 536 bytes |
| 422 | body is not a JSON object |

Keep the server on your home network. The push endpoint is protected only by the key and is not meant to be reachable from the internet. The server never logs the body or the key.

## Walkthrough: the clock page

The built-in `clock` page is the smallest useful example (`pages/clock/`). Its `page.py` does three things:

1. `validate` rejects a `lang` other than `de` or `en`.
2. `fetch` takes the language (the page's own `lang` option, or the top-level one), takes the time from `ctx.clock()`, splits a trailing AM/PM off with `split_suffix` from `glancebox.timefmt`, formats the date from `ctx.now` and returns `{"time": "14:05", "ampm": "", "weekday": "Dienstag", "date": "14.11.2026"}` (in 12 hours `"time": "2:05", "ampm": "PM"`).
3. Nothing else: no network, no state.

Its `template.html` extends `base.html` and uses `{{ time }}`, `{{ ampm }}`, `{{ weekday }}` and `{{ date }}`, centered in the 240x240 area with a large, bold time. Copy it and change it:

```sh
mkdir -p pages-custom
cp -r pages/clock pages-custom/mypage
```

Edit `pages-custom/mypage/page.py` and `template.html`, add the page to `config.yaml`:

```yaml
pages:
  - type: mypage
    refresh: 30
```

and restart with `docker compose restart`. A page in `pages-custom` with the name of a built-in page (`clock`, `bahn`) replaces the built-in one.

## The url page and its tips

```yaml
- type: url
  url: http://homeserver.lan/status-240
  wait_for: "#ready"
```

The server loads the address in a headless Chromium with a window of exactly **240x240 pixels** and device scale factor 1, then takes a screenshot. So:

- **Design for 240x240.** A desktop page shrunk to this size is unreadable. Build a page just for the display: large text (at least 18 px), few elements, high contrast, no scrollbars. Use `html, body { width: 240px; height: 240px; overflow: hidden; }`.
- **Use a pure black background.** Pages look best on the panel with pure black (`#000`, on template pages `var(--bg)`), because the panel shows very dark colours as a grey veil.
- **Use `wait_for`** when the page fills itself with JavaScript. Give the finished content an element (for example `<div id="ready">`) and set `wait_for: "#ready"`. Use `wait_ms` only for a fixed extra pause, for example for an animation.
- **Keep the picture simple.** A picture must fit into 24 576 bytes as a JPEG. Flat areas and plain text compress very well, photos and fine gradients badly. If the server has to lower the quality a lot, text gets blurry.
- **The server has to reach the address from inside the container.** Use the LAN address or name, not `localhost`.
- **No login screens.** The server's browser has no saved logins. A page that needs a login shows the login. Make a read-only page for the display, and do not publish it to the internet, because the display image is served without any password.
- Every refresh loads the page again, so `refresh: 30` means one request to your page every 30 seconds.

Some targets are off limits for everything the browser loads, on `url` pages and on template pages alike: the Home Assistant internal names (`supervisor`, `hassio`, `homeassistant`, `observer`, any name ending in `.local.hass.io`), `localhost` and any name ending in `.localhost`, and the addresses `0.0.0.0/8`, `127.0.0.0/8`, `169.254.0.0/16`, `172.30.32.0/23` and `fd0c:ac1e:2100::/48` (the add-on network), `172.30.232.0/23` (the Docker network of Home Assistant OS), `::`, `::1` and `fe80::/10`. Addresses in your own LAN, including the LAN address of your Home Assistant host, stay reachable. All traffic of a page, including redirects and WebSockets, goes through a small filtering proxy inside the server. It checks the name and every address the name resolves to, and connects only to the address it checked, so a public name that points to an internal address is refused as well. A refused request from the page fails like an unreachable server (an image stays empty), and the log shows `page request blocked: <host>`. If the address of a `url` page itself is refused or cannot be reached, the refresh fails and the display keeps the last good picture. One exception: a `url` page may load anything from its own host, so `url: http://homeassistant:8123/...` still works with its own images and scripts. If that host is a name with a dot (not an IP address and not one of the internal names above), the addresses it resolves to are still checked, so a name pointing to `127.0.0.1` does not open the loopback. A name without a dot, such as another add-on's host name (`a0d7b954-grafana`, `core-mosquitto`), is not checked by address, so a `url` page can show another add-on.

## Previewing in the browser

Open `http://<server>:8080/`. It shows every page of your playlist as a 240x240 picture with its age and last error, and refreshes itself every 30 seconds. After a change to `page.py` or `template.html` restart the server (`docker compose restart`) and reload. If your page does not appear as a picture, the error text under it tells you why. `docker compose logs` has the details.

## The render command

To try a page without a display, render one page once to a file:

```sh
docker compose exec glancebox python -m glancebox render 0 -o /tmp/page0.png
docker compose cp glancebox:/tmp/page0.png .
```

`0` is the number of the page in `pages:` (counting from 0). The output is a PNG when the name ends in `.png`, otherwise a JPEG, exactly as the display would get it. The command uses the configuration of the running server (`--config` selects another file) and exits with an error message if the configuration or the rendering fails. Outside Docker, install the server (`pip install -e server` in a Python 3.12 environment with Playwright's Chromium) and run `python -m glancebox render 0 -o page0.png --config config.yaml`.
