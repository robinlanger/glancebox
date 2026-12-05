"""The device parses X-Loop with its own limits; they must equal the server's (loops.py)."""

import math
import re
import zlib
from pathlib import Path

from PIL import Image

from glancebox import loops

HEADER = Path(__file__).resolve().parents[2] / "firmware" / "lib" / "core" / "loops.h"


def _constant(name: str) -> int:
    m = re.search(rf"\b{name}\s*=\s*(\d+)\s*;", HEADER.read_text(encoding="utf-8"))
    assert m, f"{name} not found in {HEADER}"
    return int(m.group(1))


def test_firmware_loop_limits_match_server():
    assert _constant("kLoopMaxRegions") == loops.MAX_REGIONS
    assert _constant("kLoopMaxBytes") == loops.MAX_BLOB
    assert _constant("kLoopMaxFrames") == loops.MAX_FRAMES
    assert _constant("kLoopMinMs") == loops.MIN_MS
    assert _constant("kLoopMaxMs") == loops.MAX_MS
    assert _constant("kLoopMaxScale") == loops.MAX_SCALE
    assert _constant("kLoopMinSide") == loops.MIN_SIDE
    assert _constant("kLoopScreen") == loops.SCREEN
    # loops.py has no name for the minimum frame count; its check reads "2 <= frames"
    assert _constant("kLoopMinFrames") == 2


def test_blob_size_follows_the_documented_formula():
    # scaled 8 bpp region with an odd stored width: 40 / 8 = 5 pixels per row
    x, y, w, h, frames, ms, bpp, scale = 16, 24, 40, 24, 3, 100, 8, 8
    region = loops.Region(x, y, w, h, frames, ms, bpp, scale, "")
    images = tuple(Image.new("RGB", (w, h), (i * 60, 120, 255 - i * 60)) for i in range(frames))
    built = loops.build([loops.Capture(region, images)])
    assert built is not None
    version, digest, size, crc, part = built.header.split(";")
    assert digest == built.hash
    expected = 2 * 2**bpp + frames * (h // scale) * math.ceil((w // scale) * bpp / 8)
    assert version == "1"
    assert int(size) == expected == len(built.blob)
    assert crc == f"{zlib.crc32(built.blob):08x}"
    assert part == f"{x},{y},{w},{h},{frames},{ms},{bpp},{scale}"
