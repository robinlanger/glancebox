# Display Quality and Colours Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every frame the server sends has a pure black background, a stronger fixed palette, and the highest JPEG quality that fits the existing size limit.

**Architecture:** Two independent server-side changes. (1) `encode_jpeg` searches for the best quality at full chroma resolution instead of stepping down from 85 at 4:2:0. (2) Colour values change at their source: the shared palette in `base.html`, the few fixed colours in page templates, and the energy page's constants (which also travel to the device in the `X-Anim` header). No firmware, protocol or layout change.

**Tech Stack:** Python 3.12, Pillow, Jinja2 templates, Playwright/Chromium, pytest.

**Spec:** `docs/superpowers/specs/2026-11-30-bildqualitaet-farben-design.md` (German). Read it first; its colour tables are the source of truth and are repeated here only where a test needs the value.

## Global Constraints

- Branch `feat/display-quality` (based on `main` at 0.8.2). Do not touch `firmware/`, `VERSION`, `ha-addon/config.yaml`, or `server/glancebox/templates/index.html`.
- `MAX_JPEG_BYTES` stays `24576`. Output is always baseline JPEG (`progressive=False`), never larger than the limit.
- No new config option. No post-processing of rendered pixels. `url` pages get no colour change.
- No layout, font-size, stroke-width or icon-shape changes.
- Docs exist in English and German and must stay in parity: `python3 tools/check_docs_parity.py` must pass.
- Repo text (code, comments, commit messages, docs/en) is English; `docs/de` and `README.de.md` are German.
- No personal data (IP addresses, e-mail addresses, host names of the maintainer's network) in any file or commit.
- Run tests from `server/`: `.venv/bin/pytest -q` (includes `../pages`; browser tests need the local Chromium, which is installed). Lint: `.venv/bin/ruff check . ../pages`.
- Commit after each task; end commit messages with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (or the executing model's own line).
- Do not push, tag, bump the version or deploy. That is a separate step the maintainer approves.

## Review Focus

1. **A busy picture (photo on a `url` page) that only fits at low quality:** must still produce a frame at 4:2:0 as today, not an error where today's encoder succeeded. Pinned in Task 1 (noise test).
2. **A picture that is already tiny (flat black):** the search must stop at quality 95 and not loop or exceed it. Pinned in Task 1.
3. **A user's own page with a hardcoded old background (`#080a0e`) around `base.html` content:** nothing to fix, but the changelog must say that pages using the variables change their look. Pinned in Task 4 (changelog text).
4. **Energy page arrows drawn by the device:** the `X-Anim` header's background and track colours must equal the colours in the rendered picture, or the device paints visible rectangles. Pinned in Task 3.
5. **The `ai` page without the Claude theme (`theme=None`, API cost view):** must use the shared palette and black background, not leftovers of the themed colours. Pinned in Task 2 (existing theme test, updated marker).

---

### Task 1: Best-quality JPEG encoder

**Files:**
- Modify: `server/glancebox/render.py` (`QUALITY_STEPS` line 23, `encode_jpeg` lines 90-98)
- Test: `server/tests/test_render.py`
- Modify: `docs/en/configuration.md:206`, `docs/de/configuration.md:206`

**Interfaces:**
- Produces: `encode_jpeg(png: bytes) -> bytes` (unchanged signature). New module constants `QUALITY_MAX = 95`, `QUALITY_MIN = 40`, `QUALITY_FULL_CHROMA_MIN = 75`. `QUALITY_STEPS` is removed (nothing else imports it).

- [ ] **Step 1: Write the failing tests** in `server/tests/test_render.py`, next to `test_encode_jpeg_baseline_and_size` (keep that test unchanged):

```python
def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _sampling(jpeg):
    """Luma sampling factors: (1, 1) is 4:4:4, (2, 2) is 4:2:0."""
    return Image.open(io.BytesIO(jpeg)).layer[0][1:3]


def _quality_of(jpeg, img, subsampling):
    """The quality in 40..95 whose encode equals jpeg byte for byte, or None."""
    for q in range(40, 96):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, progressive=False, optimize=True, subsampling=subsampling)
        if buf.getvalue() == jpeg:
            return q
    return None


def test_encode_jpeg_flat_picture_gets_top_quality_full_chroma():
    img = Image.new("RGB", (240, 240), (0, 0, 0))
    out = encode_jpeg(_png(img))
    assert _sampling(out) == (1, 1)
    assert _quality_of(out, img, 0) == 95


def test_encode_jpeg_picks_highest_quality_that_fits():
    # Coloured text-like detail: fits at 4:4:4, but not at quality 95.
    rnd = random.Random(7)
    img = Image.new("RGB", (240, 240), (0, 0, 0))
    px = img.load()
    for _ in range(9000):
        px[rnd.randrange(240), rnd.randrange(240)] = (rnd.randrange(256), rnd.randrange(256), 40)
    out = encode_jpeg(_png(img))
    assert len(out) <= MAX_JPEG_BYTES
    assert _sampling(out) == (1, 1)
    q = _quality_of(out, img, 0)
    assert q is not None and 75 <= q < 95
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=q + 1, progressive=False, optimize=True, subsampling=0)
    assert buf.tell() > MAX_JPEG_BYTES  # one step higher would not fit


def test_encode_jpeg_noise_falls_back_to_half_chroma():
    rnd = random.Random(1)
    img = Image.frombytes("RGB", (240, 240), bytes(rnd.randrange(256) for _ in range(240 * 240 * 3)))
    out = encode_jpeg(_png(img))
    assert len(out) <= MAX_JPEG_BYTES
    assert _sampling(out) == (2, 2)


def test_encode_jpeg_raises_when_nothing_fits(monkeypatch):
    monkeypatch.setattr("glancebox.render.MAX_JPEG_BYTES", 500)
    rnd = random.Random(1)
    img = Image.frombytes("RGB", (240, 240), bytes(rnd.randrange(256) for _ in range(240 * 240 * 3)))
    with pytest.raises(RenderError):
        encode_jpeg(_png(img))
```

If the 9000-pixel picture does not land in `75 <= q < 95` with the finished encoder, change only the pixel count until it does; the assertions stay.

- [ ] **Step 2: Run them, expect failures**

Run: `cd server && .venv/bin/pytest -q tests/test_render.py -k encode_jpeg`
Expected: the three new quality/sampling tests FAIL (today's output is 4:2:0 at quality 85); `raises_when_nothing_fits` may already pass.

- [ ] **Step 3: Implement the search in `encode_jpeg`**

Rule (from the spec, section "Entschieden: Kodierung"):
1. Always `progressive=False, optimize=True`.
2. With `subsampling=0` (4:4:4), find the highest integer quality in `QUALITY_MIN..QUALITY_MAX` whose size is `<= MAX_JPEG_BYTES`, by bisection (size grows with quality). Try `QUALITY_MAX` first so small pictures need one encode.
3. If that quality is at least `QUALITY_FULL_CHROMA_MIN`, return it.
4. Otherwise run the same search with `subsampling=2` (4:2:0) and return its result.
5. If 4:2:0 does not fit at `QUALITY_MIN`, raise `RenderError` with a message naming the limit and `QUALITY_MIN`.

Return the bytes of an encode that was actually measured to fit (never re-encode after the search). Read `MAX_JPEG_BYTES` from the module at call time so the monkeypatch in the test works. Update the docstring.

- [ ] **Step 4: Run the tests**

Run: `cd server && .venv/bin/pytest -q tests/test_render.py tests/test_frame_limit_parity.py && .venv/bin/ruff check . ../pages`
Expected: all PASS, ruff clean.

- [ ] **Step 5: Update the docs sentence** in `docs/en/configuration.md:206` and `docs/de/configuration.md:206`. Replace "The server lowers the quality (from 85 down to 40) until a picture fits." with one sentence each saying: the server picks the highest quality that fits (at most 95, full colour resolution), and falls back to half colour resolution and lower quality (down to 40) for very detailed pictures. Keep the rest of the bullet.

Run: `python3 tools/check_docs_parity.py` — Expected: passes.

- [ ] **Step 6: Commit**

```bash
git add server/glancebox/render.py server/tests/test_render.py docs/en/configuration.md docs/de/configuration.md
git commit -m "feat(server): encode frames at the highest quality that fits, full chroma"
```

---

### Task 2: Black background and stronger shared palette

**Files:**
- Modify: `server/glancebox/templates/base.html` (lines 7, 8, 25)
- Modify: `server/glancebox/frames.py:47` (`_static_error_jpeg`)
- Modify: `pages/kuma/template.html:26`, `pages/weather/icons.html`, `pages/bahn/template.html:21-23`, `pages/ai/template.html:19-28`
- Test: create `server/tests/test_palette.py`; modify `pages/ai/test_ai.py:359-361`

**Interfaces:**
- Produces: CSS variables with the new values (names unchanged). Task 4 re-renders previews from these.

- [ ] **Step 1: Write the failing tests** in new `server/tests/test_palette.py`:

```python
"""The shared palette: pure black background and the colours approved on the real display."""
import io
import re
from pathlib import Path

import pytest
from PIL import Image

from glancebox.frames import _jinja_env, _static_error_jpeg
from glancebox.render import Renderer

ROOT = Path(__file__).resolve().parents[2]
PALETTE = {
    "bg": "rgb(0,0,0)", "header-bg": "rgb(0,88,200)", "header-alert": "rgb(200,25,30)",
    "fg": "rgb(235,238,242)", "muted": "rgb(152,160,174)", "divider": "rgb(52,58,70)",
    "orange": "rgb(255,159,10)", "red": "rgb(255,69,58)", "yellow": "rgb(255,214,10)",
    "green": "rgb(48,209,88)", "blue": "rgb(64,156,255)",
}
OLD = ("8,10,14", "#080a0e", "rgb(60,200,110)", "#ffd700", "#5aa0ff", "#262624", "#1f1e1d",
       "38,38,36", "rgb(0,135,75)", "rgb(190,25,40)", "rgb(200,0,30)", "rgb(235,235,235)")


def test_base_palette_values():
    css = (ROOT / "server/glancebox/templates/base.html").read_text()
    found = dict(re.findall(r"--([a-z-]+):(rgb\([0-9,]+\))", css))
    assert found == PALETTE


def test_no_old_colours_left_in_templates():
    files = [ROOT / "server/glancebox/templates/base.html",
             *sorted((ROOT / "pages").glob("*/*.html"))]
    for f in files:
        text = f.read_text().lower()
        for old in OLD:
            assert old not in text, f"{f.name} still contains {old}"


def test_static_error_frame_is_black():
    img = Image.open(io.BytesIO(_static_error_jpeg())).convert("RGB")
    assert img.getpixel((120, 120)) == (0, 0, 0)


@pytest.mark.browser
async def test_rendered_page_has_black_background_and_new_header():
    html = _jinja_env([]).from_string(
        '{% extends "base.html" %}{% import "ui.html" as ui %}'
        '{% block body %}{{ ui.header("T", "12:00") }}{% endblock %}').render()
    async with Renderer() as r:
        img = Image.open(io.BytesIO(await r.render_html(html))).convert("RGB")
    assert all(c <= 2 for c in img.getpixel((120, 200)))          # body: black
    hr, hg, hb = img.getpixel((120, 30))                           # header: rgb(0,88,200)
    assert abs(hr - 0) <= 6 and abs(hg - 88) <= 6 and abs(hb - 200) <= 6
```

If `_jinja_env([])` does not accept an empty list or `ui.header` needs other arguments, adapt the two construction lines to the existing helpers (see how `server/tests/test_frames.py` and `pages/kuma/test_kuma.py` render templates); the pixel assertions stay.

- [ ] **Step 2: Run, expect failures**

Run: `cd server && .venv/bin/pytest -q tests/test_palette.py`
Expected: all four FAIL on old values.

- [ ] **Step 3: Change the colours** exactly as the spec tables say:

- `base.html` line 7: the eleven variables to the `PALETTE` values above. Line 8: `background:#000`. Line 25 text-shadow: `rgb(0,0,0)` and `rgba(0,0,0,.8)`.
- `frames.py:47`: placeholder colour `(0, 0, 0)`; fix the docstring word "dark" to "black".
- `pages/kuma/template.html:26`: circle `fill="rgb(48,209,88)"`, tick `stroke="rgb(0,0,0)"`.
- `pages/weather/icons.html`: every `#ffd700` → `#ffd60a`, every `#5aa0ff` → `#409cff`. Leave the greys and `#ebeef2`.
- `pages/bahn/template.html`: `.badge.s` background `rgb(0,150,70)`; `.badge.regional` background `rgb(215,20,40)`; `.badge.long` background `rgb(245,245,245)`, colour `rgb(215,0,30)`. `.badge.other` unchanged.
- `pages/ai/template.html` (Claude theme block): `--bg:#000`, `--header-bg:#000`, `html,body{background:#000;…}`, text-shadow `0 0 2px #000,0 1px 3px rgba(0,0,0,.8)`. Keep `#FAF9F5`, `#A8A69C`, `#3A3936`, `#D97757`, `#E5534B`.

- [ ] **Step 4: Update the theme marker in `pages/ai/test_ai.py:359-361`:** the test uses `#262624` to tell the themed render from the plain one. Use `#D97757` instead (still present only in the themed render); keep both assertions' shape.

- [ ] **Step 5: Run everything**

Run: `cd server && .venv/bin/pytest -q && .venv/bin/ruff check . ../pages`
Expected: all PASS except tests in `pages/energy/` if any depend on the shared palette (none should). If another test asserts an old colour from this task's files, update it to the spec's new value and say so in the commit body.

- [ ] **Step 6: Commit**

```bash
git add server/glancebox/templates/base.html server/glancebox/frames.py server/tests/test_palette.py pages/kuma pages/weather pages/bahn pages/ai
git commit -m "feat(pages): pure black background and stronger shared palette"
```

---

### Task 3: Energy page colours

**Files:**
- Modify: `pages/energy/page.py:38-40` (`BG`, `TRACK`, `INACTIVE`, `COLOR`)
- Test: `pages/energy/test_energy.py` (lines 82-117, 237-247)

**Interfaces:**
- Produces: `BG = "#000000"`, `TRACK = "#283040"`, `INACTIVE = "#78808e"`, `COLOR = {"import": "#ff9500", "export": "#30d158", "pv": "#ffd60a", "battery": "#00d2c8", "gas": "#ff5a3c", "water": "#409cff", "wallbox": "#b478ff"}`.

- [ ] **Step 1: Update the expected values in `pages/energy/test_energy.py`** to the new constants: every `#ffb020` → `#ff9500`, `#34d399` → `#30d158`, `#ffd040` → `#ffd60a`, `#2ec4b6` → `#00d2c8`, `#ff6b4a` → `#ff5a3c`, `#a78bfa` → `#b478ff`, `#6b7280` → `#78808e`, `#0b0d12` → `#000000`, `#232a38` → `#283040`, and the same values without `#` in the `Anim(...)` expectation near line 247 (including any track colour there). Then add:

```python
def test_anim_colours_match_the_picture():
    """The device fills arrow tracks with these; they must equal what the template paints."""
    mod = _mod()  # use this file's existing helper for loading pages/energy/page.py
    assert (mod.BG, mod.TRACK) == ("#000000", "#283040")
    hues = {k: colorsys.rgb_to_hsv(*(int(v[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0] * 360
            for k, v in mod.COLOR.items()}
    assert abs(hues["export"] - hues["battery"]) >= 40   # were 16 degrees apart
    assert abs(hues["pv"] - hues["import"]) >= 14        # were 6 degrees apart
```

Use whatever this test file already uses to get the module (it is called `mod` in the existing tests); add `import colorsys`.

- [ ] **Step 2: Run, expect failures**

Run: `cd server && .venv/bin/pytest -q ../pages/energy`
Expected: colour assertions FAIL.

- [ ] **Step 3: Set the constants** in `pages/energy/page.py` to the values in Interfaces. `server/tests/test_frames.py`, `test_app.py`, `test_anim.py` and `test_render_previews.py` use `0b0d12`/`232a38`/`ffb020` as arbitrary sample values for the wire format: leave them.

- [ ] **Step 4: Run everything**

Run: `cd server && .venv/bin/pytest -q && .venv/bin/ruff check . ../pages`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add pages/energy
git commit -m "feat(energy): black background, stronger and better separated flow colours"
```

---

### Task 4: Preview images, docs and changelog

**Files:**
- Regenerate: `docs/img/templates/*.png` via `tools/render_previews.py`
- Modify: `docs/en/writing-pages.md`, `docs/de/writing-pages.md` (line 57 "dark background"; line 177 stays), `README.md`, `README.de.md` only if they name a colour or quality that changed, `pages/*/README.md` and `docs/*/templates/*.md` only where they name a changed colour
- Modify: `CHANGELOG.md`

**Interfaces:**
- Consumes: the new palette (Task 2), energy constants (Task 3), encoder (Task 1).

- [ ] **Step 1: Regenerate the previews**

Run: `server/.venv/bin/python tools/render_previews.py`
Expected: one line per preview, no error. Then open three of them (`bahn.png`, `energy.png`, `ai-claude.png`) and check: background is pure black, header is the new blue (bahn), energy rings are green / yellow / turquoise.

- [ ] **Step 2: Search the docs for stale statements**

Run: `grep -rnE "dark background|dunklen Hintergrund|8,10,14|080a0e|quality 85|Qualität 85|4:2:0" README.md README.de.md docs/en docs/de pages/*/README.md`
For each hit that describes the pages' look or the encoding: update it (English and German the same). `writing-pages.md:57` becomes "the black background" / "den schwarzen Hintergrund". Add one sentence to the design tips section of both `writing-pages.md` files: pages look best on the panel with a pure black background (`var(--bg)`), because the panel shows very dark colours as a grey veil.

- [ ] **Step 3: Add the changelog section** at the top of `CHANGELOG.md`, above `## [0.8.2]`, as `## [0.9.0]`, in the style of the existing sections. It must say, in plain language:
  - Changed: all built-in pages have a pure black background and a stronger palette (name the header blue and that energy flow colours are easier to tell apart).
  - Changed: frames are encoded at the highest quality that fits the 24 576-byte limit, with full colour resolution; frames are about twice as large as before; no firmware update needed.
  - Note for own pages: pages that extend `base.html` and use its colour variables change their look automatically; pages with their own hardcoded colours stay as they are.
  - The firmware is unchanged.

Do not change `VERSION` or `ha-addon/config.yaml`.

- [ ] **Step 4: Verify**

Run: `python3 tools/check_docs_parity.py && cd server && .venv/bin/pytest -q && .venv/bin/ruff check . ../pages`
Expected: all pass. If a check requires the changelog's top version to equal `VERSION`, stop and report it instead of bumping the version.

- [ ] **Step 5: Commit**

```bash
git add docs/img/templates docs/en docs/de README.md README.de.md pages/*/README.md CHANGELOG.md
git commit -m "docs: previews, page-writing notes and changelog for the new look"
```
