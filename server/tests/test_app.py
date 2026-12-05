import asyncio
import dataclasses
import logging
import re
import subprocess
import sys
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from glancebox.__main__ import uvicorn_config
from glancebox.app import create_app, on_worker_done
from glancebox.config import AppConfig, PageConfig
from glancebox.frames import FrameStore
from glancebox.pages import PageType

NOW = 1_000_000.0


def make_cfg() -> AppConfig:
    pages = (PageConfig(0, "url", {}, 30, 30), PageConfig(1, "url", {}, 30, 30))
    return AppConfig(30, "Europe/Berlin", "de", pages, ())


def make_client(store=None, now=NOW, cfg=None):
    cfg = cfg or make_cfg()
    store = store or FrameStore(2)
    return TestClient(create_app(cfg, store, lambda: now, start_worker=False)), store


def filled_store_at(t: float) -> FrameStore:
    store = FrameStore(2)
    store.put(0, b"jpeg0", t - 1)
    store.put(1, b"jpeg1", t - 1)
    store.mark_attempt(0, t - 1, None)
    store.mark_attempt(1, t - 1, None)
    return store


def filled_store() -> FrameStore:
    return filled_store_at(NOW)


def test_frame_200_with_headers():
    client, _ = make_client(filled_store())
    r = client.get("/api/v1/frame?id=abc&fw=0.1.0")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["etag"]
    assert 2 <= int(r.headers["x-next-in"]) <= 30
    assert r.headers["cache-control"] == "no-store"


def test_frame_304_on_matching_etag():
    client, _ = make_client(filled_store())
    first = client.get("/api/v1/frame")
    r = client.get("/api/v1/frame", headers={"If-None-Match": first.headers["etag"]})
    assert r.status_code == 304
    assert r.headers["etag"] == first.headers["etag"]
    assert 2 <= int(r.headers["x-next-in"]) <= 30


def test_stale_etag_after_restart_gets_200():
    client, _ = make_client(filled_store())
    other, _ = make_client(filled_store())
    etag = other.get("/api/v1/frame").headers["etag"]
    assert client.get("/api/v1/frame", headers={"If-None-Match": etag}).status_code == 200


def test_frame_all_pages_down_returns_error_frame():
    client, _ = make_client(FrameStore(2))
    r = client.get("/api/v1/frame")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["x-next-in"] == "10"


def test_preview_and_healthz_and_index():
    client, store = make_client(filled_store())
    store.mark_attempt(1, NOW - 1, "RuntimeError: boom")
    assert client.get("/preview/0.jpg").content == b"jpeg0"
    assert client.get("/preview/5.jpg").status_code == 404
    h = client.get("/healthz").json()
    assert h["pages_ok"] == 2 and h["version"]
    html = client.get("/").text
    assert "preview/0.jpg" in html and "boom" in html


def test_cli_bad_config_exits_2(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("pages:\n  - type: nonexistent\n")
    r = subprocess.run([sys.executable, "-m", "glancebox", "render", "0", "-o",
                        str(tmp_path / "o.png"), "--config", str(cfg)],
                       check=False, capture_output=True, text=True)
    assert r.returncode == 2
    assert "pages[0]" in r.stderr


class _FakeTask:
    def __init__(self, done=False, cancelled=False, exc=None):
        self._done, self._cancelled, self._exc = done, cancelled, exc

    def done(self):
        return self._done

    def cancelled(self):
        return self._cancelled

    def exception(self):
        return self._exc


class _FakeRenderer:
    def __init__(self, ok):
        self.ok = ok

    def healthy(self):
        return self.ok


def test_healthz_503_when_worker_dead():
    client, _ = make_client(filled_store())
    client.app.state.worker_task = _FakeTask(done=True, exc=RuntimeError("boom"))
    client.app.state.renderer = _FakeRenderer(True)
    r = client.get("/healthz")
    assert r.status_code == 503
    assert r.json()["worker_ok"] is False


def test_healthz_503_when_browser_disconnected():
    client, _ = make_client(filled_store())
    client.app.state.worker_task = _FakeTask()
    client.app.state.renderer = _FakeRenderer(False)
    r = client.get("/healthz")
    assert r.status_code == 503
    assert r.json()["browser_ok"] is False


def test_healthz_200_when_worker_and_browser_alive():
    client, _ = make_client(filled_store())
    client.app.state.worker_task = _FakeTask()
    client.app.state.renderer = _FakeRenderer(True)
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["worker_ok"] is True and r.json()["browser_ok"] is True


def test_worker_death_logs_and_exits_nonzero(caplog):
    codes = []
    on_worker_done(_FakeTask(done=True, exc=RuntimeError("boom")), exit_process=codes.append)
    assert codes == [1]
    assert "render worker died" in caplog.text and "boom" in caplog.text


def test_worker_cancelled_at_shutdown_does_not_exit():
    codes = []
    on_worker_done(_FakeTask(done=True, cancelled=True), exit_process=codes.append)
    assert codes == []


def test_worker_returning_is_also_fatal(caplog):
    codes = []
    on_worker_done(_FakeTask(done=True), exit_process=codes.append)
    assert codes == [1]


def test_frame_has_local_time_header():
    # NOW = 1970-01-12 13:46:40 UTC -> 14:46:40 Europe/Berlin (CET)
    client, _ = make_client(filled_store())
    assert client.get("/api/v1/frame").headers["x-local-time"] == "14:46:40"


def test_local_time_header_ignores_time_format():
    # The firmware parses HH:MM:SS; the 12-hour option must never reach this header.
    cfg = dataclasses.replace(make_cfg(), time_format="12h")
    client, _ = make_client(filled_store(), cfg=cfg)
    assert client.get("/api/v1/frame").headers["x-local-time"] == "14:46:40"


def test_local_time_on_304_and_error_frame():
    client, _ = make_client(filled_store())
    etag = client.get("/api/v1/frame").headers["etag"]
    r = client.get("/api/v1/frame", headers={"If-None-Match": etag})
    assert r.status_code == 304
    assert r.headers["x-local-time"] == "14:46:40"
    empty, _ = make_client(FrameStore(2))
    assert empty.get("/api/v1/frame").headers["x-local-time"] == "14:46:40"


def test_local_time_respects_dst():
    # 2026-07-01 00:30:00 UTC -> 02:30:00 CEST
    t = 1782865800.0
    client, _ = make_client(filled_store_at(t), now=t)
    assert client.get("/api/v1/frame").headers["x-local-time"] == "02:30:00"


def test_lifespan_passes_push_inbox_to_worker(monkeypatch):
    from glancebox import app as app_mod

    seen = {}

    class NoBrowser:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    async def fake_worker(cfg, types, renderer, store, inbox):
        seen["inbox"] = inbox
        await asyncio.Event().wait()

    async def no_error_frame(renderer):
        return None

    monkeypatch.setattr(app_mod, "Renderer", NoBrowser)
    monkeypatch.setattr(app_mod, "run_worker", fake_worker)
    store = FrameStore(2)
    monkeypatch.setattr(store, "build_error_frame", no_error_frame)
    application = create_app(make_cfg(), store, lambda: NOW, types={})
    with TestClient(application):
        for _ in range(100):
            if "inbox" in seen:
                break
            time.sleep(0.01)
    assert seen["inbox"] is application.state.inbox


def test_push_never_logs_body_or_key(caplog):
    from glancebox.pages import PageType

    caplog.set_level(logging.DEBUG)
    key = "secret-key-123456789"
    t = PageType("ai", "script", push_keys={"claude": ("rate_limits",)})
    cfg = AppConfig(30, "Europe/Berlin", "de", (), (), key)
    client = TestClient(create_app(cfg, FrameStore(0), lambda: NOW, types={"ai": t},
                                   start_worker=False))
    for auth in (key, "wrong-key-0000000000"):
        client.post("/api/v1/push/claude", json={"rate_limits": "sensitive-body"},
                    headers={"Authorization": f"Bearer {auth}"})
    assert "sensitive-body" not in caplog.text
    assert key not in caplog.text


def ingress_client(peer="172.30.32.2", connect="http://192.168.1.5:8090", note=None,
                   starter=None):
    from glancebox.app import create_ingress_app
    app = create_ingress_app(make_cfg(), filled_store(), lambda: NOW, connect=connect,
                             config_note=note, starter_yaml=starter)
    return TestClient(app, client=(peer, 5000))


def test_ui_false_hides_overview():
    client = TestClient(create_app(make_cfg(), filled_store(), lambda: NOW, start_worker=False,
                                   ui=False))
    assert client.get("/").status_code == 404
    assert client.get("/preview/0.jpg").status_code == 404
    assert client.get("/api/v1/frame").status_code == 200


def test_overview_uses_relative_preview_urls():
    client, _ = make_client(filled_store())
    html = client.get("/").text
    assert 'src="preview/0.jpg"' in html and 'src="/preview' not in html


def test_ingress_rejects_other_peers():
    assert ingress_client(peer="192.168.1.9").get("/").status_code == 403
    assert ingress_client(peer="192.168.1.9").get("/preview/0.jpg").status_code == 403


def test_ingress_shows_connect_box():
    client = ingress_client()
    r = client.get("/")
    assert r.status_code == 200 and "http://192.168.1.5:8090" in r.text
    assert client.get("/preview/0.jpg").content == b"jpeg0"


def test_ingress_without_address_and_with_note():
    html = ingress_client(connect=None, note="starter playlist could not be saved").get("/").text
    assert "could not be determined" in html
    assert "starter playlist could not be saved" in html


def test_ingress_has_no_frame_or_push():
    client = ingress_client()
    assert client.get("/api/v1/frame").status_code == 404
    assert client.post("/api/v1/push/claude", json={}).status_code in (404, 405)


def test_ingress_shows_starter_yaml_to_copy_when_not_saved():
    html = ingress_client(note="could not be saved", starter="pages:\n  - type: clock\n").get("/").text
    assert '<pre id="starter">' in html and "type: clock" in html


def test_ingress_footer_names_the_config_folder():
    # Home Assistant 2026.11 shows the add-on config folder as /app_configs (seen in
    # Terminal & SSH); older versions say /addon_configs. Same wording as the add-on guide.
    html = ingress_client().get("/").text
    assert "/app_configs/…_glancebox/" in html
    assert "older versions: /addon_configs/…" in html
    assert "File editor:" not in html


def test_ingress_footer_says_the_addon_creates_the_file():
    assert "The add-on creates the file on its first start." in ingress_client().get("/").text


def test_ingress_footer_does_not_promise_the_file_when_it_could_not_be_saved():
    html = ingress_client(note="could not be saved", starter="pages: []\n").get("/").text
    assert "creates the file on its first start" not in html
    assert "/app_configs/…_glancebox/" in html


def test_copy_works_without_clipboard_api():
    # navigator.clipboard is missing on plain-http pages (HA is often opened over http).
    html = ingress_client().get("/").text
    assert "navigator.clipboard" in html and "getSelection" in html


def test_display_seen_tracks_frame_requests_for_ingress():
    from glancebox.app import DisplaySeen, create_ingress_app
    seen = DisplaySeen()
    store = filled_store()
    lan = TestClient(create_app(make_cfg(), store, lambda: NOW, start_worker=False, ui=False,
                                seen=seen))
    ingress = TestClient(create_ingress_app(make_cfg(), store, lambda: NOW + 4, connect="http://x:8090",
                                            config_note=None, seen=seen),
                         client=("172.30.32.2", 5000))
    assert "Waiting for your display" in ingress.get("/").text
    lan.get("/api/v1/frame")
    html = ingress.get("/").text
    assert "Display connected" in html and "4 s ago" in html


def test_display_seen_goes_stale():
    from glancebox.app import DisplaySeen, create_ingress_app
    seen = DisplaySeen()
    seen.mark(NOW - 600)
    ingress = TestClient(create_ingress_app(make_cfg(), filled_store(), lambda: NOW,
                                            connect="http://x:8090", config_note=None, seen=seen),
                         client=("172.30.32.2", 5000))
    html = ingress.get("/").text
    assert "Waiting for your display" in html and "10 min ago" in html


def test_uvicorn_config_ignores_proxy_headers():
    cfg = uvicorn_config(FastAPI(), "0.0.0.0", 8080)
    assert cfg.proxy_headers is False and cfg.server_header is False


def test_serve_ctrl_c_exits_cleanly(monkeypatch, tmp_path):
    import argparse

    import uvicorn

    from glancebox import __main__ as cli
    from glancebox import addon

    class InterruptedServer:
        def __init__(self, config):
            pass

        def run(self):
            raise KeyboardInterrupt

    monkeypatch.setattr(uvicorn, "Server", InterruptedServer)
    monkeypatch.setattr(addon, "is_addon", lambda environ: False)
    config = tmp_path / "config.yaml"
    config.write_text("pages:\n  - type: url\n    url: http://example.org/\n")
    args = argparse.Namespace(config=str(config), host="127.0.0.1", port=0)
    assert cli._serve(args) == 0


def test_overview_security_headers():   # Docker mode
    client, _ = make_client(filled_store())
    r = client.get("/")
    csp = r.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_preview_sends_nosniff():
    client, _ = make_client(filled_store())
    assert client.get("/preview/0.jpg").headers["x-content-type-options"] == "nosniff"


def test_ingress_csp_allows_framing_by_home_assistant():
    ingress = ingress_client()
    first, second = ingress.get("/"), ingress.get("/")
    csp = first.headers["content-security-policy"]
    assert "frame-ancestors" not in csp
    nonce = re.search(r"script-src 'nonce-([^']+)'", csp).group(1)
    assert f'<script nonce="{nonce}">' in first.text
    assert nonce not in second.headers["content-security-policy"]  # fresh per response


ANIM = "1;0b0d12;232a38;64,67,85,15,r,ffb020,48"


def anim_store() -> FrameStore:
    store = filled_store()
    store.put(1, b"jpeg1", NOW - 1, anim=ANIM)
    return store


def test_x_anim_on_200_and_304_only_for_its_frame():
    client, _ = make_client(anim_store(), now=NOW)          # NOW % 60 == 40: page 1
    first = client.get("/api/v1/frame")
    assert first.status_code == 200 and first.headers["x-anim"] == ANIM
    again = client.get("/api/v1/frame", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.headers["x-anim"] == ANIM
    other, _ = make_client(anim_store(), now=NOW + 30)      # page 0 has no description
    assert "x-anim" not in other.get("/api/v1/frame").headers


def test_no_x_anim_on_the_error_frame():
    client, _ = make_client(FrameStore(2))
    assert "x-anim" not in client.get("/api/v1/frame").headers


def test_anim_does_not_change_the_etag():
    store = FrameStore(2)
    store.put(0, b"jpeg0", NOW)
    plain = store.get(0, NOW).etag
    store.put(0, b"jpeg0", NOW, anim=ANIM)
    assert store.get(0, NOW).etag == plain


def test_response_head_stays_below_the_device_limit():
    store = filled_store()
    store.put(1, b"jpeg1", NOW - 1, anim="1" * 160)         # as long as the limit allows
    r = make_client(store)[0].get("/api/v1/frame")
    head = 17 + sum(len(k) + len(v) + 4 for k, v in r.headers.items()) + 2
    assert head + 60 <= 1024                                # 60: date and server from uvicorn


def test_response_head_with_x_anim_and_x_loop_stays_below_the_device_limit():
    from glancebox import loops

    region = "999,999,999,999,48,2000,8,8"                  # longest possible fields
    header = ";".join([str(loops.VERSION), "f" * 16, str(loops.MAX_BLOB), "f" * 8,
                       *[region] * loops.MAX_REGIONS])
    lp = loops.Loops(header, b"", "f" * 16, ())
    store = filled_store()
    store.put(1, b"jpeg1", NOW - 1, anim="1" * 160, loops=lp)
    r = make_client(store)[0].get("/api/v1/frame")          # NOW % 60 == 40: page 1
    assert r.headers["x-loop"] == header and len(r.headers["x-anim"]) == 160
    assert len(r.headers["etag"]) == 2 + 16 + 8 + 8         # quotes, sha1, nonce, loop hash
    head = 17 + sum(len(k) + len(v) + 4 for k, v in r.headers.items()) + 2
    assert head + 60 <= 1024                                # 60: date and server from uvicorn


def _loops():
    from PIL import Image

    from glancebox import loops

    region = loops.Region(0, 0, 8, 8, 2, 100, 4, 1, "")
    frames = tuple(Image.new("RGB", (8, 8), (i * 200, 30, 60)) for i in range(2))
    return loops.build([loops.Capture(region, frames)])


@pytest.fixture
def client():
    store = filled_store()
    lp = _loops()
    store.put(0, b"jpeg0", NOW - 1, loops=lp)
    store.put(1, b"jpeg1", NOW - 1, loops=lp)
    c, _ = make_client(store)
    c.loops = lp
    return c


def test_frame_response_has_x_loop_on_200_and_304(client):
    first = client.get("/api/v1/frame")
    assert first.status_code == 200
    assert first.headers["x-loop"] == client.loops.header
    again = client.get("/api/v1/frame", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304
    assert again.headers["x-loop"] == client.loops.header
    plain, _ = make_client(filled_store())
    assert "x-loop" not in plain.get("/api/v1/frame").headers


def test_loop_endpoint_returns_blob_with_length(client):
    r = client.get(f"/api/v1/loop/{client.loops.hash}")
    assert r.status_code == 200
    assert r.content == client.loops.blob
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-length"] == str(len(client.loops.blob))


def test_loop_endpoint_404_for_unknown_and_malformed_digest(client):
    for digest in ("0123456789abcdef", "zz", client.loops.hash + "0", "../x"):
        assert client.get(f"/api/v1/loop/{digest}").status_code == 404, digest


T0 = 1_000_080.0  # start of a cycle of two or three 30 s pages
LIVE_TYPES = {"pet": PageType("pet", "script", live_poll=3),
              "clock": PageType("clock", "script")}


def live_client(page_types, now, takeover=(), attention=(), rendered=None):
    pages = tuple(PageConfig(i, t, {}, 30, 30, takeover=i in takeover)
                  for i, t in enumerate(page_types))
    cfg = AppConfig(30, "Europe/Berlin", "de", pages, ())
    store = FrameStore(len(pages))
    for i in range(len(pages)) if rendered is None else rendered:
        store.put(i, f"jpeg{i}".encode(), now)
        store.mark_attempt(i, now, None)
    for i in attention:
        store.set_attention(i, True)
    app = create_app(cfg, store, lambda: now, types=LIVE_TYPES, start_worker=False)
    return TestClient(app), store


def shown(client) -> tuple[bytes, int]:
    r = client.get("/api/v1/frame")
    return r.content, int(r.headers["x-next-in"])


def test_next_in_without_live_pages_is_unchanged():
    client, _ = live_client(["clock", "clock"], T0)
    assert shown(client) == (b"jpeg0", 30)


def test_live_poll_caps_next_in_of_its_page_only():
    client, _ = live_client(["pet", "clock"], T0)
    assert shown(client) == (b"jpeg0", 3)
    client, _ = live_client(["pet", "clock"], T0 + 30)
    assert shown(client) == (b"jpeg1", 30)


def test_live_poll_keeps_the_floor_of_2():
    client, _ = live_client(["pet", "clock"], T0 + 29.5)
    assert shown(client) == (b"jpeg0", 2)


def test_takeover_page_with_attention_wins_over_the_slot():
    client, _ = live_client(["clock", "clock"], T0, takeover={1}, attention={1})
    assert shown(client) == (b"jpeg1", 3)


def test_takeover_without_attention_caps_every_page_at_5():
    client, _ = live_client(["clock", "clock"], T0, takeover={1})
    assert shown(client) == (b"jpeg0", 5)
    client, _ = live_client(["clock", "pet"], T0 + 30, takeover={0})
    assert shown(client) == (b"jpeg1", 3)  # live_poll is lower still


def test_attention_without_takeover_is_ignored():
    client, _ = live_client(["clock", "clock"], T0, attention={1})
    assert shown(client) == (b"jpeg0", 30)


def test_takeover_page_without_a_frame_is_skipped():
    client, _ = live_client(["clock", "clock", "clock"], T0, takeover={1}, attention={1},
                            rendered={0, 2})
    assert shown(client) == (b"jpeg0", 5)


def test_first_takeover_page_in_the_playlist_wins():
    client, _ = live_client(["clock", "clock", "clock"], T0, takeover={1, 2},
                            attention={1, 2})
    assert shown(client) == (b"jpeg1", 3)
    client, _ = live_client(["clock", "clock", "clock"], T0, takeover={1, 2}, attention={2})
    assert shown(client) == (b"jpeg2", 3)


def test_overview_works_with_takeover_and_live_pages():
    # Slot of page 1, but page 0 asks for attention: the display gets page 0, and the
    # overview still lists both pages with their own previews.
    client, _ = live_client(["pet", "clock"], T0 + 30, takeover={0}, attention={0})
    assert shown(client) == (b"jpeg0", 3)
    r = client.get("/")
    assert r.status_code == 200
    assert 'src="preview/0.jpg"' in r.text and 'src="preview/1.jpg"' in r.text
    assert client.get("/preview/0.jpg").content == b"jpeg0"
    assert client.get("/preview/1.jpg").content == b"jpeg1"
