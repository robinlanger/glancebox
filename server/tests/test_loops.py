import hashlib
import logging
import random
import zlib

import pytest
from PIL import Image

from glancebox import loops


def raw(**kw):  # one valid region, override per test
    return {"x": 10, "y": 20, "w": 8, "h": 4, "loop": "1000", "fps": "4",
            "bpp": None, "scale": None, "key": "k", **kw}


def noise(size, seed):
    rnd = random.Random(seed)
    w, h = size
    return Image.frombytes("RGB", size, bytes(rnd.randrange(256) for _ in range(w * h * 3)))


def test_parse_defaults():
    (r,) = loops.parse_regions([raw(fps=None)])
    assert (r.x, r.y, r.w, r.h, r.frames, r.ms, r.bpp, r.scale) == (10, 20, 8, 4, 8, 125, 4, 1)
    assert r.key == "k"


@pytest.mark.parametrize("bad", [
    {"loop": "abc"}, {"loop": None}, {"loop": "79"}, {"loop": "60001"},
    {"fps": "0.4"}, {"fps": "13"}, {"bpp": "2"}, {"scale": "0"}, {"scale": "9"},
    {"loop": "60000", "fps": "12"},          # 720 frames
    {"loop": "80", "fps": "12"},             # 1 frame
    {"w": 3}, {"x": 236, "w": 8}, {"y": -1}, {"scale": "3"},  # 8 % 3 != 0
])
def test_parse_drops_invalid_with_warning(bad, caplog):
    assert loops.parse_regions([raw(**bad)], "clock") == []
    assert "clock" in caplog.text and "ignored" in caplog.text


def test_parse_drops_too_long_frames(caplog):
    assert loops.parse_regions([raw(loop="4999", fps="0.5")], "clock") == []
    assert "2500 ms per frame, must be 40..2000" in caplog.text


def test_parse_warning_without_label_has_no_prefix(caplog):
    assert loops.parse_regions([raw(loop="abc")]) == []
    assert caplog.records[0].getMessage().startswith("loop region 0 ignored")


def test_blob_size_matches_build():
    reg = loops.parse_regions([raw(fps=None)])
    cap = loops.Capture(reg[0], tuple(noise((8, 4), i) for i in range(8)))
    assert loops.blob_size(reg) == len(loops.build([cap]).blob)


def test_parse_fractional_position_says_whole_numbers(caplog):
    assert loops.parse_regions([raw(x=10.5)], "clock") == []
    assert "whole numbers" in caplog.text


def test_parse_drops_overlap_and_fifth(caplog):
    five = [raw(x=i * 20) for i in range(5)]
    assert len(loops.parse_regions(five)) == 4
    assert len(loops.parse_regions([raw(), raw(x=14)])) == 1


def test_parse_never_raises_on_garbage(caplog):
    assert loops.parse_regions([{}, {"x": "a"}, raw(loop="nan"), raw(fps="inf")], "p") == []
    assert caplog.text.count("ignored") == 4


def test_build_layout_4bpp():
    red, blue = Image.new("RGB", (8, 4), (255, 0, 0)), Image.new("RGB", (8, 4), (0, 0, 255))
    (r,) = loops.parse_regions([raw(loop="500", fps="4")])   # 2 frames, 250 ms
    out = loops.build([loops.Capture(r, (red, blue))])
    assert len(out.blob) == 32 + 2 * 4 * 4
    v, h, n, crc, reg = out.header.split(";")
    assert (v, n, reg) == ("1", "64", "10,20,8,4,2,250,4,1")
    assert h == out.hash == hashlib.sha1(out.blob).hexdigest()[:16]
    assert crc == f"{zlib.crc32(out.blob):08x}"
    pal = [int.from_bytes(out.blob[i:i + 2], "little") for i in range(0, 32, 2)]
    first, second = out.blob[32] >> 4, out.blob[32 + 16] >> 4
    assert {pal[first], pal[second]} == {0xF800, 0x001F}


def test_build_scale_shrinks_and_preview_is_full_size():
    # 8x8 region, scale 4 -> stored 2x2; preview capture frames are 8x8 again
    (r,) = loops.parse_regions([raw(w=8, h=8, loop="500", fps="4", scale="4")])
    frame = Image.new("RGB", (8, 8), (0, 0, 0))
    frame.paste((255, 255, 255), (4, 0, 8, 8))  # right half white
    out = loops.build([loops.Capture(r, (frame, frame))])
    # palette 32 bytes, then 2 frames * 2 rows * 1 byte (2 px at 4 bpp)
    assert len(out.blob) == 32 + 2 * 2 * 1
    assert out.header.endswith(";10,20,8,8,2,250,4,4")
    pal = [int.from_bytes(out.blob[i:i + 2], "little") for i in range(0, 32, 2)]
    for row in out.blob[32:]:
        assert (pal[row >> 4], pal[row & 0xF]) == (0x0000, 0xFFFF)
    (cap,) = out.captures
    assert cap.region == r
    assert [f.size for f in cap.frames] == [(8, 8), (8, 8)]
    assert cap.frames[0].getpixel((1, 5)) == (0, 0, 0)
    assert cap.frames[0].getpixel((6, 5)) == (255, 255, 255)


def test_build_8bpp_row_bytes_and_odd_width_padding():
    frames = (noise((5, 4), 1), noise((5, 4), 2))
    (r8,) = loops.parse_regions([raw(w=5, loop="500", fps="4", bpp="8")])
    out8 = loops.build([loops.Capture(r8, frames)])
    assert len(out8.blob) == 256 * 2 + 2 * 4 * 5  # one byte per pixel, no padding

    (r4,) = loops.parse_regions([raw(w=5, loop="500", fps="4")])
    out4 = loops.build([loops.Capture(r4, frames)])
    rows = out4.blob[32:]
    assert len(rows) == 2 * 4 * 3  # ceil(5 * 4 / 8) = 3 bytes per row
    assert all(rows[i] & 0x0F == 0 for i in range(2, len(rows), 3))  # padded low nibble


def test_build_two_regions_concatenated_in_order():
    a, b = loops.parse_regions([raw(loop="500"), raw(x=100, loop="750", bpp="8")])
    fa = (Image.new("RGB", (8, 4), (255, 0, 0)),) * 2
    fb = (Image.new("RGB", (8, 4), (0, 255, 0)),) * 3
    out = loops.build([loops.Capture(a, fa), loops.Capture(b, fb)])
    assert len(out.blob) == (32 + 2 * 4 * 4) + (512 + 3 * 4 * 8)
    assert out.header.split(";")[4:] == ["10,20,8,4,2,250,4,1", "100,20,8,4,3,250,8,1"]


def test_build_is_deterministic():
    (r,) = loops.parse_regions([raw(w=16, h=16, loop="750", fps="4")])
    frames = tuple(noise((16, 16), i) for i in range(3))
    one = loops.build([loops.Capture(r, frames)])
    two = loops.build([loops.Capture(r, tuple(f.copy() for f in frames))])
    assert one.hash == two.hash and one.blob == two.blob and one.header == two.header


def test_build_too_large_returns_none_with_warning(caplog):
    regions = loops.parse_regions(
        [raw(x=0, y=i * 60, w=240, h=60, loop="4000", fps="12", bpp="8") for i in range(4)], "big")
    assert len(regions) == 4 and all(r.frames == 48 for r in regions)
    frame = Image.new("RGB", (240, 60))
    caps = [loops.Capture(r, (frame,) * 48) for r in regions]
    with caplog.at_level(logging.WARNING):
        assert loops.build(caps, "big") is None
    assert "big" in caplog.text and "too large" in caplog.text


def test_build_empty_returns_none():
    assert loops.build([]) is None


def test_build_skips_capture_with_wrong_frame_count(caplog):
    (r,) = loops.parse_regions([raw(loop="500")])  # expects 2 frames
    assert loops.build([loops.Capture(r, (Image.new("RGB", (8, 4)),))], "short") is None
    assert "short" in caplog.text and "ignored" in caplog.text


def test_guard_allows_30_new_per_day_then_blocks():
    g = loops.LoopGuard()
    assert all(g.allow(1, f"h{i}", 0.0) for i in range(30))
    assert not g.allow(1, "new", 10.0)
    assert g.allow(1, "h3", 10.0)            # known digest
    assert g.allow(2, "new", 10.0)           # other page
    assert g.allow(1, "new", 86401.0)        # window passed


def test_same_warning_is_logged_once_per_day(caplog):
    for _ in range(3):
        assert loops.parse_regions([raw(loop="abc")], "clock") == []
    assert loops.parse_regions([raw(loop="abc")], "other") == []  # another page: its own
    assert caplog.text.count("ignored") == 2
    caplog.clear()
    loops._warn_daily("clock", "loop region 0 ignored: x", now=0.0)
    loops._warn_daily("clock", "loop region 0 ignored: x", now=loops.DAY - 1)
    loops._warn_daily("clock", "loop region 0 ignored: x", now=loops.DAY)
    assert caplog.text.count("ignored: x") == 2


def test_blob_too_large_warning_is_logged_once(caplog):
    regions = [loops.Region(0, i * 60, 240, 60, 48, 83, 8, 1, "") for i in range(4)]
    assert loops.too_large(regions, "big") and loops.too_large(regions, "big")
    assert caplog.text.count("too large") == 1


# Golden vector shared with firmware/test/test_core/test_main.cpp (test_loop_golden_vector):
# both files must hold exactly these values. Region A: 5x4 at 4 bpp (odd stored width, padded
# rows), region B: 4x4 at 8 bpp and scale 2 (2x2 stored pixels); two frames each.
GOLDEN_HEADER = "1;f24e8041d396848a;576;432975eb;0,0,5,4,2,250,4,1;10,0,4,4,2,250,8,2"
GOLDEN_PALETTE = "ffffe00700f81f00"  # white, green, red, blue, black; the rest is zeros
GOLDEN_A_ROWS = "213040213040213040213040" "403120403120403120403120"
GOLDEN_B_ROWS = "0201" "0300" "0003" "0102"


def golden_blob() -> bytes:
    pal = bytes.fromhex(GOLDEN_PALETTE)
    return (pal.ljust(32, b"\0") + bytes.fromhex(GOLDEN_A_ROWS)
            + pal.ljust(512, b"\0") + bytes.fromhex(GOLDEN_B_ROWS))


def test_golden_vector():
    red, green, blue = (255, 0, 0), (0, 255, 0), (0, 0, 255)
    white, black = (255, 255, 255), (0, 0, 0)

    def img(rows):
        im = Image.new("RGB", (len(rows[0]), len(rows)))
        for y, row in enumerate(rows):
            for x, color in enumerate(row):
                im.putpixel((x, y), color)
        return im

    a = loops.Region(0, 0, 5, 4, 2, 250, 4, 1, "")
    b = loops.Region(10, 0, 4, 4, 2, 250, 8, 2, "")
    out = loops.build([
        loops.Capture(a, (img([[red, green, blue, white, black]] * 4),
                          img([[black, white, blue, green, red]] * 4))),
        loops.Capture(b, (img([[red, red, green, green]] * 2 + [[blue, blue, white, white]] * 2),
                          img([[white, white, blue, blue]] * 2 + [[green, green, red, red]] * 2))),
    ])
    assert out.header == GOLDEN_HEADER
    assert out.blob == golden_blob()
