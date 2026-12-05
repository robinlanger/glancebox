# Lebendige Seiten (animated regions) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A page marks elements with `data-loop`; the server captures their CSS animation as frames, the device caches them in flash and plays them in an endless loop.

**Architecture:** The renderer pauses all CSS animations at t=0, takes the normal JPEG, then seeks frame by frame and crops the marked regions. `loops.py` validates, quantizes and packs them into one blob described by an `X-Loop` response header. The firmware parses the header, downloads the blob once into LittleFS (`/l/<hash>`), leaves the regions out while decoding the JPEG and draws the frames row by row from the file.

**Tech Stack:** Python 3.12, FastAPI, Playwright/Chromium, Pillow, pytest · C++17, PlatformIO, ESP8266 Arduino, TFT_eSPI, LittleFS, Unity (native tests)

**Spec:** `docs/superpowers/specs/2026-12-05-lebendige-seiten-design.md` (German). Read it first.

**Reference code:** the throwaway spike is committed on the local branch `spike/animated-loops`. It works on the real device. Read files with `git show spike/animated-loops:<path>` and reuse what fits; do not merge or cherry-pick the branch. Everything marked `SPIKE` there is replaced by this plan. Differences to the spike are listed per task.

## Global Constraints

- Branch `feat/living-pages` (from `main` at 0.9.0). Commit after every task. Never push, never tag.
- No personal data in the repo or in commit messages: no IP addresses, host names, e-mail addresses. Use placeholders such as `192.0.2.10`.
- Code, comments, commit messages and `docs/en` in English; `docs/de` in German. Plain wording, no dashes as punctuation in user-facing text.
- Commit messages: conventional commits, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Limits (server and firmware must agree, pinned by a parity test): at most 4 regions per page, 2..48 frames per region, 40..2000 ms per frame, bpp 4 or 8, scale 1..8, blob at most 160 000 bytes, region at least 4x4 screen pixels and fully inside 240x240.
- Page attributes: `data-loop` 80..60000 ms (required), `data-fps` 0.5..12 (default 8), `data-bpp` 4|8 (default 4), `data-scale` 1..8 (default 1).
- Any failure around a loop (invalid markup, too large, download error, bad checksum) leaves the still picture. It must never delay or break the frame itself.
- Devices with firmware 0.9.0 and older must keep working: they ignore `X-Loop`. JPEG rules are unchanged (baseline, at most 24576 bytes).
- Never change the flash layout (`board_build.ldscript`, LittleFS settings).
- Server tests: `cd server && .venv/bin/pytest -q -m "not browser"` and `.venv/bin/pytest -q -m browser` (Chromium is installed locally); `.venv/bin/ruff check . ../pages`. Firmware: `cd firmware && pio test -e native`; build `pio run -e ultra`, then `python3 tools/check_fw_size.py firmware/.pio/build/ultra/firmware.bin firmware/size-limit.txt` from the repo root.
- The `energy` page and `url` pages get no loops. `X-Anim` behaviour is unchanged.

## Review Focus

1. A region whose pixels depend on changing data (clock digits reaching into the colon's box) creates a new blob on every change and wears the flash. Expected: the clock colon has the same loop hash at every time of day (Task 5 test).
2. A blob request for a hash the server no longer has (frame was just re-rendered): device gets 404, keeps the still, retries after 30 s with the new header, no error counted as frame error (Task 7 retry rule; Task 3 test for 404).
3. Truncated or corrupted download (WLAN drop mid-file): temp file is never renamed, no playback of garbage (Task 6 CRC tests, Task 7 rule).
4. Full flash or more than 8 cached loops: the least recently used file goes first, the one about to play is never deleted (Task 6 cache tests).
5. Markup errors on a user's own page (`data-loop="abc"`, overlapping regions, element partly off screen, 500 frames): no exception, page renders as still, one warning in the log naming the reason (Task 1 tests).

---

### Task 1: `loops.py` – validate, pack, hash, guard

**Files:**
- Create: `server/glancebox/loops.py`
- Test: `server/tests/test_loops.py`

**Interfaces (produces):**

```python
VERSION = 1; SCREEN = 240; MAX_REGIONS = 4; MAX_FRAMES = 48
MIN_MS, MAX_MS = 40, 2000; MAX_BLOB = 160_000; MAX_SCALE = 8
MAX_NEW_PER_DAY = 30

@dataclass(frozen=True)
class Region:
    x: int; y: int; w: int; h: int      # screen pixels
    frames: int; ms: int                # ms per frame
    bpp: int; scale: int
    key: str                            # reuse key part from the markup (see Task 2), "" in tests

@dataclass(frozen=True)
class Capture:
    region: Region
    frames: tuple[Image.Image, ...]     # RGB, each (w, h) screen pixels

@dataclass(frozen=True)
class Loops:
    header: str; blob: bytes; hash: str  # hash: 16 hex chars
    captures: tuple[Capture, ...]        # quantized, upscaled back to (w, h), for previews

def parse_regions(raw: list[dict], label: str = "") -> list[Region]
def build(captures: list[Capture], label: str = "") -> Loops | None
class LoopGuard:
    def allow(self, page: int, digest: str, now: float) -> bool
```

- `raw` entries come from the browser: `{"x","y","w","h"}` numbers (already rounded), `"loop","fps","bpp","scale"` attribute strings or `None`, `"key"` string. `parse_regions` applies the attribute rules from Global Constraints: `frames = round(loop * fps / 1000)`, `ms = round(loop / frames)`. A region is dropped with `log.warning("%s: loop region %d ignored: %s", label, index, reason)` when: `data-loop` not a number or out of range, fps/bpp/scale invalid, frames outside 2..48, ms outside 40..2000, smaller than 4x4, not fully inside the screen, `w` or `h` not divisible by scale, overlapping an earlier accepted region, or it is the fifth and later. Never raises.
- `build`: per capture downscale each frame by `scale` with nearest neighbour, quantize all frames of the region together (`MEDIANCUT`, no dither, as in the spike `_pack`), write palette then rows. Returns `None` for an empty list, and `None` with a warning when the blob exceeds `MAX_BLOB`.
- Blob layout per region: palette `2**bpp` entries RGB565 little-endian, then `frames * (h/scale)` rows of `ceil((w/scale) * bpp / 8)` bytes (4 bpp: high nibble first, odd width padded with 0).
- Header: `1;<hash>;<len(blob)>;<crc32 as 8 lowercase hex>;x,y,w,h,frames,ms,bpp,scale[;...]`. `hash` = first 16 hex chars of SHA-1 of the blob; `crc32` = `zlib.crc32(blob)`.
- `LoopGuard.allow`: remembers per page the distinct digests first seen in the last 24 h. A digest already seen is always allowed. A new one is allowed while fewer than `MAX_NEW_PER_DAY` are remembered; otherwise `False` (caller logs).

- [ ] **Step 1: Write failing tests** in `server/tests/test_loops.py`:

```python
def raw(**kw):  # one valid region, override per test
    return {"x": 10, "y": 20, "w": 8, "h": 4, "loop": "1000", "fps": "4",
            "bpp": None, "scale": None, "key": "k", **kw}

def test_parse_defaults():
    (r,) = loops.parse_regions([raw(fps=None)])
    assert (r.x, r.y, r.w, r.h, r.frames, r.ms, r.bpp, r.scale) == (10, 20, 8, 4, 8, 125, 4, 1)

@pytest.mark.parametrize("bad", [
    {"loop": "abc"}, {"loop": None}, {"loop": "79"}, {"loop": "60001"},
    {"fps": "0.4"}, {"fps": "13"}, {"bpp": "2"}, {"scale": "0"}, {"scale": "9"},
    {"loop": "60000", "fps": "12"},          # 720 frames
    {"loop": "80", "fps": "12"},             # 1 frame
    {"w": 3}, {"x": 236, "w": 8}, {"y": -1}, {"scale": "3"},  # 8 % 3 != 0
])
def test_parse_drops_invalid_with_warning(bad, caplog):
    assert loops.parse_regions([raw(**bad)], "clock") == []
    assert "clock" in caplog.text and "ignored" in caplog.text

def test_parse_drops_overlap_and_fifth(caplog):
    five = [raw(x=i * 20) for i in range(5)]
    assert len(loops.parse_regions(five)) == 4
    assert len(loops.parse_regions([raw(), raw(x=14)])) == 1

def test_build_layout_4bpp():
    red, blue = Image.new("RGB", (8, 4), (255, 0, 0)), Image.new("RGB", (8, 4), (0, 0, 255))
    (r,) = loops.parse_regions([raw(loop="500", fps="4")])   # 2 frames, 250 ms
    out = loops.build([loops.Capture(r, (red, blue))])
    assert len(out.blob) == 32 + 2 * 4 * 4
    v, h, n, crc, reg = out.header.split(";")
    assert (v, n, reg) == ("1", "64", "10,20,8,4,2,250,4,1")
    assert h == out.hash == hashlib.sha1(out.blob).hexdigest()[:16]
    assert crc == f"{zlib.crc32(out.blob):08x}"
    pal = [int.from_bytes(out.blob[i:i + 2], "little") for i in range(0, 32, 2)]
    first, second = out.blob[32] >> 4, out.blob[32 + 16] >> 4
    assert {pal[first], pal[second]} == {0xF800, 0x001F}

def test_build_scale_shrinks_and_preview_is_full_size():
    # 8x8 region, scale 4 -> stored 2x2; preview capture frames are 8x8 again
def test_build_8bpp_row_bytes_and_odd_width_padding():
def test_build_is_deterministic():            # same input twice -> same hash
def test_build_too_large_returns_none_with_warning(caplog):   # 4 regions 240x60 8bpp 48 frames
def test_build_empty_returns_none():

def test_guard_allows_30_new_per_day_then_blocks():
    g = loops.LoopGuard()
    assert all(g.allow(1, f"h{i}", 0.0) for i in range(30))
    assert not g.allow(1, "new", 10.0)
    assert g.allow(1, "h3", 10.0)            # known digest
    assert g.allow(2, "new", 10.0)           # other page
    assert g.allow(1, "new", 86401.0)        # window passed
```

Write the bodies of the four named-only tests from the rules above.

- [ ] **Step 2: Run** `cd server && .venv/bin/pytest -q tests/test_loops.py` — expected: fails on import.
- [ ] **Step 3: Implement `server/glancebox/loops.py`.**
- [ ] **Step 4: Run** the test file and `ruff check .` — expected: all pass.
- [ ] **Step 5: Commit** `feat(server): loop blob format for animated regions`.

---

### Task 2: Renderer captures the regions

**Files:**
- Modify: `server/glancebox/render.py`
- Test: `server/tests/test_render.py` (new browser tests at the end)

**Interfaces:**
- Consumes: Task 1 (`parse_regions`, `Capture`, `build`, `Loops`).
- Produces: `async def Renderer.render_html_loops(self, html: str, timeout_s: float = 10, label: str = "") -> tuple[bytes, Loops | None]`. `render_html(html)` stays and returns only the JPEG **without capturing loops** (animations are still paused at t=0 so stills are deterministic).

Behaviour (spike: `_LOOP_FIND`, `_LOOP_SEEK`, `_render(captures=...)`):
- After load: pause every `document.getAnimations()` entry and set `currentTime = 0`, in both methods. Then take the base screenshot as today.
- `render_html_loops` only: collect `[data-loop]` elements in document order as raw dicts for `parse_regions`: rounded `getBoundingClientRect()`, the four attributes as strings or null, and `key` = the element's `outerHTML` plus the text of all `<style>` elements. No clamping in JS; validation is Task 1.
- Reuse: for each region compute `sha1(key + region fields + raw RGB bytes of the region cropped from the base screenshot)`. Keep a dict on the `Renderer` mapping that digest to the finished `Capture` (at most 32 entries, drop the oldest). On a hit take no screenshots for that region.
- On a miss: for frame `i` seek all animations to `i * ms`, screenshot, crop. Screenshots at the same time are shared between regions. Frame 0 is cropped from the base screenshot.
- The time budget of `render_html_loops` is `timeout_s + 10`.
- A Playwright error while capturing loops (after the base screenshot succeeded) is logged as a warning and yields `(jpeg, None)`.

- [ ] **Step 1: Write failing browser tests** (`@pytest.mark.browser`, pattern of `test_render_html_umlauts`):

```python
ANIM = """<html><body style="margin:0;background:#000">
<style>@keyframes m{from{transform:translateX(0)}to{transform:translateX(40px)}}
.b{position:absolute;left:20px;top:30px;width:60px;height:16px;overflow:hidden}
.b i{position:absolute;left:0;top:0;width:8px;height:16px;background:#f00;animation:m 1s linear infinite}
</style><div class="b" data-loop="1000" data-fps="4"><i></i></div></body></html>"""

async def test_render_html_loops_captures_region():
    # header region "20,30,60,16,4,250,4,1"; 4 preview frames; frame 0 has red at x 0..7,
    # frame 2 has red around x 20..27 (pixel (22, 8) is red, pixel (2, 8) is black)
async def test_still_jpeg_shows_frame_zero():
    # decode the JPEG, crop the region, mean abs difference to preview frame 0 below 12
async def test_capture_is_reused_when_nothing_changed(monkeypatch):
    # render the same html twice on one Renderer; count page.screenshot calls via a wrapper:
    # second render takes exactly 1 screenshot; both hashes equal
async def test_render_html_without_loops_returns_none():
async def test_render_html_plain_pauses_animations():
    # render_html(ANIM) twice -> identical bytes
async def test_invalid_region_renders_still(caplog):
    # data-loop="abc" -> (jpeg, None), warning mentions the label passed in
```

- [ ] **Step 2: Run** `.venv/bin/pytest -q -m browser tests/test_render.py` — new tests fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole browser suite and the non-browser suite — all pass.
- [ ] **Step 5: Commit** `feat(server): capture animated regions while rendering`.

---

### Task 3: Frames, API and the `animations` switch

**Files:**
- Modify: `server/glancebox/frames.py`, `server/glancebox/app.py`, `server/glancebox/config.py`
- Modify: `docs/de/configuration.md`, `docs/en/configuration.md`, the sample config files that list all top-level options (grep for `time_format`)
- Test: `server/tests/test_frames.py`, `server/tests/test_app.py`, `server/tests/test_config.py`

**Interfaces:**
- Consumes: `Renderer.render_html_loops`, `Loops`, `LoopGuard`.
- Produces: `AppConfig.animations: bool = True` (YAML key `animations`, must be a bool, else `ConfigError`); `Frame.loops: Loops | None`; `FrameStore.put(index, jpeg, now, anim=None, data=None, loops=None)`; `FrameStore.loop_blob(digest: str) -> bytes | None`; `render_data(ptype, data, renderer, animate: bool, label: str) -> tuple[bytes, Loops | None]`; response header `X-Loop`; `GET /api/v1/loop/{digest}`.

Behaviour (spike diff of these three files is the template):
- `render_data` calls `render_html_loops` when `animate` is true and the page kind is not `url`, else `render_html` and returns `(jpeg, None)`. `render_page` (used by the `render` command and previews) returns only the JPEG.
- `refresh_once` passes `cfg.animations`. With `skip_unchanged` and unchanged data it keeps `old.loops`. Before storing, a new result goes through one `LoopGuard` owned by the `FrameStore`: if `allow` is false, store `loops=None` and log one warning per page per day.
- `put`: with loops the ETag is the JPEG ETag with the first 8 hash chars appended.
- Frame responses (200 and 304) carry `X-Loop: <header>` when the frame has loops.
- `GET /api/v1/loop/{digest}`: digest must match `[0-9a-f]{16}`, else 404. 200 with `application/octet-stream`, `Cache-Control: no-store`, exact `Content-Length`. 404 when no current frame has that hash. No authentication, like the frame endpoint.

- [ ] **Step 1: Write failing tests.** Use a fake renderer with `render_html_loops` returning a fixed `Loops` (build one with `loops.build`).

```python
def test_put_with_loops_changes_etag_and_serves_blob():
def test_loop_blob_unknown_is_none():
async def test_refresh_stores_loops_and_keeps_them_on_skip_unchanged():
async def test_refresh_without_animations_never_calls_render_html_loops():
async def test_guard_blocks_31st_new_loop_of_a_page(caplog):
def test_frame_response_has_x_loop_on_200_and_304(client):
def test_loop_endpoint_returns_blob_with_length(client):
def test_loop_endpoint_404_for_unknown_and_malformed_digest(client):   # "zz", 17 chars, "../x"
def test_config_animations_default_true_false_and_rejects_string():
```

- [ ] **Step 2: Run** the three test files — new tests fail.
- [ ] **Step 3: Implement**, and document `animations` in both configuration docs (one row/paragraph next to `time_format`: turns all animations off; default `true`).
- [ ] **Step 4: Run** the full non-browser suite and ruff — pass (this includes the docs parity test).
- [ ] **Step 5: Commit** `feat(server): send loops with frames, animations switch`.

---

### Task 4: Preview tool

**Files:**
- Create: `tools/loop_sim.py` (port from the spike)

Renders samples to animated PNG so animations can be judged without a device. Usage `server/.venv/bin/python tools/loop_sim.py OUTDIR [name...]`: for each name in `tools/render_previews.py` `SAMPLES` render via `render_html_loops`, paste each preview frame of `Loops.captures` over the decoded JPEG and save `OUTDIR/<name>.png` as APNG with the right frame durations (regions with different timing: step in the greatest common divisor of their `ms`, at most 20 s total). Prints per name: regions, frames, blob bytes. No tests; not shipped in the image.

- [ ] **Step 1: Port the tool** to the Task 1 to 3 interfaces.
- [ ] **Step 2: Run** it for `clock` (after Task 5 it shows the colon; now it must run and report "no loops").
- [ ] **Step 3: Commit** `chore(tools): loop_sim renders animated previews`.

---

### Task 5: Animations on the built-in pages

**Files:**
- Modify: `pages/clock/template.html`, `pages/weather/icons.html`, `pages/weather/template.html`, `pages/bahn/template.html`, `pages/kuma/template.html`, `pages/printer/template.html`
- Modify: each page's `README.md` and `docs/de|en/templates/<page>.md` (one sentence on the animation)
- Test: `server/tests/test_page_loops.py` (new, browser)

**Interfaces:** consumes `render_html_loops`, `SAMPLES` from `tools/render_previews.py`.

Take the markup from the spike (`git show spike/animated-loops:pages/...`) with these changes:
- **clock:** colon blinks, `data-loop="2000" data-fps="1"`, both 24 h and 12 h layout. The colon's box must not contain pixels of the digits: give `.colon` `display:inline-block`, a fixed width and `overflow:hidden` or adjust until the hash test below passes.
- **weather:** as in the spike (`class="wx" data-loop="2000" data-fps="8" data-bpp="8"`, one animation per icon kind). All animations must loop seamlessly within 2000 ms (rotation by the symmetry angle, drift there and back).
- **bahn:** rail strip with the train as in the spike (`data-loop="4000" data-fps="10"`).
- **kuma:** ok: pulsing ring (`data-loop="2000" data-fps="8"`); down: separate `.dots` column without text (`data-loop="1000" data-fps="2"`), as in the spike.
- **printer:** no shine in the progress bar (spec). Instead a small fixed-size mark, at most 16x16, in the header next to the title while printing (same condition as the spike: `bar is not none and bar < 100 and not main_muted and not alert`), for example a nozzle moving left and right over a line, `data-loop="1600" data-fps="5"`. Its box must not overlap the title text or the clock; shorten the title's width by the mark's width while it shows.
- Movements stay small and slow; nothing flashes faster than twice per second.
- If `test_render_previews` compares stored images, regenerate them the way that test's module describes.

- [ ] **Step 1: Write failing browser tests** in `server/tests/test_page_loops.py`. Helper `async def loops_of(name, data_override=None)` renders the `SAMPLES` entry the way `tools/render_previews.py` does and returns `Loops | None`.

```python
@pytest.mark.parametrize("name,regions", [("clock", 1), ("clock-12h", 1), ("weather", 1),
                                          ("bahn", 1), ("kuma", 1), ("printer", 1)])
async def test_page_has_loop(name, regions):          # use the sample names that exist
    assert len((await loops_of(name)).captures) == regions

async def test_clock_colon_hash_is_the_same_at_any_time():
    hashes = {(await loops_of("clock", {"time": t})).hash for t in ("09:05", "11:11", "20:48", "00:00")}
    assert len(hashes) == 1

async def test_weather_hash_ignores_temperature():     # same icon, temp 11 vs -3 -> one hash
async def test_bahn_hash_ignores_departures():         # two different departure lists -> one hash
async def test_kuma_down_has_dots_region():            # sample with services down
async def test_printer_idle_and_finished_have_no_loop():
async def test_printer_hash_ignores_progress():        # 10 % vs 70 % -> one hash
async def test_every_loop_is_small():                  # every sample: blob <= 80_000 bytes
async def test_energy_and_url_pages_have_no_loop():
```

- [ ] **Step 2: Run** `.venv/bin/pytest -q -m browser tests/test_page_loops.py` — fail.
- [ ] **Step 3: Implement the templates and doc sentences.**
- [ ] **Step 4: Run** all server tests (both markers) and ruff; render each page with `tools/loop_sim.py` into a scratch directory and look at the result.
- [ ] **Step 5: Commit** `feat(pages): small animations on clock, weather, bahn, kuma and printer`.

---

### Task 6: Firmware core – header, checksum, row expansion, cache policy

**Files:**
- Create: `firmware/lib/core/loops.h`, `firmware/lib/core/loops.cpp`
- Modify: `firmware/lib/core/http_head.h`, `firmware/lib/core/http_head.cpp`
- Test: `firmware/test/test_core/test_main.cpp`, `server/tests/test_loop_parity.py` (new, pattern of `test_frame_limit_parity.py`)

**Interfaces (produces, namespace `gb`):**

```cpp
constexpr size_t kLoopMaxRegions = 4;
constexpr uint32_t kLoopMaxBytes = 160000;
constexpr uint8_t kLoopMaxFiles = 8;
constexpr uint32_t kLoopCacheBytes = 600000;   // sum of cached files
constexpr uint32_t kLoopFsReserve = 32768;     // must stay free after a download

struct LoopRegion { int16_t x, y, w, h; uint8_t frames; uint16_t ms; uint8_t bpp, scale; };
struct LoopSpec { uint8_t count; char hash[17]; uint32_t bytes; uint32_t crc; LoopRegion regions[kLoopMaxRegions]; };

bool parseLoop(const char* v, size_t len, LoopSpec* out);   // invalid: false and count 0
uint32_t loopRowBytes(const LoopRegion& r);                 // ceil((w/scale) * bpp / 8)
uint32_t loopRegionBytes(const LoopRegion& r);              // palette + frames * (h/scale) rows
uint32_t loopCrc(uint32_t crc, const uint8_t* data, size_t n);  // zlib-compatible; start with 0
void loopExpandRow(const uint8_t* src, const LoopRegion& r, const uint16_t* pal, uint16_t* out);  // writes r.w pixels

class LoopCache {             // RAM index of the cached files, no flash access
 public:
  void clear();
  bool add(const char* hash, uint32_t bytes);        // false: full or hash not 16 hex chars
  void remove(const char* hash);
  bool has(const char* hash, uint32_t bytes) const;
  void touch(const char* hash);                      // most recently used
  // The file to delete next so that `need` more bytes fit, given the free bytes of the file
  // system; never `keep` (may be nullptr). false: nothing (more) to delete.
  bool victim(uint32_t need, uint32_t fsFree, const char* keep, char out[17]) const;
  uint8_t count() const;
};
// HttpHead gets: LoopSpec loop;  // parseLoop of X-Loop; count 0 if absent or invalid
```

Rules:
- `parseLoop` accepts exactly `1;<16 lowercase hex>;<bytes>;<8 lowercase hex>;x,y,w,h,frames,ms,bpp,scale[;...]` with the limits from Global Constraints, `w` and `h` divisible by `scale`, regions inside 240x240, and the sum of `loopRegionBytes` equal to `<bytes>`. Any other version or shape: false. (Spike `parseLoop` is the base; new are crc and scale.)
- `victim` asks for a deletion while `count() >= kLoopMaxFiles`, or the cached sum plus `need` exceeds `kLoopCacheBytes`, or `fsFree < need + kLoopFsReserve`; it names the least recently used entry other than `keep`.
- An invalid or repeated `X-Loop` only drops the loop, never the head (same rule as `X-Anim`).
- A head with a four-region `X-Loop` plus the usual headers must fit `kMaxHeadBytes`; if the test shows it does not, raise the constant and say so in the commit message.

- [ ] **Step 1: Write failing Unity tests** (register each with `RUN_TEST`):

```cpp
void test_loop_parse_one_region() {
  // 8x4, 2 frames, 4 bpp, scale 1 -> 32 + 2*4*4 = 64 bytes
  const char* v = "1;0123456789abcdef;64;00c0ffee;10,20,8,4,2,250,4,1";
  LoopSpec s;
  TEST_ASSERT_TRUE(parseLoop(v, strlen(v), &s));
  TEST_ASSERT_EQUAL_UINT8(1, s.count);
  TEST_ASSERT_EQUAL_STRING("0123456789abcdef", s.hash);
  TEST_ASSERT_EQUAL_HEX32(0x00c0ffee, s.crc);
  TEST_ASSERT_EQUAL_UINT8(1, s.regions[0].scale);
}
void test_loop_parse_scaled_region();      // 128,128 scale 4 bpp 4, 6 frames -> 32 + 6*32*16 = 3104
void test_loop_parse_four_regions();
void test_loop_parse_rejects();            // version 2, 15-char hash, uppercase hash, bytes mismatch,
                                           // bytes 160001, 5 regions, frames 1 and 49, ms 39 and 2001,
                                           // bpp 2, scale 0 and 9, w % scale != 0, x+w 241, w 3,
                                           // trailing ';', empty value, missing crc field
void test_loop_crc_matches_zlib() {        // "123456789" -> 0xCBF43926, also in two chunks
void test_loop_expand_row_4bpp_scale1();   // bytes {0x01,0x20} w 3 -> pal[0],pal[1],pal[2]
void test_loop_expand_row_8bpp_scale4();   // 2 source pixels -> 8 output pixels
void test_loop_cache_lru_victim();         // add a,b,c; touch a; victim(need) with count limit -> b
void test_loop_cache_never_names_keep();
void test_loop_cache_victim_for_fs_reserve_and_sum();
void test_loop_cache_has_checks_size();
void test_head_with_x_loop();              // full head incl. four-region X-Loop -> head.loop.count 4
void test_head_bad_x_loop_keeps_head();
```

and `server/tests/test_loop_parity.py`: regex the constants `kLoopMaxRegions`, `kLoopMaxBytes` from `loops.h` and compare with `loops.MAX_REGIONS`, `loops.MAX_BLOB`; additionally build a blob with `loops.build` for a scaled 8 bpp region and assert its header's byte count equals the documented formula (`2 * 2**bpp + frames * (h // scale) * ceil((w // scale) * bpp / 8)`).

- [ ] **Step 2: Run** `cd firmware && pio test -e native` — fails to compile.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** native tests and the parity test — pass.
- [ ] **Step 5: Commit** `feat(firmware): X-Loop header, checksum and cache policy`.

---

### Task 7: Firmware player

**Files:**
- Create: `firmware/src/loop_player.h`, `firmware/src/loop_player.cpp` (name must not be `loops.h`: it would shadow `lib/core/loops.h`)
- Modify: `firmware/src/frame_client.cpp`, `firmware/src/display.cpp`, `firmware/src/main.cpp`, `firmware/src/web_ui.cpp`
- Possibly: `firmware/size-limit.txt` (only if the build exceeds it; state old and new size in the commit message)

**Interfaces:**
- Consumes: Task 6.
- Produces (spike `loop_player.h` plus `loopsBegin`):

```cpp
void loopsBegin();                               // after LittleFS is mounted: index /l, delete /l/tmp and foreign files
void loopsOnHead200(const gb::LoopSpec& spec);   // before the JPEG is decoded
void loopsStop();
void loopsFetchPending(const char* serverUrl);   // blocking download of the waiting blob
uint8_t loopsHoles(gb::AnimRect* out, uint8_t cap);
void loopsTick(TFT_eSPI& tft, uint32_t nowMs, bool visible);
String loopsStatusJson();                        // ",\"loop_active\":..." fragment, as in the spike
```

The spike player and its call sites are the base (`git show spike/animated-loops:firmware/src/...`, also the diffs of the four modified files). Changes:
- **Cache:** one `gb::LoopCache` filled in `loopsBegin()` from the directory (file name = hash, size = bytes). `touch` when a loop starts. Before a download delete victims one by one (`victim(need, fsFree, activeHashOrNull, out)`), instead of the spike's "delete everything".
- **Download:** to `/l/tmp`; compute `loopCrc` over the received bytes; rename to `/l/<hash>` and `add` to the cache only if length and CRC match, else delete the temp file and count a fetch failure. Retry at the earliest after 30 s. Total time cap 20 s, HTTP timeout 8 s. A failed download never counts as a frame error.
- **Server URL and auth:** build the request the same way `frame_client.cpp` builds the frame request (same base URL handling; if frames send credentials, send the same).
- **Drawing:** rows via `gb::loopExpandRow`; with `scale > 1` push each expanded row `scale` times. No frame buffer; existing static buffers only (`in[1024]`, `line[240]`, palettes).
- **Stop** in `displayStatus` (covers the update screens), on JPEG input and decode errors, and when a 200 arrives without or with a different loop. Find where an OTA upload begins in `web_ui.cpp` and call `loopsStop()` there as well so no flash reads compete with the update.
- **Status:** append `loopsStatusJson()` to `/status` cleanly (extend the existing buffer building instead of the spike's string surgery if it fits; otherwise keep the approach but without the `SPIKE` marks). Fields as in the spike plus `"scale"` per entry and `"loop_cache_files"`.
- Remove every `SPIKE` comment.

- [ ] **Step 1: Implement** (no native tests here: this layer needs the hardware; its logic lives in Task 6).
- [ ] **Step 2: Run** `pio test -e native` (still green) and `pio run -e ultra -e spike -e ultra-crashtest` — all three build without warnings from the new files.
- [ ] **Step 3: Run** the size check from Global Constraints — OK, or raise the limit as described.
- [ ] **Step 4: Commit** `feat(firmware): play cached loops in the regions of a frame`.

---

### Task 8: The `pet` page

**Files:**
- Create: `pages/pet/page.py`, `pages/pet/template.html`, `pages/pet/README.md`, `pages/pet/test_pet.py`, `docs/de/templates/pet.md`, `docs/en/templates/pet.md`
- Modify: everything that lists the page types. Find the places with `grep -rn "printer" README.md README.de.md docs tools ha-addon mkdocs.yml server/tests --include=*.md --include=*.py --include=*.yml --include=*.yaml -l` and mirror what was done for `printer` (template index, guide step 5, `tools/render_previews.py` `SAMPLES` with entries `pet` (working) and `pet-sleeping`, preview images).

**Interfaces:** consumes `ctx.pushed(channel)` (see `pages/ai/page.py`), `data-scale` from Task 1.

Take `page.py` and `template.html` from the spike with these changes:
- Options: `state` in `auto|working|sleeping` (default `auto`), `scale` 3..6 (default 4), `lang` (`de|en`, default from the context). No `fps` option: fixed 6 frames per second. `validate` rejects anything else, including `state: waiting` and unknown option names if the other pages do that.
- `auto`: working when the last push on channel `claude` is younger than 180 s, else sleeping. The page declares what the server needs so that it re-renders at least every 30 s (mirror how `ai` declares refresh and push keys; the page must not require a `push_key` when `state` is fixed).
- The `waiting` drawing stays in the code, reachable only through `sheet("waiting")`.
- Template: `.pet` gets `data-loop="{{ ms }}" data-fps="6" data-scale="{{ scale }}"`; its size is `32 * scale` so the stored frames are 32x32.
- The owl is original art. No names, shapes or text from other projects.
- Docs (both languages): what it shows, the three options, the honest limit of `auto` ("works from the usage hook's reports, so the owl may still type for up to three minutes after Claude stops; it needs the Claude usage hook from the `ai` page").

- [ ] **Step 1: Write failing tests** in `pages/pet/test_pet.py` (pattern of `pages/clock/test_clock.py`):

```python
def test_auto_is_working_right_after_a_push():       # push 10 s old -> state "working"
def test_auto_sleeps_after_three_minutes():           # 181 s old, and no push at all -> "sleeping"
def test_fixed_state_ignores_pushes():
def test_validate_rejects():                          # state "waiting", scale 2 and 7, lang "fr"
def test_texts_in_both_languages():
def test_sheets_have_several_distinct_frames():       # each state: >= 2 frames, not all identical
@pytest.mark.browser
async def test_pet_loop_is_stored_small():
    # default options: one region 128x128, scale 4, blob <= 8_000 bytes
@pytest.mark.browser
async def test_pet_scale_6_fits_the_screen():         # region 192x192, label still visible below
```

- [ ] **Step 2: Run** `.venv/bin/pytest -q ../pages/pet` — fail.
- [ ] **Step 3: Implement** page, docs and listings.
- [ ] **Step 4: Run** all server tests (both markers), ruff, and `python3 tools/check_docs_parity.py`; view both states with `tools/loop_sim.py`.
- [ ] **Step 5: Commit** `feat(pages): pet page, a pixel owl that shows whether Claude works`.

---

### Task 9: Documentation and version

**Files:**
- Modify: `docs/de/writing-pages.md`, `docs/en/writing-pages.md`, `docs/de/updating.md`, `docs/en/updating.md` (only if they describe what a firmware update brings), `README.md`, `README.de.md`, `CHANGELOG.md`, `VERSION`, `ha-addon/config.yaml`

- [ ] **Step 1: writing-pages (both languages):** new section after "Bausteine" / its English twin: how to mark a region (the attribute table from the spec with limits), a complete small example (a blinking dot), and the rules a page author must know: only CSS animations are captured; the region must not show changing data, otherwise the device stores a new file for every change and the server stops animating the page after 30 different loops per day; keep regions small (size formula and the 160 kB limit); use `data-scale` for pixel art; old firmware shows the still picture; `animations: false` turns everything off; preview with `tools/loop_sim.py`.
- [ ] **Step 2: README (both):** one short paragraph and the `pet` page in the page list.
- [ ] **Step 3: Version:** `VERSION` and `ha-addon/config.yaml` to `0.10.0`; `CHANGELOG.md` section `## [0.10.0]` in the style of the existing sections: Added (animated regions, `pet` page, `animations` option, `/status` fields), Changed (the five pages), and a clear note that movement needs firmware 0.10.0 while older firmware keeps showing stills.
- [ ] **Step 4: Run** `python3 tools/changelog_section.py "$(cat VERSION)"`, `python3 tools/check_docs_parity.py`, all server tests, ruff — pass.
- [ ] **Step 5: Commit** `docs: animated regions, pet page, changelog 0.10.0`.

---

### Task 10 (controller, not a subagent): Linux image and real device

- [ ] Browser tests inside the Linux test image on the home server (`docker build --target test`, then `pytest -q -m browser` with `--cap-drop ALL --security-opt no-new-privileges`).
- [ ] Build the firmware, run the test instance from this branch, flash the display, let all six pages run two rounds, read `/status`: no frame errors, late frames below 1 %, heap above 24 kB, second round without downloads.
- [ ] Report to Robin. The 24 h soak, the acceptance of each animation on the display, the cleanup of the spike instance and the release are his decisions.
