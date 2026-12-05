import asyncio
import io
import random
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page

from glancebox import loops as loops_module
from glancebox.render import (
    MAX_JPEG_BYTES,
    Renderer,
    RenderError,
    ReuseCache,
    browser_env,
    encode_jpeg,
    page_host,
)


def test_encode_jpeg_baseline_and_size():
    rnd = random.Random(1)
    img = Image.frombytes("RGB", (240, 240), bytes(rnd.randrange(256) for _ in range(240 * 240 * 3)))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    out = encode_jpeg(buf.getvalue())
    assert len(out) <= MAX_JPEG_BYTES
    res = Image.open(io.BytesIO(out))
    assert not res.info.get("progressive")
    assert res.size == (240, 240)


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
    for _ in range(1500):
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


def _jpeg_size(img, quality, subsampling):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, progressive=False, optimize=True,
             subsampling=subsampling)
    return buf.tell()


def test_encode_jpeg_half_chroma_when_full_chroma_below_75():
    # A noise band: 4:4:4 fits, but only below quality 75, so 4:2:0 wins.
    rnd = random.Random(3)
    img = Image.new("RGB", (240, 240), (0, 0, 0))
    band = Image.frombytes("RGB", (240, 100), bytes(rnd.randrange(256) for _ in range(240 * 100 * 3)))
    img.paste(band, (0, 70))
    assert _jpeg_size(img, 40, 0) <= MAX_JPEG_BYTES < _jpeg_size(img, 75, 0)
    out = encode_jpeg(_png(img))
    assert len(out) <= MAX_JPEG_BYTES
    assert _sampling(out) == (2, 2)


def test_encode_jpeg_raises_when_nothing_fits(monkeypatch):
    monkeypatch.setattr("glancebox.render.MAX_JPEG_BYTES", 500)
    rnd = random.Random(1)
    img = Image.frombytes("RGB", (240, 240), bytes(rnd.randrange(256) for _ in range(240 * 240 * 3)))
    with pytest.raises(RenderError):
        encode_jpeg(_png(img))


@pytest.mark.parametrize("url,expected", [
    ("http://Example.ORG./x", "example.org"),
    ("http://Bücher.example:8123/x", "xn--bcher-kva.example"),
    ("http://[::1]:8080/", "::1"),
    ("http://192.168.1.20:3000/d", "192.168.1.20"),
    ("http://a..b/", "a..b"),  # not encodable: left unchanged (the proxy refuses it anyway)
    ("http://[/", None),
    ("about:blank", None),
])
def test_page_host(url, expected):
    assert page_host(url) == expected


@pytest.mark.browser
async def test_render_html_umlauts():
    async with Renderer() as r:
        out = await r.render_html("<p>Grüße</p>")
    img = Image.open(io.BytesIO(out))
    assert img.format == "JPEG"
    assert img.size == (240, 240)


@pytest.mark.browser
async def test_render_url_timeout_raises():
    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            time.sleep(5)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        async with Renderer() as r:
            t0 = time.monotonic()
            with pytest.raises(RenderError) as err:
                await r.render_url(f"http://127.0.0.1:{srv.server_port}/?token=abc", 0, None, 1)
            assert time.monotonic() - t0 < 3
            assert "abc" not in str(err.value)
    finally:
        srv.shutdown()


@pytest.mark.browser
async def test_render_url_wait_ms_exceeds_timeout_succeeds():
    class Fast(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"<p>ok</p>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Fast)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        async with Renderer() as r:
            out = await r.render_url(f"http://127.0.0.1:{srv.server_port}/", 4000, None, 1)
        assert Image.open(io.BytesIO(out)).size == (240, 240)
    finally:
        srv.shutdown()


@pytest.mark.browser
async def test_render_relaunches_dead_browser():
    async with Renderer() as r:
        await r._browser.close()  # simulates a crashed Chromium
        assert not r.healthy()
        out = await r.render_html("<p>again</p>")
        assert r.healthy()
    assert Image.open(io.BytesIO(out)).format == "JPEG"


class _Site:
    """A threaded HTTP server on 127.0.0.1 with fixed answers per path; records the paths."""

    def __init__(self, routes: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.seen: list[str] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site.seen.append(self.path)
                status, headers, body = routes.get(self.path, (404, {}, b""))
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def _html(body: str) -> tuple[int, dict[str, str], bytes]:
    return 200, {"Content-Type": "text/html"}, body.encode()


PNG = (200, {"Content-Type": "image/png"}, b"")


def _assert_reachable(host: str, port: int) -> None:
    # Proves the blocked request would have arrived if nothing stopped it.
    with socket.create_connection((host, port), timeout=2):
        pass


@pytest.mark.browser
async def test_url_page_cannot_reach_other_internal_target():
    internal = _Site({"/x.png": PNG})
    page = _Site({"/": _html(f'<img src="http://localhost:{internal.port}/x.png"><p>hi</p>')})
    try:
        _assert_reachable("localhost", internal.port)
        async with Renderer() as r:
            out = await r.render_url(f"http://127.0.0.1:{page.port}/", 0, None, 5)
        assert Image.open(io.BytesIO(out)).format == "JPEG"
        assert "/" in page.seen  # the page's own host stays reachable
        assert internal.seen == []
    finally:
        page.close()
        internal.close()


@pytest.mark.browser
async def test_redirect_to_internal_target_is_blocked():
    internal = _Site({"/x.png": PNG})
    page = _Site({
        "/": _html('<img src="/redir"><p>hi</p>'),
        "/redir": (302, {"Location": f"http://localhost:{internal.port}/x.png"}, b""),
    })
    try:
        _assert_reachable("localhost", internal.port)
        async with Renderer() as r:
            await r.render_url(f"http://127.0.0.1:{page.port}/", 0, None, 5)
        assert {"/", "/redir"} <= set(page.seen)
        assert internal.seen == []
    finally:
        page.close()
        internal.close()


@pytest.mark.browser
async def test_websocket_to_internal_target_is_blocked():
    internal = _Site({})
    page = _Site({"/": _html(f'<script>new WebSocket("ws://localhost:{internal.port}/ws")'
                             '</script><p>hi</p>')})
    try:
        _assert_reachable("localhost", internal.port)
        async with Renderer() as r:
            await r.render_url(f"http://127.0.0.1:{page.port}/", 1000, None, 5)
        assert "/" in page.seen
        assert internal.seen == []
    finally:
        page.close()
        internal.close()


@pytest.mark.browser
async def test_html_page_cannot_reach_loopback():
    site = _Site({"/x.png": PNG})
    try:
        _assert_reachable("127.0.0.1", site.port)
        async with Renderer() as r:
            await r.render_html(f'<img src="http://127.0.0.1:{site.port}/x.png">')
        assert site.seen == []
    finally:
        site.close()


@pytest.mark.browser
async def test_url_page_same_host_subrequests_work():
    page = _Site({
        "/": _html('<img src="/a.png"><p id="s">wait</p>'
                   '<script>fetch("/data").then(r => r.text())'
                   '.then(t => { document.getElementById("s").id = t; });</script>'),
        "/a.png": PNG,
        "/data": (200, {"Content-Type": "text/plain"}, b"done"),
    })
    try:
        async with Renderer() as r:
            await r.render_url(f"http://127.0.0.1:{page.port}/", 0, "#done", 5)
        assert sorted(page.seen) == ["/", "/a.png", "/data"]
    finally:
        page.close()


@pytest.mark.browser
async def test_url_page_on_closed_port_raises():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    async with Renderer() as r:
        with pytest.raises(RenderError, match="page server unreachable"):
            await r.render_url(f"http://127.0.0.1:{port}/", 0, None, 5)


@pytest.mark.browser
async def test_url_page_blocked_by_guard_raises():
    internal = _Site({"/": _html("<p>internal</p>")})
    page = _Site({"/": (302, {"Location": f"http://localhost:{internal.port}/"}, b"")})
    try:
        _assert_reachable("localhost", internal.port)
        async with Renderer() as r:
            with pytest.raises(RenderError, match="page blocked by the request guard"):
                await r.render_url(f"http://127.0.0.1:{page.port}/", 0, None, 5)
        assert page.seen == ["/"]
        assert internal.seen == []
    finally:
        page.close()
        internal.close()


class _DeadBrowser:
    def is_connected(self):
        return False

    async def close(self):
        pass


class _FailingChromium:
    async def launch(self, **kwargs):
        raise RuntimeError("no chromium")


class _FakePlaywright:
    chromium = _FailingChromium()


def test_browser_env_is_allowlist():
    env = browser_env({"PATH": "/usr/bin", "HOME": "/home/pwuser", "TZ": "Europe/Berlin",
                       "LC_ALL": "C.UTF-8", "XDG_CACHE_HOME": "/tmp/c", "FONTCONFIG_PATH": "/f",
                       "SUPERVISOR_TOKEN": "tok", "ANTHROPIC_ADMIN_KEY": "sk", "LD_PRELOAD": "x",
                       "GLANCEBOX_PUSH_KEY": "p"})
    assert set(env) == {"PATH", "HOME", "TZ", "LC_ALL", "XDG_CACHE_HOME", "FONTCONFIG_PATH"}
    assert env["PATH"] == "/usr/bin"


class _LiveBrowser:
    def is_connected(self):
        return True

    async def close(self):
        pass


class _SandboxlessChromium:
    def __init__(self, sandbox_works=False):
        self.calls = []
        self.sandbox_works = sandbox_works

    async def launch(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["chromium_sandbox"] and not self.sandbox_works:
            raise PlaywrightError("No usable sandbox!")
        return _LiveBrowser()


class _SandboxlessPlaywright:
    def __init__(self, sandbox_works=False):
        self.chromium = _SandboxlessChromium(sandbox_works)


async def test_sandbox_falls_back_once(caplog, monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")
    r = Renderer()
    r._pw = _SandboxlessPlaywright()
    assert r.sandboxed is None
    await r._launch()
    assert r.sandboxed is False
    assert [k["chromium_sandbox"] for k in r._pw.chromium.calls] == [True, False]
    assert all("SUPERVISOR_TOKEN" not in k["env"] for k in r._pw.chromium.calls)
    assert sum("sandbox" in rec.message.lower() for rec in caplog.records) == 1
    assert "No usable sandbox!" in caplog.text  # the cause, in case it is another one
    await r._launch()  # relaunch does not retry the sandbox, no second warning
    assert r._pw.chromium.calls[-1]["chromium_sandbox"] is False
    assert len(r._pw.chromium.calls) == 3
    assert sum("sandbox" in rec.message.lower() for rec in caplog.records) == 1


async def test_sandbox_used_when_available(caplog):
    caplog.set_level("INFO")
    r = Renderer()
    r._pw = _SandboxlessPlaywright(sandbox_works=True)
    await r._launch()
    assert r.sandboxed is True
    assert "Chromium sandbox enabled" in caplog.text
    assert [k["chromium_sandbox"] for k in r._pw.chromium.calls] == [True]
    await r._launch()
    assert [k["chromium_sandbox"] for k in r._pw.chromium.calls] == [True, True]


async def test_render_relaunch_failure_is_render_error():
    r = Renderer()
    r._pw, r._browser = _FakePlaywright(), _DeadBrowser()
    with pytest.raises(RenderError, match="cannot restart Chromium"):
        await r.render_html("<p>x</p>")
    assert not r.healthy()


ANIM = """<html><body style="margin:0;background:#000">
<style>@keyframes m{from{transform:translateX(0)}to{transform:translateX(40px)}}
.b{position:absolute;left:20px;top:30px;width:60px;height:16px;overflow:hidden}
.b i{position:absolute;left:0;top:0;width:8px;height:16px;background:#f00;animation:m 1s linear infinite}
</style><div class="b" data-loop="1000" data-fps="4"><i></i></div></body></html>"""
REGION_BOX = (20, 30, 80, 46)


def _is_red(px):
    r, g, b = px[:3]
    return r > 180 and g < 70 and b < 70


def _is_black(px):
    return max(px[:3]) < 40


def _count_screenshots(monkeypatch):
    calls = []
    original = Page.screenshot

    async def counting(self, *args, **kwargs):
        calls.append(1)
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(Page, "screenshot", counting)
    return calls


@pytest.mark.browser
async def test_render_html_loops_captures_region():
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(ANIM, label="anim")
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is not None
    assert loops.header.split(";")[4:] == ["20,30,60,16,4,250,4,1"]
    (cap,) = loops.captures
    assert len(cap.frames) == 4
    first, third = cap.frames[0], cap.frames[2]
    assert all(_is_red(first.getpixel((x, 8))) for x in range(8))
    assert _is_black(first.getpixel((12, 8)))
    assert _is_red(third.getpixel((22, 8)))
    assert _is_black(third.getpixel((2, 8)))


@pytest.mark.browser
async def test_still_jpeg_shows_frame_zero():
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(ANIM)
    still = Image.open(io.BytesIO(jpeg)).convert("RGB").crop(REGION_BOX)
    frame0 = loops.captures[0].frames[0].convert("RGB")
    a, b = still.tobytes(), frame0.tobytes()
    assert sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a) < 12


@pytest.mark.browser
async def test_capture_is_reused_when_nothing_changed(monkeypatch):
    calls = _count_screenshots(monkeypatch)
    async with Renderer() as r:
        _, first = await r.render_html_loops(ANIM)
        calls.clear()
        _, second = await r.render_html_loops(ANIM)
    assert len(calls) == 1  # only the base screenshot
    assert first.hash == second.hash


@pytest.mark.browser
async def test_render_html_without_loops_returns_none():
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops("<p>still</p>")
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is None


@pytest.mark.browser
async def test_render_html_plain_pauses_animations(monkeypatch):
    calls = _count_screenshots(monkeypatch)
    async with Renderer() as r:
        first = await r.render_html(ANIM)
        await asyncio.sleep(0.3)
        second = await r.render_html(ANIM)
    assert first == second
    assert len(calls) == 2  # no loop capture


@pytest.mark.browser
async def test_animation_that_refuses_the_pause_keeps_the_still(caplog):
    refusing = ANIM.replace(
        "<style>", "<script>Animation.prototype.pause = () => { throw new Error('no'); };"
                   "</script><style>", 1)
    async with Renderer() as r:
        jpeg = await r.render_html(refusing)
        jpeg2, _loops = await r.render_html_loops(refusing)
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert Image.open(io.BytesIO(jpeg2)).format == "JPEG"
    assert "animations not paused" not in caplog.text  # skipped inside the script


@pytest.mark.browser
async def test_failing_pause_step_keeps_the_still(monkeypatch, caplog):
    original = Page.evaluate

    async def failing_pause(self, expression, *args, **kwargs):
        if "pause()" in expression:
            raise PlaywrightError("pause broke")
        return await original(self, expression, *args, **kwargs)

    monkeypatch.setattr(Page, "evaluate", failing_pause)
    async with Renderer() as r:
        jpeg = await r.render_html(ANIM)
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert "animations not paused" in caplog.text and "pause broke" in caplog.text


@pytest.mark.browser
async def test_invalid_region_renders_still(caplog):
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(
            ANIM.replace('data-loop="1000"', 'data-loop="abc"'), label="mypage")
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is None
    assert "mypage" in caplog.text and "ignored" in caplog.text


@pytest.mark.browser
async def test_browser_error_while_capturing_keeps_still(monkeypatch, caplog):
    original = Page.screenshot
    calls = []

    async def failing_after_base(self, *args, **kwargs):
        calls.append(1)
        if len(calls) > 1:
            raise PlaywrightError("boom")
        return await original(self, *args, **kwargs)

    monkeypatch.setattr(Page, "screenshot", failing_after_base)
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(ANIM, label="mypage")
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is None
    assert "mypage" in caplog.text and "boom" in caplog.text


@pytest.mark.browser
async def test_packing_error_keeps_still(monkeypatch, caplog):
    def broken(captures, label=""):
        raise ValueError("cannot pack")

    monkeypatch.setattr(loops_module, "build", broken)
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(ANIM, label="mypage")
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is None
    assert "mypage" in caplog.text and "cannot pack" in caplog.text


BIG = """<html><body style="margin:0;background:#000">
<style>@keyframes m{from{opacity:0}to{opacity:1}}
.b{position:absolute;left:0;top:0;width:200px;height:200px;background:#f00;animation:m 1s infinite}
</style><div class="b" data-loop="4000" data-fps="12" data-bpp="8"></div></body></html>"""


@pytest.mark.browser
async def test_regions_over_blob_limit_take_no_frames(monkeypatch, caplog):
    calls = _count_screenshots(monkeypatch)
    async with Renderer() as r:
        jpeg, loops = await r.render_html_loops(BIG)
        assert len(r._reuse) == 0
    assert Image.open(io.BytesIO(jpeg)).format == "JPEG"
    assert loops is None
    assert len(calls) == 1  # only the still
    # Only the loop warnings: in a container glancebox.render also warns about the sandbox.
    (record,) = [rec for rec in caplog.records
                 if rec.name == "glancebox.loops" and rec.levelname == "WARNING"]
    assert record.getMessage().startswith("loops ignored: blob too large")


@pytest.mark.browser
async def test_hung_still_keeps_the_old_deadline(monkeypatch):
    async def hang(self, *args, **kwargs):
        await asyncio.sleep(60)

    monkeypatch.setattr(Page, "screenshot", hang)
    async with Renderer() as r:
        t0 = time.monotonic()
        with pytest.raises(RenderError):
            await r.render_html_loops(ANIM, timeout_s=1)
        assert time.monotonic() - t0 < 5  # timeout_s + 2, not + 10 more


def _capture(size, frames=2):
    reg = loops_module.Region(0, 0, size, size, frames, 100, 4, 1, "")
    return loops_module.Capture(reg, tuple(Image.new("RGB", (size, size)) for _ in range(frames)))


def test_reuse_cache_bounded_by_bytes_lru():
    one = 10 * 10 * 3 * 2  # bytes of one capture
    cache = ReuseCache(entries=32, max_bytes=3 * one)
    for name in "abc":
        cache.put(name, _capture(10))
    assert cache.get("a") is not None  # a is now the most recently used
    cache.put("d", _capture(10))
    assert cache.get("b") is None
    assert all(cache.get(name) is not None for name in "acd")
    assert cache.bytes == 3 * one and len(cache) == 3


def test_reuse_cache_bounded_by_entries():
    cache = ReuseCache(entries=2, max_bytes=10**9)
    for name in "abc":
        cache.put(name, _capture(4))
    assert cache.get("a") is None and len(cache) == 2


def test_reuse_cache_skips_capture_larger_than_limit():
    cache = ReuseCache(entries=32, max_bytes=1000)
    cache.put("small", _capture(4))
    cache.put("huge", _capture(20))
    assert cache.get("huge") is None
    assert cache.get("small") is not None
    assert cache.bytes == 4 * 4 * 3 * 2
