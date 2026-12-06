import io
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from glancebox.agents import AgentBoard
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


T = NOW.timestamp()


def _ctx(age_s: float | None, lang: str = "de", board: AgentBoard | None = None,
         now: float = T) -> PageContext:
    """Context at `now` whose last push on the claude channel is age_s seconds older than T
    (None: no push), with `board` as the agent board (default: empty)."""
    def pushed(channel: str) -> Pushed | None:
        if channel != "claude" or age_s is None:
            return None
        return Pushed({}, T - age_s)
    when = datetime.fromtimestamp(now, NOW.tzinfo)
    return PageContext(when, lang, "Europe/Berlin", pushed=pushed,
                       agents=board if board is not None else AgentBoard())


def _board(*events) -> AgentBoard:
    """Board fed with (agent, session, state, seconds after T)."""
    b = AgentBoard()
    for agent, session, state, dt in events:
        assert b.update(agent, session, state, T + dt)
    return b


def test_auto_is_working_right_after_a_push(pet):
    data = pet.fetch({}, _ctx(10))
    assert data["state"] == "working"
    assert data["text"] == "Claude arbeitet"


def test_auto_sleeps_after_three_minutes(pet):
    assert pet.fetch({}, _ctx(181))["state"] == "sleeping"
    assert pet.fetch({"state": "auto"}, _ctx(None))["state"] == "sleeping"


def test_fallback_reports_when_the_push_runs_out(pet):
    data = pet.fetch({}, _ctx(10))
    assert data["_next_change"] == T + 170
    assert data["_attention"] is False
    assert "_next_change" not in pet.fetch({}, _ctx(None))


def test_fallback_without_the_hook_ignores_pushes_for_codex(pet):
    data = pet.fetch({"agent": "codex"}, _ctx(10))
    assert (data["state"], data["text"]) == ("sleeping", "Codex schläft")
    assert pet.fetch({"agent": "claude"}, _ctx(10))["state"] == "working"


@pytest.mark.parametrize("state, de, en", [
    ("working", "Claude arbeitet", "Claude is working"),
    ("waiting", "Claude braucht dich", "Claude needs you"),
    ("done", "Claude ist fertig", "Claude is done"),
])
def test_auto_follows_the_board(pet, state, de, en):
    b = _board(("claude", "s", state, 0))
    data = pet.fetch({}, _ctx(None, "de", b, T + 1))
    assert (data["state"], data["text"]) == (state, de)
    assert pet.fetch({}, _ctx(None, "en", b, T + 1))["text"] == en


def test_board_wins_over_the_old_rule_once_the_hook_reported(pet):
    # A fresh usage-hook push would mean "working", but the agent hook said "done" long ago.
    b = _board(("claude", "s", "done", -3600))
    assert pet.fetch({}, _ctx(5, board=b))["state"] == "sleeping"


def test_board_filter_and_agent_name(pet):
    b = _board(("codex", "x", "waiting", 0), ("claude", "c", "working", 1))
    assert pet.fetch({}, _ctx(None, board=b, now=T + 2))["text"] == "Codex braucht dich"
    assert pet.fetch({"agent": "claude"}, _ctx(None, board=b, now=T + 2))["text"] \
        == "Claude arbeitet"
    data = pet.fetch({"agent": "codex", "lang": "en"}, _ctx(None, board=b, now=T + 2))
    assert data["text"] == "Codex needs you"
    # sleeping names the agent of the filter, Claude for any
    b = _board(("codex", "x", "end", 0))
    assert pet.fetch({}, _ctx(None, board=b, now=T + 1))["text"] == "Claude schläft"
    assert pet.fetch({"agent": "codex"}, _ctx(None, board=b, now=T + 1))["text"] \
        == "Codex schläft"


def test_codex_hook_alone_does_not_switch_off_the_claude_fallback(pet):
    b = _board(("codex", "x", "done", -3600))
    assert pet.fetch({"agent": "claude"}, _ctx(5, board=b))["state"] == "working"
    assert pet.fetch({}, _ctx(5, board=b))["state"] == "sleeping"  # any: the board knows


def test_waiting_asks_for_attention_for_five_minutes(pet):
    b = _board(("claude", "s", "waiting", 0), ("claude", "s", "waiting", 200))
    data = pet.fetch({}, _ctx(None, board=b, now=T + 10))
    assert data["_attention"] is True
    assert data["_next_change"] == T + 300
    data = pet.fetch({}, _ctx(None, board=b, now=T + 299))
    assert data["_attention"] is True
    data = pet.fetch({}, _ctx(None, board=b, now=T + 300))
    assert (data["state"], data["_attention"]) == ("waiting", False)
    assert data["_next_change"] == T + 200 + 1800  # the board's own end of waiting


def test_done_asks_for_attention_for_twenty_seconds(pet):
    b = _board(("claude", "s", "done", 0))
    data = pet.fetch({}, _ctx(None, board=b, now=T + 5))
    assert (data["_attention"], data["_next_change"]) == (True, T + 20)
    data = pet.fetch({}, _ctx(None, board=b, now=T + 20))
    assert (data["state"], data["_attention"], data["_next_change"]) == ("done", False, T + 60)
    data = pet.fetch({}, _ctx(None, board=b, now=T + 60))
    assert (data["state"], data["_attention"]) == ("sleeping", False)
    assert "_next_change" not in data


def test_second_done_a_minute_later_does_not_ask_for_attention_again(pet):
    # Claude Code: done at Stop, done again at idle_prompt about 60 s later.
    b = _board(("claude", "s", "working", -30), ("claude", "s", "done", 0))
    assert b.update("claude", "s", "done", T + 62) is False  # ignored by the board
    data = pet.fetch({}, _ctx(None, board=b, now=T + 62))
    assert (data["state"], data["_attention"]) == ("sleeping", False)
    assert "_next_change" not in data


def test_working_never_asks_for_attention(pet):
    b = _board(("claude", "s", "working", 0))
    data = pet.fetch({}, _ctx(None, board=b, now=T + 1))
    assert (data["_attention"], data["_next_change"]) == (False, T + 600)


def test_next_change_is_the_earliest_and_always_in_the_future(pet):
    # waiting decides, so the end of the working session below (T + 10) changes nothing; the
    # board's next change is the end of waiting (T + 1800), attention ends before that.
    b = _board(("claude", "a", "waiting", 0), ("claude", "b", "working", -590))
    data = pet.fetch({}, _ctx(None, board=b, now=T + 1))
    assert data["_next_change"] == T + 300
    for dt in range(0, 2000, 7):
        data = pet.fetch({}, _ctx(None, board=b, now=T + dt))
        assert data.get("_next_change", math.inf) > T + dt


def test_fixed_state_ignores_the_board(pet):
    b = _board(("claude", "s", "waiting", 0))
    for state in ("working", "sleeping", "waiting", "done"):
        data = pet.fetch({"state": state}, _ctx(None, board=b, now=T + 1))
        assert data["state"] == state
        assert data["_attention"] is False
        assert "_next_change" not in data
    assert pet.fetch({"state": "done", "agent": "codex"}, _ctx(None))["text"] \
        == "Codex ist fertig"
    assert pet.fetch({"state": "done", "agent": "claude"}, _ctx(None))["text"] \
        == "Claude ist fertig"


def test_fixed_state_ignores_pushes(pet):
    assert pet.fetch({"state": "sleeping"}, _ctx(1))["state"] == "sleeping"
    assert pet.fetch({"state": "working"}, _ctx(None))["state"] == "working"


def test_declares_refresh_push_channels_and_live_poll(pet):
    # auto must notice a new push or three quiet minutes within 30 s; the page needs only the
    # time of a claude push, so the server keeps no fields of it. The agent channel feeds the
    # board, which the server fills itself.
    assert pet.default_refresh == 30
    assert pet.push_keys == {"claude": (), "agent": ("agent", "session", "state")}
    assert pet.skip_unchanged
    assert pet.live_poll == 3


def test_validate_accepts(pet):
    for options in ({}, {"state": "auto"}, {"state": "working", "scale": 3},
                    {"state": "sleeping", "scale": 6, "lang": "en"}, {"state": "waiting"},
                    {"state": "done", "agent": "codex"}, {"agent": "any"},
                    {"agent": "claude"}):
        pet.validate(options)


def test_config_with_common_page_keys_loads(tmp_path):
    # duration, refresh and time_format never reach validate(), so they stay allowed.
    from glancebox.config import load_config
    from glancebox.pages import validate_config
    p = tmp_path / "config.yaml"
    p.write_text("pages:\n  - {type: pet, state: working, scale: 5, lang: en, duration: 20, "
                 "refresh: 60, time_format: 12h, takeover: true, agent: codex}\n")
    cfg = load_config(p)
    cfg = validate_config(cfg, load_page_types([PAGES_DIR]))
    assert cfg.pages[0].options == {"state": "working", "scale": 5, "lang": "en",
                                    "agent": "codex"}
    assert cfg.pages[0].takeover is True


def test_validate_rejects(pet):
    for options, word in (({"state": "busy"}, "state"), ({"state": "end"}, "state"),
                          ({"agent": "gemini"}, "agent"), ({"agent": None}, "agent"),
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
    for state in ("working", "sleeping", "waiting", "done"):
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
@pytest.mark.parametrize("state", ["working", "sleeping", "waiting", "done"])
async def test_every_pet_loop_is_captured_as_drawn(pet, state):
    data, _html, _jpeg, loops = await _render(pet, {"state": state})
    assert loops is not None and len(loops.captures) == 1
    assert loops.captures[0].region.frames == data["frames"] == 12
    assert len(loops.blob) <= 8_000, len(loops.blob)
    for shown, drawn in zip(loops.captures[0].frames, _module().frames(state), strict=True):
        assert shown.tobytes() == drawn.resize((128, 128), Image.Resampling.NEAREST).tobytes()


@pytest.mark.browser
async def test_pet_scale_6_fits_the_screen(pet):
    _data, _html, jpeg, loops = await _render(pet, {"state": "sleeping", "scale": 6})
    region = loops.captures[0].region
    assert (region.w, region.h, region.scale) == (192, 192, 6)
    assert region.y + region.h <= 200
    label = Image.open(io.BytesIO(jpeg)).convert("L").crop((0, 200, 240, 240))
    assert label.getextrema()[1] > 100  # the text below the owl is there
