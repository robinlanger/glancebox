import dataclasses
import io
import logging
from datetime import datetime
from pathlib import Path

from PIL import Image

from glancebox.anim import Anim, Track
from glancebox.config import AppConfig, PageConfig
from glancebox.frames import FrameStore, refresh_once
from glancebox.pages import PageContext, PageType


class FakeRenderer:
    def __init__(self, fail_html: set[str] | None = None):
        self.html_calls: list[str] = []
        self.url_calls: list[str] = []
        self.fail_html = fail_html or set()

    async def render_html(self, html, timeout_s=10):
        self.html_calls.append(html)
        for marker in self.fail_html:
            if marker in html:
                raise RuntimeError("boom")
        return b"jpeg:" + html.encode()

    async def render_html_loops(self, html, timeout_s=10, label=""):
        return await self.render_html(html, timeout_s), None

    async def render_url(self, url, wait_ms, wait_for, timeout_s):
        self.url_calls.append(url)
        return b"url:" + url.encode()


def make_cfg(*pages: PageConfig) -> AppConfig:
    return AppConfig(30, "Europe/Berlin", "de", tuple(pages), ())


def script_type(tmp_path: Path, name: str, fetch, template="<p>{{ v }}</p>",
                skip_unchanged=False) -> PageType:
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    if template is not None:
        (d / "template.html").write_text(template)
    return PageType(name, "script", fetch=fetch, template_path=d / "template.html",
                    skip_unchanged=skip_unchanged)


def page(index, type_, refresh=60, **options) -> PageConfig:
    return PageConfig(index, type_, options, 30, refresh, True)


async def test_refresh_respects_interval(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "x"})
    cfg = make_cfg(page(0, "a", 60))
    r, store = FakeRenderer(), FrameStore(2)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    await refresh_once(cfg, {"a": t}, r, store, 30)
    assert len(r.html_calls) == 1
    await refresh_once(cfg, {"a": t}, r, store, 61)
    assert len(r.html_calls) == 2
    assert store.get(0, 61).jpeg.startswith(b"jpeg:")


async def test_failing_page_does_not_block_others(tmp_path):
    def bad(o, c):
        raise ValueError("nope")

    types = {"bad": script_type(tmp_path, "bad", bad),
             "ok": script_type(tmp_path, "ok", lambda o, c: {"v": "fine"})}
    cfg = make_cfg(page(0, "bad"), page(1, "ok"))
    store = FrameStore(2)
    await refresh_once(cfg, types, FakeRenderer(), store, 0)
    assert store.available(0) == [False, True]
    assert "nope" in store.last_error(0)
    assert store.last_error(1) is None


async def test_render_failure_keeps_last_good_frame(tmp_path):
    n = {"i": 0}

    def fetch(o, c):
        n["i"] += 1
        return {"v": "bad" if n["i"] > 1 else "good"}

    t = script_type(tmp_path, "a", fetch)
    cfg = make_cfg(page(0, "a", 10))
    store, r = FrameStore(2), FakeRenderer(fail_html={"bad"})
    await refresh_once(cfg, {"a": t}, r, store, 0)
    await refresh_once(cfg, {"a": t}, r, store, 11)
    assert store.get(0, 11).jpeg == b"jpeg:<p>good</p>"
    assert store.last_error(0) is not None


async def test_missing_template_fails_page_only(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {}, template=None)
    ok = PageType("url", "url")
    cfg = make_cfg(page(0, "a"), page(1, "url", url="http://x"))
    store, r = FrameStore(2), FakeRenderer()
    await refresh_once(cfg, {"a": t, "url": ok}, r, store, 0)
    assert store.available(0) == [False, True]
    assert store.last_error(0)
    assert r.url_calls == ["http://x"]


async def test_fetch_timeout(tmp_path, monkeypatch):
    from glancebox import frames
    monkeypatch.setattr(frames, "FETCH_TIMEOUT_S", 0.05)
    import time
    t = script_type(tmp_path, "a", lambda o, c: time.sleep(0.3) or {"v": 1})
    store = FrameStore(1)
    await refresh_once(make_cfg(page(0, "a")), {"a": t}, FakeRenderer(), store, 0)
    assert store.available(0) == [False]
    assert store.last_error(0)


async def test_context_uses_page_lang_and_tz(tmp_path):
    seen = {}

    def fetch(o, c):
        seen["ctx"] = c
        return {"v": 1}

    t = script_type(tmp_path, "a", fetch)
    cfg = make_cfg(page(0, "a", lang="en"))
    await refresh_once(cfg, {"a": t}, FakeRenderer(), FrameStore(2), 0)
    assert seen["ctx"].lang == "en"
    assert seen["ctx"].now.tzinfo is not None
    assert seen["ctx"].timezone == "Europe/Berlin"


async def test_context_time_format_page_wins(tmp_path):
    seen = []

    def fetch(o, c):
        seen.append((c.time_format, c.clock(), c.clock(datetime(2026, 1, 1, 21, 10))))
        return {"v": 1}

    t = script_type(tmp_path, "a", fetch)
    cfg = dataclasses.replace(
        make_cfg(page(0, "a"), dataclasses.replace(page(1, "a"), time_format="24h")),
        time_format="12h")
    await refresh_once(cfg, {"a": t}, FakeRenderer(), FrameStore(2), 0)
    # now = epoch 0 = 01:00 in Europe/Berlin
    assert seen == [("12h", "1:00 AM", "9:10 PM"), ("24h", "01:00", "21:10")]


def test_context_defaults_to_24h():
    ctx = PageContext(datetime(2026, 11, 28, 14, 5), "de", "Europe/Berlin")
    assert (ctx.time_format, ctx.clock()) == ("24h", "14:05")


def test_available_is_sized_by_page_count():
    assert FrameStore(3).available(0) == [False, False, False]


def test_stale_after_600s():
    store = FrameStore(2)
    store.put(0, b"x", 0)
    assert store.get(0, 599) is not None
    assert store.get(0, 601) is None


def test_etag_changes_across_store_instances():
    a, b = FrameStore(2), FrameStore(2)
    a.put(0, b"same", 0)
    b.put(0, b"same", 0)
    assert a.get(0, 0).etag != b.get(0, 0).etag


def test_static_error_frame_is_valid_jpeg():
    store = FrameStore(2)
    img = Image.open(io.BytesIO(store.error_frame.jpeg))
    assert img.format == "JPEG" and img.size == (240, 240)


async def test_build_error_frame_uses_renderer():
    r = FakeRenderer()
    store = FrameStore(2)
    await store.build_error_frame(r)
    assert store.error_frame.jpeg.startswith(b"jpeg:")
    assert "Keine Daten" in r.html_calls[0]


async def test_build_error_frame_failure_keeps_fallback():
    r = FakeRenderer(fail_html={"Keine"})
    store = FrameStore(2)
    before = store.error_frame
    await store.build_error_frame(r)
    assert store.error_frame is before


async def test_refresh_error_redacts_urls(tmp_path, caplog):
    from glancebox.render import RenderError

    class LeakyRenderer(FakeRenderer):
        async def render_url(self, url, wait_ms, wait_for, timeout_s):
            raise RenderError(f"render failed: net::ERR at {url}")

    cfg = make_cfg(page(0, "url", url="http://h/x?token=abc"))
    store = FrameStore(1)
    caplog.set_level(logging.WARNING)
    await refresh_once(cfg, {"url": PageType("url", "url")}, LeakyRenderer(), store, 0)
    assert "http://h/x?***" in store.last_error(0)
    assert "abc" not in store.last_error(0)
    assert "refresh failed" in caplog.text
    assert "abc" not in caplog.text


async def test_refresh_error_redacts_schemeless_request_url(tmp_path, caplog):
    import socket

    from glancebox import http

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    def fetch(o, c):  # the value comes from options, so the traceback's source lines lack it
        http.get_json(f"http://127.0.0.1:{port}/api/x", params={"lat": o["lat"]}, timeout=2)

    t = script_type(tmp_path, "a", fetch)
    store = FrameStore(1)
    caplog.set_level(logging.WARNING)
    await refresh_once(make_cfg(page(0, "a", lat="48.1234")), {"a": t}, FakeRenderer(), store, 0)
    assert "ConnectionError" in store.last_error(0)
    assert "48.1234" not in store.last_error(0)
    assert "refresh failed" in caplog.text and "48.1234" not in caplog.text


def _load_remote(url):
    raise ValueError(f"cannot load {url}")


async def test_refresh_failure_logs_redacted_traceback_at_warning(tmp_path, caplog):
    t = script_type(tmp_path, "a", lambda o, c: _load_remote(o["src"]))
    store = FrameStore(1)
    caplog.set_level(logging.INFO)
    cfg = make_cfg(page(0, "a", src="http://h/x?token=abc"))
    await refresh_once(cfg, {"a": t}, FakeRenderer(), store, 0)
    records = [r for r in caplog.records if r.name == "glancebox.frames"]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    text = records[0].getMessage()
    first, _, trace = text.partition("\n")
    assert first == "pages[0] (a): refresh failed: ValueError: cannot load http://h/x?***"
    assert "Traceback (most recent call last)" in trace
    assert "_load_remote" in trace and "test_frames.py" in trace
    assert "http://h/x?***" in trace
    assert "abc" not in caplog.text


ANIM = Anim("0b0d12", "232a38", (Track(64, 67, 85, 15, "r", "ffb020", 48),))
HEADER = "1;0b0d12;232a38;64,67,85,15,r,ffb020,48"


async def test_anim_from_fetch_reaches_the_frame_not_the_template(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "x", "_anim": ANIM},
                    template="<p>{{ v }}{{ _anim is defined }}</p>")
    r, store = FakeRenderer(), FrameStore(1)
    await refresh_once(make_cfg(page(0, "a", 5)), {"a": t}, r, store, 0)
    assert store.get(0, 0).anim == HEADER
    assert r.html_calls == ["<p>xFalse</p>"]


async def test_invalid_anim_is_dropped_and_logged(tmp_path, caplog):
    bad = Anim("0b0d12", "232a38", (Track(64, 67, 85, 15, "r", "ffb020", 0),))
    t = script_type(tmp_path, "a", lambda o, c: {"v": "x", "_anim": bad})
    store = FrameStore(1)
    with caplog.at_level(logging.WARNING):
        await refresh_once(make_cfg(page(0, "a", 5)), {"a": t}, FakeRenderer(), store, 0)
    assert store.get(0, 0).anim is None and store.last_error(0) is None
    assert "X-Anim" in caplog.text and "speed" in caplog.text


async def test_unchanged_data_keeps_image_and_updates_anim(tmp_path):
    speeds = iter([48, 51, 51])
    values = iter(["x", "x", "y"])

    def fetch(o, c):
        tr = Track(64, 67, 85, 15, "r", "ffb020", next(speeds))
        return {"v": next(values), "_anim": Anim("0b0d12", "232a38", (tr,))}

    t = script_type(tmp_path, "a", fetch, skip_unchanged=True)
    cfg, r, store = make_cfg(page(0, "a", 5)), FakeRenderer(), FrameStore(1)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    first = store.get(0, 0)
    await refresh_once(cfg, {"a": t}, r, store, 5)
    second = store.get(0, 5)
    assert len(r.html_calls) == 1 and second.etag == first.etag
    assert second.anim.endswith(",51") and second.rendered_at == 5   # stays fresh
    await refresh_once(cfg, {"a": t}, r, store, 10)
    assert len(r.html_calls) == 2 and store.get(0, 10).etag != first.etag


async def test_unchanged_data_still_renders_without_the_hook(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "x"})
    cfg, r, store = make_cfg(page(0, "a", 5)), FakeRenderer(), FrameStore(1)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    await refresh_once(cfg, {"a": t}, r, store, 5)
    assert len(r.html_calls) == 2


def make_loops(seed: int = 0):
    """A real Loops for one 8x8 region with two frames; the seed changes the pixels."""
    from glancebox import loops

    region = loops.Region(0, 0, 8, 8, 2, 100, 4, 1, "")
    frames = tuple(Image.new("RGB", (8, 8), ((seed * 7 + i * 90) % 256, seed % 256, 40))
                   for i in range(2))
    return loops.build([loops.Capture(region, frames)])


class LoopRenderer(FakeRenderer):
    """Fake renderer that also captures loops; a new Loops per call unless fixed."""

    def __init__(self, fixed=None):
        super().__init__()
        self.loop_calls = 0
        self.fixed = fixed

    async def render_html_loops(self, html, timeout_s=10, label=""):
        self.loop_calls += 1
        jpeg = await self.render_html(html, timeout_s)
        return jpeg, self.fixed if self.fixed is not None else make_loops(self.loop_calls)


def test_put_with_loops_changes_etag_and_serves_blob():
    lp = make_loops()
    store = FrameStore(2)
    store.put(0, b"jpeg", 0)
    plain = store.get(0, 0).etag
    store.put(1, b"jpeg", 0, loops=lp)
    frame = store.get(1, 0)
    assert frame.loops is lp
    assert frame.etag == plain + lp.hash[:8]
    assert store.loop_blob(lp.hash) == lp.blob


def test_loop_blob_unknown_is_none():
    store = FrameStore(1)
    assert store.loop_blob("0123456789abcdef") is None
    store.put(0, b"jpeg", 0, loops=make_loops())
    assert store.loop_blob("0123456789abcdef") is None


async def test_refresh_stores_loops_and_keeps_them_on_skip_unchanged(tmp_path):
    values = iter(["x", "x", "y"])
    t = script_type(tmp_path, "a", lambda o, c: {"v": next(values)}, skip_unchanged=True)
    cfg, r, store = make_cfg(page(0, "a", 5)), LoopRenderer(), FrameStore(1)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    first = store.get(0, 0)
    assert first.loops is not None and r.loop_calls == 1
    await refresh_once(cfg, {"a": t}, r, store, 5)
    second = store.get(0, 5)
    assert r.loop_calls == 1 and second.loops is first.loops and second.etag == first.etag
    await refresh_once(cfg, {"a": t}, r, store, 10)
    assert r.loop_calls == 2 and store.get(0, 10).loops.hash != first.loops.hash


async def test_refresh_without_animations_never_calls_render_html_loops(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "x"})
    cfg = dataclasses.replace(make_cfg(page(0, "a", 5)), animations=False)
    r, store = LoopRenderer(), FrameStore(1)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    assert r.loop_calls == 0 and len(r.html_calls) == 1
    assert store.get(0, 0).loops is None
    # A renderer without render_html_loops still works when animations are off.
    plain = FrameStore(1)
    await refresh_once(cfg, {"a": t}, FakeRenderer(), plain, 0)
    assert plain.get(0, 0).jpeg.startswith(b"jpeg:")


async def test_guard_blocks_31st_new_loop_of_a_page(tmp_path, caplog):
    counter = iter(range(1000))
    t = script_type(tmp_path, "a", lambda o, c: {"v": next(counter)})
    cfg, r, store = make_cfg(page(0, "a", 1)), LoopRenderer(), FrameStore(1)
    for now in range(30):
        await refresh_once(cfg, {"a": t}, r, store, now)
        assert store.get(0, now).loops is not None
    with caplog.at_level(logging.WARNING, logger="glancebox.frames"):
        await refresh_once(cfg, {"a": t}, r, store, 30)
        await refresh_once(cfg, {"a": t}, r, store, 31)
    assert store.get(0, 31).loops is None
    assert store.get(0, 31).jpeg.startswith(b"jpeg:") and store.last_error(0) is None
    warnings = [rec for rec in caplog.records if "loop" in rec.getMessage()]
    assert len(warnings) == 1 and "pages[0]" in warnings[0].getMessage()


class FlakyLoopRenderer(LoopRenderer):
    """The first capture fails (no loops), later ones succeed with the same loops."""

    async def render_html_loops(self, html, timeout_s=10, label=""):
        self.loop_calls += 1
        jpeg = await self.render_html(html, timeout_s)
        return jpeg, None if self.loop_calls == 1 else make_loops(0)


async def test_skip_unchanged_page_without_loops_renders_again_after_10_minutes(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "same"}, skip_unchanged=True)
    cfg, r, store = make_cfg(page(0, "a", 5)), FlakyLoopRenderer(), FrameStore(1)
    await refresh_once(cfg, {"a": t}, r, store, 0)
    assert store.get(0, 0).loops is None and r.loop_calls == 1
    await refresh_once(cfg, {"a": t}, r, store, 595)
    assert r.loop_calls == 1  # within 10 minutes: the unchanged frame stays
    await refresh_once(cfg, {"a": t}, r, store, 600)
    assert r.loop_calls == 2 and store.get(0, 600).loops is not None
    for now in (605, 1200, 1800):  # with loops: unchanged data never renders again
        await refresh_once(cfg, {"a": t}, r, store, now)
    assert r.loop_calls == 2


async def test_skip_unchanged_without_animations_never_retries(tmp_path):
    t = script_type(tmp_path, "a", lambda o, c: {"v": "same"}, skip_unchanged=True)
    cfg = dataclasses.replace(make_cfg(page(0, "a", 5)), animations=False)
    r, store = LoopRenderer(), FrameStore(1)
    for now in (0, 600, 1200):
        await refresh_once(cfg, {"a": t}, r, store, now)
    assert len(r.html_calls) == 1
