"""The animated regions of the built-in pages, rendered from the preview samples.

The device keeps one flash file per distinct loop hash, so a region's pixels must never depend
on live data (time, temperature, departures, progress) in any frame.
"""
import importlib.util
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from glancebox.config import AppConfig, PageConfig
from glancebox.frames import FrameStore, refresh_once
from glancebox.loops import Loops
from glancebox.pages import PageType
from glancebox.render import Renderer

pytestmark = pytest.mark.browser

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "render_previews.py"


def _load():
    spec = importlib.util.spec_from_file_location("render_previews", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rp = _load()
ANIMATED = ["clock", "clock-12h", "weather", "bahn", "kuma-ok", "kuma-down",
            "printer-printing", "pet", "pet-sleeping"]


async def loops_of(name: str, data_override: dict | None = None) -> Loops | None:
    """The loops of sample `name`, its data updated with `data_override`, rendered like
    tools/render_previews.py does. A fresh renderer each time, so no capture is reused."""
    ptype, options, data = saved = rp.SAMPLES[name]
    rp.SAMPLES[name] = (ptype, options, {**data, **(data_override or {})})
    try:
        html, _anim = rp.sample_html(name)
    finally:
        rp.SAMPLES[name] = saved
    async with Renderer() as renderer:
        _jpeg, loops = await renderer.render_html_loops(html, label=name)
    return loops


@pytest.mark.parametrize("name", ANIMATED)
async def test_page_has_loop(name):
    loops = await loops_of(name)
    assert loops is not None
    assert len(loops.captures) == 1


@pytest.mark.parametrize("name", ANIMATED)
async def test_still_is_deterministic(name):
    # Frame 0 is the still: a still that differs by a pixel is another flash file on the device.
    hashes = {(await loops_of(name)).hash for _ in range(4)}
    assert len(hashes) == 1


async def test_clock_colon_hash_is_the_same_at_any_time():
    hashes = {(await loops_of("clock", {"time": t})).hash
              for t in ("09:05", "11:11", "20:48", "00:00")}
    assert len(hashes) == 1


async def test_clock_12h_colon_hash_is_the_same_at_any_time():
    hashes = {(await loops_of("clock-12h", {"time": t})).hash
              for t in ("1:11", "9:05", "10:48", "12:00")}
    assert len(hashes) == 1


async def test_weather_hash_ignores_temperature():
    warm = await loops_of("weather", {"temp": 11, "desc": "Partly cloudy", "clock": "14:32"})
    cold = await loops_of("weather", {"temp": -3, "desc": "Partly cloudy, light wind",
                                      "clock": "09:58"})
    assert warm.hash == cold.hash


async def test_bahn_hash_ignores_departures():
    rows = rp.SAMPLES["bahn"][2]["rows"]
    full = await loops_of("bahn")
    other = await loops_of("bahn", {"title": "Ostdorf Hauptbahnhof", "clock": "23:59",
                                    "rows": rows[2:3]})
    assert full.hash == other.hash


async def test_kuma_down_has_dots_region():
    loops = await loops_of("kuma-down")
    region = loops.captures[0].region
    assert region.w <= 16  # the dots column only, no service names
    assert region.frames == 2 and region.ms == 500
    # the dots blink: the two frames differ
    first, second = loops.captures[0].frames
    assert first.tobytes() != second.tobytes()


async def test_kuma_down_hash_ignores_names():
    down = rp.SAMPLES["kuma-down"][2]["down"]
    a = await loops_of("kuma-down")
    b = await loops_of("kuma-down", {"down": [{"name": "Mail", "since": "1 min"},
                                              {"name": "Wiki", "since": "2 d"}],
                                     "up": 3, "total": 5})
    assert len(down) == 2
    assert a.hash == b.hash


@pytest.mark.parametrize("name", ["printer-idle", "printer-finished", "printer-error"])
async def test_printer_idle_and_finished_have_no_loop(name):
    assert await loops_of(name) is None


async def test_printer_hash_ignores_progress():
    early = await loops_of("printer-printing", {"progress": 10.0, "remaining_s": 9000,
                                                "layer": (12, 240)})
    late = await loops_of("printer-printing", {"progress": 70.0, "remaining_s": 1200,
                                               "layer": (170, 240)})
    assert early.hash == late.hash


async def test_printer_mark_is_small_and_in_the_header():
    region = (await loops_of("printer-printing")).captures[0].region
    assert region.w <= 16 and region.h <= 16
    assert region.y + region.h <= 34


async def test_every_loop_is_small():
    for name in rp.SAMPLES:
        loops = await loops_of(name)
        if loops is not None:
            assert len(loops.blob) <= 80_000, name


class _LoopingPage(BaseHTTPRequestHandler):
    def do_GET(self):
        body = (b"<style>@keyframes b{to{opacity:0}}</style>"
                b"<div data-loop='1000' style='width:40px;height:40px;background:red;"
                b"animation:b 1s infinite'></div>")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


async def test_energy_and_url_pages_have_no_loop():
    assert await loops_of("energy") is None
    srv = HTTPServer(("127.0.0.1", 0), _LoopingPage)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}/"
        cfg = AppConfig(30, "Europe/Berlin", "de",
                        (PageConfig(0, "url", {"url": url}, 30, 60, True),), ())
        assert cfg.animations
        store = FrameStore(1)
        async with Renderer() as renderer:
            await refresh_once(cfg, {"url": PageType("url", "url")}, renderer, store, 0)
        frame = store.get(0, 0)
        assert frame is not None and frame.loops is None
    finally:
        srv.shutdown()


async def test_weather_bolt_is_lit_in_the_still():
    # The still is frame 0; old firmware and `animations: false` show only that.
    loops = await loops_of("weather", {"icon": "thunder"})

    def lit(frame):
        rgb = frame.convert("RGB")
        return sum(1 for x in range(rgb.width) for y in range(rgb.height)
                   if (px := rgb.getpixel((x, y)))[0] > 200 and px[1] > 170 and px[2] < 80)

    counts = [lit(f) for f in loops.captures[0].frames]
    assert counts[0] > 20 and counts[0] == max(counts)
    assert min(counts) < counts[0] / 2  # it does flicker
