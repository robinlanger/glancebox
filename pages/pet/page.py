"""Pet page: a pixel owl that shows whether Claude Code is working or asleep.

State `auto`: "working" while the last push on the claude channel (from the Claude usage hook
or status-line script of the `ai` page) is younger than ACTIVE_S, else "sleeping". This is
crude: the hook reports after answers and tool calls, so the owl may type on for up to
ACTIVE_S after Claude stops. Option `state` fixes one of the two, `scale` is the size of one
owl pixel on the screen (3..6). The frames are drawn here with Pillow as one sprite sheet of
GRID x GRID pixels each; the template steps through it with a CSS animation, which the server
captures as a loop for the device and stores at GRID x GRID (data-scale).

The "waiting" drawing (Claude needs you) has no event to come from yet; it is kept for later
and reachable only through sheet("waiting").
"""

import base64
import io
from functools import cache

from PIL import Image, ImageDraw

GRID = 32
FPS = 6
ACTIVE_S = 180
CHANNEL = "claude"
OPTION_STATES = ("auto", "working", "sleeping")
MIN_SCALE, MAX_SCALE, DEFAULT_SCALE = 3, 6, 4
LANGS = ("de", "en")
# duration, refresh and time_format are taken out by the server before validate() runs.
KEYS = ("state", "scale", "lang")

# auto needs a fresh look at the push inbox: re-render every 30 s unless refresh says
# otherwise, but only send a new picture when the state changes.
DEFAULT_REFRESH = 30
SKIP_UNCHANGED = True
# Only the time of a push matters, so no field of it is kept.
PUSH_KEYS = {CHANNEL: ()}

TEXT = {
    "de": {"working": "Claude arbeitet", "sleeping": "Claude schläft",
           "waiting": "Claude braucht dich"},
    "en": {"working": "Claude is working", "sleeping": "Claude is asleep",
           "waiting": "Claude needs you"},
}

K = (34, 24, 30)        # outline
BODY = (146, 104, 190)  # violet owl
DARK = (104, 70, 150)
BELLY = (236, 222, 246)
WHITE = (255, 255, 255)
PUPIL = (24, 20, 34)
BEAK = (255, 186, 48)
LID = (120, 130, 148)
LID_D = (78, 86, 104)
GLOW = (96, 208, 255)
Z = (152, 160, 174)
ALERT = (255, 96, 80)


def _owl(d, dy=0, eyes="open", gaze=0, wing_l=0, wing_r=0, glow=False, raised=None):
    # ear tufts
    d.polygon([(7, 10 + dy), (8, 4 + dy), (13, 8 + dy)], fill=DARK, outline=K)
    d.polygon([(24, 10 + dy), (23, 4 + dy), (18, 8 + dy)], fill=DARK, outline=K)
    # body
    d.ellipse([5, 6 + dy, 26, 29], fill=BODY, outline=K)
    d.ellipse([10, 16 + dy, 21, 29], fill=BELLY)
    for x, y in ((13, 20), (17, 20), (15, 23), (12, 25), (18, 25)):  # chest feathers
        d.point((x, y + dy), fill=BODY)
    # wings
    d.ellipse([3, 14 + dy + wing_l, 8, 24 + dy + wing_l], fill=DARK, outline=K)
    if raised is None:
        d.ellipse([23, 14 + dy + wing_r, 28, 24 + dy + wing_r], fill=DARK, outline=K)
    else:  # right wing up in the air, waving
        d.polygon([(24, 16), (25, 12), (27 + raised, 5), (30 + raised, 6), (28, 15), (26, 18)],
                  fill=DARK, outline=K)
    # eyes
    for cx in (11, 20):
        box = [cx - 4, 9 + dy, cx + 4, 17 + dy]
        if eyes == "closed":
            d.ellipse(box, fill=BODY, outline=K)
            d.arc([cx - 3, 10 + dy, cx + 3, 15 + dy], 20, 160, fill=K)
        else:
            d.ellipse(box, fill=(214, 240, 255) if glow else WHITE, outline=K)
            px = cx + gaze
            if eyes == "half":
                d.rectangle([cx - 3, 10 + dy, cx + 3, 12 + dy], fill=BODY)
                d.line([cx - 4, 13 + dy, cx + 4, 13 + dy], fill=K)
                d.rectangle([px - 1, 14 + dy, px + 1, 15 + dy], fill=PUPIL)
            else:
                d.rectangle([px - 1, 12 + dy, px + 1, 14 + dy], fill=PUPIL)
                d.point((px - 1, 12 + dy), fill=WHITE)
    # beak
    d.polygon([(15, 16 + dy), (16, 16 + dy), (16, 18 + dy), (15, 18 + dy)], fill=BEAK)
    d.point((15, 19 + dy), fill=BEAK)
    d.point((16, 19 + dy), fill=BEAK)


def _laptop(d, blink):
    d.rectangle([8, 21, 23, 30], fill=LID, outline=K)
    d.rectangle([10, 23, 21, 28], fill=LID_D)
    d.rectangle([15, 25, 16, 26], fill=GLOW if blink else WHITE)
    d.rectangle([5, 30, 26, 31], fill=LID_D, outline=K)


def _frame(draw_fn):
    img = Image.new("RGB", (GRID, GRID), (0, 0, 0))
    draw_fn(ImageDraw.Draw(img))
    return img


def _working():
    frames = []
    gazes = [0, 0, -1, -1, 0, 0, 1, 1, 0, 0, 0, 0]
    for i in range(12):
        def draw(d, i=i):
            eyes = "closed" if i == 10 else "open"
            _owl(d, eyes=eyes, gaze=gazes[i], wing_l=2 if i % 2 == 0 else 0,
                 wing_r=2 if i % 2 == 1 else 0, glow=True)
            _laptop(d, i % 4 < 2)
            # sparks of "code" hopping off the keys
            sparks = [(3, 27), (2, 24), (28, 27), (29, 24)]
            x, y = sparks[i % 4]
            d.point((x, y), fill=GLOW)
            d.point((x + (1 if x < 16 else -1), y - 1), fill=WHITE)
        frames.append(_frame(draw))
    return frames


def _sleeping():
    frames = []
    for i in range(12):
        def draw(d, i=i):
            dy = 1 if i >= 6 else 0  # slow breathing
            _owl(d, dy=dy + 1, eyes="closed")
            d.line([13, 30, 14, 30], fill=BEAK)
            d.line([17, 30, 18, 30], fill=BEAK)
            # a "z" drifting up to the right, three sizes
            step = i % 12
            zx, zy = 23 + step // 3, 10 - (step * 2) // 3
            size = 3 + step // 5
            d.line([zx, zy, zx + size, zy], fill=Z)
            d.line([zx + size, zy, zx, zy + size], fill=Z)
            d.line([zx, zy + size, zx + size, zy + size], fill=Z)
        frames.append(_frame(draw))
    return frames


def _waiting():
    frames = []
    for i in range(12):
        def draw(d, i=i):
            up = i % 6 < 3
            _owl(d, eyes="open", gaze=0, raised=1 if up else -1)
            d.line([13, 30, 14, 30], fill=BEAK)
            d.line([17, 30, 18, 30], fill=BEAK)
            if i % 4 < 3:  # blinking "!"
                d.rectangle([2, 2, 3, 8], fill=ALERT)
                d.rectangle([2, 10, 3, 11], fill=ALERT)
        frames.append(_frame(draw))
    return frames


_DRAW = {"working": _working, "sleeping": _sleeping, "waiting": _waiting}


def frames(state: str) -> list[Image.Image]:
    """The GRID x GRID frames of `state` ("working", "sleeping" or "waiting")."""
    return _DRAW[state]()


@cache
def sheet(state: str) -> tuple[str, int]:
    """(data URI of the horizontal sprite sheet, number of frames)."""
    pictures = frames(state)
    img = Image.new("RGB", (GRID * len(pictures), GRID))
    for i, f in enumerate(pictures):
        img.paste(f, (i * GRID, 0))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(), len(pictures)


def validate(options: dict) -> None:
    for key in options:
        if key not in KEYS:
            raise ValueError(f"unknown key {key!r}; allowed: {', '.join(KEYS)}")
    if options.get("state", "auto") not in OPTION_STATES:
        raise ValueError(f"state must be one of: {', '.join(OPTION_STATES)}")
    scale = options.get("scale", DEFAULT_SCALE)
    if isinstance(scale, bool) or not isinstance(scale, int) or not (
            MIN_SCALE <= scale <= MAX_SCALE):
        raise ValueError(f"scale must be a whole number from {MIN_SCALE} to {MAX_SCALE}")
    if options.get("lang", "de") not in LANGS:
        raise ValueError("lang must be 'de' or 'en'")


def fetch(options: dict, ctx) -> dict:
    lang = options.get("lang", ctx.lang if ctx.lang in LANGS else "de")
    state = options.get("state", "auto")
    if state == "auto":
        pushed = ctx.pushed(CHANNEL)
        active = pushed is not None and ctx.now.timestamp() - pushed.received_at < ACTIVE_S
        state = "working" if active else "sleeping"
    uri, n = sheet(state)
    scale = options.get("scale", DEFAULT_SCALE)
    return {"state": state, "text": TEXT[lang][state], "sheet": uri, "frames": n,
            "scale": scale, "size": GRID * scale, "fps": FPS, "ms": round(n * 1000 / FPS)}
