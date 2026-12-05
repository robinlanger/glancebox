"""Animated regions ("living pages") played by the device from a cached blob.

A page marks up to MAX_REGIONS elements with ``data-loop="<ms>"`` (loop length) and optionally
``data-fps``, ``data-bpp`` and ``data-scale``. The renderer captures each as frames of its CSS
animation; this module validates the regions, packs the frames into one blob and builds the
``X-Loop`` header that describes it:

    X-Loop: 1;<hash>;<blob bytes>;<crc32>;x,y,w,h,frames,ms,bpp,scale[;...]

Blob, per region in header order: palette (2**bpp entries, RGB565 little-endian), then
frames * (h / scale) rows, each ceil((w / scale) * bpp / 8) bytes of palette indices
(4 bpp: high nibble first, odd width padded with 0). The device scales each stored pixel
back up to a scale x scale block.
"""

import hashlib
import logging
import math
import time
import zlib
from dataclasses import dataclass

from PIL import Image

log = logging.getLogger(__name__)

VERSION = 1
SCREEN = 240
MAX_REGIONS = 4
MAX_FRAMES = 48
MIN_MS, MAX_MS = 40, 2000
MAX_BLOB = 160_000
MAX_SCALE = 8
MAX_NEW_PER_DAY = 30

MIN_LOOP, MAX_LOOP = 80, 60_000  # data-loop, ms
MIN_FPS, MAX_FPS, DEFAULT_FPS = 0.5, 12, 8
DEFAULT_BPP, DEFAULT_SCALE = 4, 1
MIN_SIDE = 4
DAY = 86_400


@dataclass(frozen=True)
class Region:
    x: int  # screen pixels
    y: int
    w: int
    h: int
    frames: int
    ms: int  # time per frame
    bpp: int  # 4 or 8
    scale: int  # 1..MAX_SCALE, stored pixels are scale x scale on screen
    key: str  # reuse key part from the markup, "" when unused


@dataclass(frozen=True)
class Capture:
    region: Region
    frames: tuple[Image.Image, ...]  # RGB, each (w, h) screen pixels


@dataclass(frozen=True)
class Loops:
    header: str
    blob: bytes
    hash: str  # 16 hex chars
    captures: tuple[Capture, ...]  # quantized, upscaled back to (w, h), for previews


def _number(value: object) -> float | None:
    """A finite number from an attribute string or a browser number, else None."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        num = float(value)
    except ValueError:
        return None
    return num if math.isfinite(num) else None


def _integer(value: object) -> int | None:
    num = _number(value)
    return int(num) if num is not None and num == int(num) else None


def _overlaps(a: Region, b: Region) -> bool:
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


def _region(item: dict, accepted: list[Region]) -> Region | str:
    """The validated region, or the reason it is ignored."""
    if len(accepted) >= MAX_REGIONS:
        return f"more than {MAX_REGIONS} regions"
    loop = _number(item.get("loop"))
    if loop is None or not MIN_LOOP <= loop <= MAX_LOOP:
        return f"data-loop must be {MIN_LOOP}..{MAX_LOOP} ms"
    fps = DEFAULT_FPS if item.get("fps") is None else _number(item.get("fps"))
    if fps is None or not MIN_FPS <= fps <= MAX_FPS:
        return f"data-fps must be {MIN_FPS}..{MAX_FPS}"
    bpp = DEFAULT_BPP if item.get("bpp") is None else _integer(item.get("bpp"))
    if bpp not in (4, 8):
        return "data-bpp must be 4 or 8"
    scale = DEFAULT_SCALE if item.get("scale") is None else _integer(item.get("scale"))
    if scale is None or not 1 <= scale <= MAX_SCALE:
        return f"data-scale must be 1..{MAX_SCALE}"
    frames = round(loop * fps / 1000)
    if not 2 <= frames <= MAX_FRAMES:
        return f"{frames} frames, must be 2..{MAX_FRAMES}"
    ms = round(loop / frames)
    if not MIN_MS <= ms <= MAX_MS:
        return f"{ms} ms per frame, must be {MIN_MS}..{MAX_MS}"
    if any(_number(item.get(k)) is None for k in ("x", "y", "w", "h")):
        return "no position"
    x, y, w, h = (_integer(item.get(k)) for k in ("x", "y", "w", "h"))
    if x is None or y is None or w is None or h is None:
        return "x, y, w and h must be whole numbers"
    if w < MIN_SIDE or h < MIN_SIDE:
        return f"{w}x{h} is smaller than {MIN_SIDE}x{MIN_SIDE}"
    if x < 0 or y < 0 or x + w > SCREEN or y + h > SCREEN:
        return "not fully inside the screen"
    if w % scale or h % scale:
        return f"{w}x{h} is not divisible by data-scale {scale}"
    key = item.get("key")
    region = Region(x, y, w, h, frames, ms, bpp, scale, key if isinstance(key, str) else "")
    if any(_overlaps(region, other) for other in accepted):
        return "overlaps an earlier region"
    return region


def where(label: str) -> str:
    """Log prefix naming the page, empty when there is no label."""
    return f"{label}: " if label else ""


_warned: dict[tuple[str, str], float] = {}  # (label, message) -> when it was last logged


def _warn_daily(label: str, message: str, now: float | None = None) -> None:
    """Log the warning once per day per page and message; pages re-render every minute."""
    now = time.monotonic() if now is None else now
    for key in [k for k, t in _warned.items() if now - t >= DAY]:
        del _warned[key]
    if (label, message) in _warned:
        return
    _warned[(label, message)] = now
    log.warning("%s%s", where(label), message)


def parse_regions(raw: list[dict], label: str = "") -> list[Region]:
    """The valid regions from the browser's raw list; invalid ones are logged and dropped."""
    accepted: list[Region] = []
    for index, item in enumerate(raw):
        result = _region(item if isinstance(item, dict) else {}, accepted)
        if isinstance(result, str):
            _warn_daily(label, f"loop region {index} ignored: {result}")
        else:
            accepted.append(result)
    return accepted


def blob_size(regions: list[Region]) -> int:
    """Bytes the regions take in the blob."""
    return sum(_size(r) for r in regions)


def too_large(regions: list[Region], label: str = "") -> bool:
    """True, with a warning, when the regions do not fit into one blob."""
    size = blob_size(regions)
    if size <= MAX_BLOB:
        return False
    _warn_daily(label, f"loops ignored: blob too large ({size} bytes, at most {MAX_BLOB})")
    return True


def _size(region: Region) -> int:
    rows = region.frames * (region.h // region.scale)
    row_bytes = math.ceil(region.w // region.scale * region.bpp / 8)
    return (1 << region.bpp) * 2 + rows * row_bytes


def _rgb565(r: int, g: int, b: int) -> int:
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _pack(cap: Capture) -> tuple[bytes, Capture]:
    reg = cap.region
    w, h = reg.w // reg.scale, reg.h // reg.scale
    n = len(cap.frames)
    sheet = Image.new("RGB", (w, h * n))
    for i, frame in enumerate(cap.frames):
        small = frame.convert("RGB").resize((w, h), Image.Resampling.NEAREST)
        sheet.paste(small, (0, i * h))
    colors = 1 << reg.bpp
    q = sheet.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = (q.getpalette() or [])[: colors * 3]
    pal += [0] * (colors * 3 - len(pal))
    out = bytearray()
    for i in range(colors):
        out += _rgb565(*pal[i * 3: i * 3 + 3]).to_bytes(2, "little")
    px = q.tobytes()
    if reg.bpp == 8:
        out += px
    else:
        for row in range(h * n):
            line = px[row * w: (row + 1) * w]
            if w % 2:
                line += b"\0"
            out += bytes((line[k] << 4) | line[k + 1] for k in range(0, len(line), 2))
    rgb = q.convert("RGB")
    preview = tuple(
        rgb.crop((0, i * h, w, (i + 1) * h)).resize((reg.w, reg.h), Image.Resampling.NEAREST)
        for i in range(n))
    return bytes(out), Capture(reg, preview)


def build(captures: list[Capture], label: str = "") -> Loops | None:
    """Pack the captures into one blob; None when there is nothing to animate."""
    for index, cap in enumerate(captures):
        if len(cap.frames) != cap.region.frames:
            _warn_daily(label, f"loop region {index} ignored: {len(cap.frames)} frames "
                               f"captured, {cap.region.frames} expected")
    captures = [c for c in captures if len(c.frames) == c.region.frames]
    if not captures:
        return None
    if too_large([c.region for c in captures], label):
        return None
    blob, shown = bytearray(), []
    for cap in captures:
        data, preview = _pack(cap)
        blob += data
        shown.append(preview)
    blob = bytes(blob)
    digest = hashlib.sha1(blob).hexdigest()[:16]
    parts = [f"{r.x},{r.y},{r.w},{r.h},{r.frames},{r.ms},{r.bpp},{r.scale}"
             for r in (c.region for c in captures)]
    header = ";".join([str(VERSION), digest, str(len(blob)), f"{zlib.crc32(blob):08x}", *parts])
    return Loops(header, blob, digest, tuple(shown))


class LoopGuard:
    """Limits how many new blobs a page may produce per day, to spare the device's flash."""

    def __init__(self) -> None:
        self._seen: dict[int, dict[str, float]] = {}  # page -> digest -> first seen

    def allow(self, page: int, digest: str, now: float) -> bool:
        seen = self._seen.setdefault(page, {})
        for old in [d for d, t in seen.items() if now - t >= DAY]:
            del seen[old]
        if digest in seen:
            return True
        if len(seen) >= MAX_NEW_PER_DAY:
            return False
        seen[digest] = now
        return True
