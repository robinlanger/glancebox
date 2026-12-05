import io
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from glancebox.frames import _jinja_env
from glancebox.pages import PageContext, load_page_types
from glancebox.push import Pushed
from glancebox.render import Renderer

PAGES_DIR = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 5, 14, 32, tzinfo=ZoneInfo("Europe/Berlin"))


@pytest.fixture
def pet():
    return load_page_types([PAGES_DIR])["pet"]


def _module():
    import sys
    return sys.modules["glancebox_pages.pet"]


def _ctx(age_s: float | None, lang: str = "de") -> PageContext:
    """Context whose last push on the claude channel is age_s seconds old (None: no push)."""
    def pushed(channel: str) -> Pushed | None:
        if channel != "claude" or age_s is None:
            return None
        return Pushed({}, NOW.timestamp() - age_s)
    return PageContext(NOW, lang, "Europe/Berlin", pushed=pushed)


def test_auto_is_working_right_after_a_push(pet):
    data = pet.fetch({}, _ctx(10))
    assert data["state"] == "working"
    assert data["text"] == "Claude arbeitet"


def test_auto_sleeps_after_three_minutes(pet):
    assert pet.fetch({}, _ctx(181))["state"] == "sleeping"
    assert pet.fetch({"state": "auto"}, _ctx(None))["state"] == "sleeping"


def test_fixed_state_ignores_pushes(pet):
    assert pet.fetch({"state": "sleeping"}, _ctx(1))["state"] == "sleeping"
    assert pet.fetch({"state": "working"}, _ctx(None))["state"] == "working"


def test_declares_refresh_and_push_channel(pet):
    # auto must notice a new push or three quiet minutes within 30 s; the page needs only the
    # time of the push, so the server keeps no fields of it.
    assert pet.default_refresh == 30
    assert pet.push_keys == {"claude": ()}
    assert pet.skip_unchanged


def test_validate_accepts(pet):
    for options in ({}, {"state": "auto"}, {"state": "working", "scale": 3},
                    {"state": "sleeping", "scale": 6, "lang": "en"}):
        pet.validate(options)


def test_config_with_common_page_keys_loads(tmp_path):
    # duration, refresh and time_format never reach validate(), so they stay allowed.
    from glancebox.config import load_config
    from glancebox.pages import validate_config
    p = tmp_path / "config.yaml"
    p.write_text("pages:\n  - {type: pet, state: working, scale: 5, lang: en, duration: 20, "
                 "refresh: 60, time_format: 12h}\n")
    cfg = load_config(p)
    cfg = validate_config(cfg, load_page_types([PAGES_DIR]))
    assert cfg.pages[0].options == {"state": "working", "scale": 5, "lang": "en"}


def test_validate_rejects(pet):
    for options, word in (({"state": "waiting"}, "state"), ({"state": "busy"}, "state"),
                          ({"scale": 2}, "scale"), ({"scale": 7}, "scale"),
                          ({"scale": "4"}, "scale"), ({"scale": True}, "scale"),
                          ({"lang": "fr"}, "lang"), ({"fps": 6}, "unknown key 'fps'"),
                          ({"stat": "working"}, "unknown key 'stat'")):
        with pytest.raises(ValueError, match=word):
            pet.validate(options)


def test_texts_in_both_languages(pet):
    de = pet.fetch({"state": "working"}, _ctx(None, "de"))
    en = pet.fetch({"state": "working"}, _ctx(None, "en"))
    assert (de["text"], en["text"]) == ("Claude arbeitet", "Claude is working")
    assert pet.fetch({"state": "sleeping", "lang": "en"}, _ctx(None))["text"] == "Claude is asleep"
    assert pet.fetch({"state": "sleeping"}, _ctx(None))["text"] == "Claude schläft"


def test_sheets_have_several_distinct_frames(pet):
    for state in ("working", "sleeping", "waiting"):
        uri, n = _module().sheet(state)
        assert uri.startswith("data:image/png;base64,")
        frames = _module().frames(state)
        assert n == len(frames) >= 2
        assert all(f.size == (32, 32) for f in frames)
        assert len({f.tobytes() for f in frames}) > 1, state


def test_fetch_sizes_follow_scale(pet):
    data = pet.fetch({"state": "working", "scale": 5}, _ctx(None))
    assert data["size"] == 160
    assert data["ms"] == round(data["frames"] * 1000 / 6)


async def _render(pet, options: dict):
    data = pet.fetch(options, _ctx(None, "en"))
    html = _jinja_env([PAGES_DIR / "pet"]).get_template("template.html").render(**data)
    async with Renderer() as renderer:
        jpeg, loops = await renderer.render_html_loops(html, label="pet")
    return data, html, jpeg, loops


@pytest.mark.browser
async def test_pet_loop_is_stored_small(pet):
    data, html, _jpeg, loops = await _render(pet, {"state": "working"})
    assert loops is not None and len(loops.captures) == 1
    region = loops.captures[0].region
    assert (region.w, region.h, region.scale) == (128, 128, 4)
    assert region.frames == data["frames"]
    assert len(loops.blob) <= 8_000
    # Stored at 32x32 and scaled back up, every frame equals the full-size capture.
    async with Renderer() as renderer:
        _j, full = await renderer.render_html_loops(
            html.replace('data-scale="4"', 'data-scale="1"'), label="pet full")
    assert full.captures[0].region.scale == 1
    for small, big in zip(loops.captures[0].frames, full.captures[0].frames, strict=True):
        assert small.tobytes() == big.tobytes()
    # and it is the owl as drawn, frame by frame
    for shown, drawn in zip(loops.captures[0].frames, _module().frames("working"), strict=True):
        assert shown.tobytes() == drawn.resize((128, 128), Image.Resampling.NEAREST).tobytes()


@pytest.mark.browser
async def test_pet_scale_6_fits_the_screen(pet):
    _data, _html, jpeg, loops = await _render(pet, {"state": "sleeping", "scale": 6})
    region = loops.captures[0].region
    assert (region.w, region.h, region.scale) == (192, 192, 6)
    assert region.y + region.h <= 200
    label = Image.open(io.BytesIO(jpeg)).convert("L").crop((0, 200, 240, 240))
    assert label.getextrema()[1] > 100  # the text below the owl is there
