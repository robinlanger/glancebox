"""The shared palette: pure black background and the colours approved on the real display."""
import io
import re
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from glancebox.frames import _jinja_env, _static_error_jpeg
from glancebox.render import Renderer

ROOT = Path(__file__).resolve().parents[2]
PALETTE = {
    "bg": "rgb(0,0,0)", "header-bg": "rgb(0,88,200)", "header-alert": "rgb(200,25,30)",
    "fg": "rgb(235,238,242)", "muted": "rgb(152,160,174)", "divider": "rgb(52,58,70)",
    "orange": "rgb(255,159,10)", "red": "rgb(255,69,58)", "yellow": "rgb(255,214,10)",
    "green": "rgb(48,209,88)", "blue": "rgb(64,156,255)",
}
OLD = ("8,10,14", "#080a0e", "rgb(60,200,110)", "#ffd700", "#5aa0ff", "#262624", "#1f1e1d",
       "38,38,36", "rgb(0,135,75)", "rgb(190,25,40)", "rgb(200,0,30)", "rgb(235,235,235)")


def test_base_palette_values():
    css = (ROOT / "server/glancebox/templates/base.html").read_text()
    found = dict(re.findall(r"--([a-z-]+):(rgb\([0-9,]+\))", css))
    assert found == PALETTE


def test_no_old_colours_left_in_templates():
    files = [ROOT / "server/glancebox/templates/base.html",
             *sorted((ROOT / "pages").glob("*/*.html"))]
    for f in files:
        text = f.read_text().lower()
        for old in OLD:
            assert old not in text, f"{f.name} still contains {old}"


def test_static_error_frame_is_black():
    img = Image.open(io.BytesIO(_static_error_jpeg())).convert("RGB")
    assert img.getpixel((120, 120)) == (0, 0, 0)


@pytest.mark.browser
async def test_rendered_page_has_black_background_and_new_header():
    html = _jinja_env([]).from_string(
        '{% extends "base.html" %}{% import "ui.html" as ui %}'
        '{% block body %}{{ ui.header("T", "12:00") }}{% endblock %}').render()
    async with Renderer() as r:
        img = Image.open(io.BytesIO(await r.render_html(html))).convert("RGB")
    assert all(c <= 2 for c in img.getpixel((120, 200)))          # body: black
    hr, hg, hb = img.getpixel((120, 30))                           # header: rgb(0,88,200)
    assert abs(hr - 0) <= 6 and abs(hg - 88) <= 6 and abs(hb - 200) <= 6


@pytest.mark.browser
async def test_text_has_no_coloured_fringes():
    """Grey text on black stays grey: no LCD subpixel antialiasing (it shows on Linux only)."""
    html = _jinja_env([]).from_string(
        '{% extends "base.html" %}{% block body %}'
        '<div style="font-weight:700;font-size:20px">Hamburg Hbf 12:34 ilItT</div>'
        '<div style="font-size:13px;color:var(--muted)">small text with many thin lines</div>'
        '{% endblock %}').render()
    async with Renderer() as r:
        img = Image.open(io.BytesIO(await r.render_html(html))).convert("RGB")
    red, green, blue = img.split()
    spread = max(ImageChops.difference(a, b).getextrema()[1]
                 for a, b in ((red, green), (green, blue), (red, blue)))
    assert spread <= 30
