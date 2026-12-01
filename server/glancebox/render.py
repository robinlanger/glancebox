"""Render HTML or URLs to a 240x240 baseline JPEG using one shared Chromium."""

import asyncio
import base64
import contextlib
import io
import logging
import os
from collections.abc import Mapping
from functools import cache, lru_cache
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from PIL import Image, ImageFont
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from .http import redact_urls
from .netguard import GUARD_HEADER, GuardProxy, normalize_host

MAX_JPEG_BYTES = 24576  # must equal kMaxFrameBytes in firmware/lib/core/poll_timing.h
QUALITY_MAX = 95
QUALITY_MIN = 40
QUALITY_FULL_CHROMA_MIN = 75  # below this, half chroma (4:2:0) at higher quality looks better
SIZE = 240

log = logging.getLogger(__name__)

# Chromium gets only these variables (plus the prefixes below), never tokens or keys.
BROWSER_ENV_NAMES = frozenset(
    {"PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TZ", "TMPDIR"})
BROWSER_ENV_PREFIXES = ("LC_", "XDG_", "FONTCONFIG_")

# Greyscale text antialiasing. Chromium on Linux otherwise antialiases per LCD subpixel, which
# leaves coloured fringes on text; the panel's subpixel layout is not the one Chromium assumes.
CHROMIUM_ARGS = ["--disable-lcd-text"]
FONTS_DIR = Path(__file__).parent / "fonts"
_FONTS = (
    ("DejaVuSans.ttf", "normal", "normal"),
    ("DejaVuSans-Bold.ttf", "bold", "normal"),
    ("DejaVuSansCondensed.ttf", "normal", "condensed"),
    ("DejaVuSansCondensed-Bold.ttf", "bold", "condensed"),
)
_FONT_FILE = FONTS_DIR / "DejaVuSans-Bold.ttf"
_FONT_UNITS = 1000  # measure at a large size and scale: no hinting, matches Chromium to ~0.5 px


@lru_cache(maxsize=1)
def _font() -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONT_FILE), _FONT_UNITS)


def text_width(value: str, unit: str | None, sizes: tuple[int, int, int]) -> float:
    """Estimated rendered width in px of value + unit in bold DejaVu Sans (the page font)."""
    value_px, unit_px, margin = sizes
    width = _font().getlength(value) * value_px / _FONT_UNITS
    if unit:
        width += margin + _font().getlength(unit) * unit_px / _FONT_UNITS
    return width


class RenderError(Exception):
    """Rendering failed (browser error, timeout, or image too large)."""


def browser_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The part of ``environ`` Chromium may see (allowlist, so secrets never reach it)."""
    return {k: v for k, v in environ.items()
            if k in BROWSER_ENV_NAMES or k.startswith(BROWSER_ENV_PREFIXES)}


@cache
def font_face_css() -> str:
    """Inline @font-face rules for the bundled DejaVu fonts (built once)."""
    rules = []
    for filename, weight, variant in _FONTS:
        data = base64.b64encode((FONTS_DIR / filename).read_bytes()).decode("ascii")
        family = "DejaVu Sans Condensed" if variant == "condensed" else "DejaVu Sans"
        rules.append(
            f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:normal;"
            f"src:url(data:font/ttf;base64,{data}) format('truetype');}}"
        )
    return "\n".join(rules)


@cache
def serif_face_css() -> str:
    """@font-face rule for DejaVu Serif Bold; only the pages that use it embed it (~470 KB)."""
    data = base64.b64encode((FONTS_DIR / "DejaVuSerif-Bold.ttf").read_bytes()).decode("ascii")
    return ("@font-face{font-family:'DejaVu Serif';font-weight:bold;font-style:normal;"
            f"src:url(data:font/ttf;base64,{data}) format('truetype');}}")


def _encode_fitting(img: Image.Image, quality: int, subsampling: int) -> bytes | None:
    """The baseline JPEG bytes if they fit MAX_JPEG_BYTES, else None."""
    buf = io.BytesIO()
    try:
        img.save(buf, "JPEG", quality=quality, progressive=False, optimize=True,
                 subsampling=subsampling)
    except OSError:
        # With optimize=True Pillow encodes into one buffer of at least ImageFile.MAXBLOCK
        # (64 KiB) and fails when the output overflows it, far above MAX_JPEG_BYTES.
        return None
    return buf.getvalue() if buf.tell() <= MAX_JPEG_BYTES else None


def _best_fit(img: Image.Image, subsampling: int) -> tuple[int, bytes] | None:
    """Highest quality in QUALITY_MIN..QUALITY_MAX that fits, with its bytes (bisection)."""
    top = _encode_fitting(img, QUALITY_MAX, subsampling)
    if top is not None:
        return QUALITY_MAX, top
    best = None
    lo, hi = QUALITY_MIN, QUALITY_MAX - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        data = _encode_fitting(img, mid, subsampling)
        if data is not None:
            best = (mid, data)
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def encode_jpeg(png: bytes) -> bytes:
    """Encode PNG bytes as baseline JPEG at the highest quality that fits MAX_JPEG_BYTES.

    Full chroma (4:4:4) is kept when it fits at QUALITY_FULL_CHROMA_MIN or better; otherwise
    half chroma (4:2:0) is used, down to QUALITY_MIN.
    """
    img = Image.open(io.BytesIO(png)).convert("RGB")
    full = _best_fit(img, 0)
    if full is not None and full[0] >= QUALITY_FULL_CHROMA_MIN:
        return full[1]
    half = _best_fit(img, 2)
    if half is None:
        raise RenderError(
            f"JPEG larger than {MAX_JPEG_BYTES} bytes even at quality {QUALITY_MIN}")
    return half[1]


def page_host(url: str) -> str | None:
    """The host of a ``url`` page as Chromium sends it to the proxy (normalized, IDNA encoded)."""
    try:
        host = normalize_host(urlsplit(url).hostname or "")
    except ValueError:
        return None
    if not host:
        return None
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return host


class Renderer:
    """Async context manager holding one Chromium instance."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._guard: GuardProxy | None = None  # all page traffic goes through it
        self._lock = asyncio.Lock()
        self.sandboxed: bool | None = None  # None until Chromium first started

    async def __aenter__(self) -> Self:
        try:
            self._guard = GuardProxy()
            self._pw = await async_playwright().start()
            await self._launch()
        except Exception as exc:
            await self.__aexit__(None, None, None)
            raise RenderError(redact_urls(f"cannot start Chromium: {exc}")) from exc
        return self

    async def __aexit__(self, *exc) -> None:
        browser, pw, guard = self._browser, self._pw, self._guard
        self._browser = self._pw = self._guard = None
        try:
            if browser:
                await browser.close()
        finally:
            try:
                if pw:
                    await pw.stop()
            finally:
                if guard:
                    await guard.close()

    async def _launch(self) -> None:
        """Start Chromium with a clean environment; try the sandbox once, remember the outcome."""
        env = browser_env(os.environ)
        if self.sandboxed is None:
            try:
                self._browser = await self._pw.chromium.launch(
                    env=env, args=CHROMIUM_ARGS, chromium_sandbox=True)
            except PlaywrightError as exc:
                cause = next(iter(str(exc).strip().splitlines()), "")
                log.warning("Chromium sandbox not available in this container; running without "
                            "it (%s)", redact_urls(cause))
                self.sandboxed = False
            else:
                log.info("Chromium sandbox enabled")
                self.sandboxed = True
                return
        self._browser = await self._pw.chromium.launch(
            env=env, args=CHROMIUM_ARGS, chromium_sandbox=self.sandboxed)

    def healthy(self) -> bool:
        """True while the shared Chromium is running and connected."""
        return self._browser is not None and self._browser.is_connected()

    async def _relaunch(self) -> None:
        # Chromium died (crash, OOM kill): start a fresh one instead of failing forever.
        old, self._browser = self._browser, None
        if old is not None:
            with contextlib.suppress(Exception):
                await old.close()
        try:
            await self._launch()
        except Exception as exc:
            raise RenderError(redact_urls(f"cannot restart Chromium: {exc}")) from exc

    async def render_html(self, html: str, timeout_s: float = 10) -> bytes:
        async def load(page):
            await page.set_content(html, wait_until="load", timeout=timeout_s * 1000)

        return await self._render(load, timeout_s)

    async def render_url(
        self, url: str, wait_ms: int, wait_for: str | None, timeout_s: float
    ) -> bytes:
        async def load(page):
            response = await page.goto(url, wait_until="load", timeout=timeout_s * 1000)
            # A plain-HTTP page the proxy refused or could not reach arrives as the proxy's own
            # error answer; never show that as the page.
            guard = response and response.headers.get(GUARD_HEADER.lower())
            if guard == "blocked":
                raise RenderError("page blocked by the request guard")
            if guard:
                raise RenderError("page server unreachable")
            if wait_for:
                await page.wait_for_selector(wait_for, timeout=timeout_s * 1000)
            if wait_ms:
                await page.wait_for_timeout(wait_ms)

        return await self._render(load, timeout_s + wait_ms / 1000, page_host(url))

    async def _render(self, load, budget_s: float, page_host: str | None = None) -> bytes:
        """Render in a fresh context whose traffic all goes through the guard proxy.

        Pages may not reach Home Assistant internals; ``page_host`` (the url page's own host) is
        exempt. ``<-loopback>`` makes Chromium proxy loopback targets too instead of going direct.
        """
        if self._pw is None:
            raise RenderError("renderer not started")
        async with self._lock:
            if not self.healthy():
                await self._relaunch()
            context = page = None
            try:
                async with asyncio.timeout(budget_s + 2):
                    context = await self._browser.new_context(
                        viewport={"width": SIZE, "height": SIZE}, device_scale_factor=1,
                        service_workers="block",
                        proxy={"server": await self._guard.url_for(page_host),
                               "bypass": "<-loopback>"},
                    )
                    page = await context.new_page()
                    await load(page)
                    png = await page.screenshot(
                        type="png", clip={"x": 0, "y": 0, "width": SIZE, "height": SIZE}
                    )
            except (PlaywrightError, TimeoutError) as exc:
                raise RenderError(redact_urls(f"render failed: {exc}")) from exc
            finally:
                for obj in (page, context):
                    if obj is not None:
                        with contextlib.suppress(PlaywrightError):
                            await obj.close()
        return encode_jpeg(png)
