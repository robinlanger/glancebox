"""Pet page: a pixel owl that shows what Claude Code or Codex is doing.

State `auto`: once the `glancebox-agent` hook has reported for the agent of option `agent`
(any, claude or codex; ctx.agents.known), the server's agent board decides: working, waiting
("needs you"), done or sleeping. Without that hook the old rule holds for any/claude: "working"
while the last push on the claude channel (Claude usage hook or status-line script of the `ai`
page) is younger than ACTIVE_S, else "sleeping"; codex then always sleeps. Option `state`
fixes one of the four, `scale` is the size of one owl pixel on the screen (3..6).

In auto the page asks for attention (the server's `takeover`) while the agent waits, for at
most ATTENTION_S["waiting"] in a row, and during the first ATTENTION_S["done"] of "done";
both are counted from when the deciding session entered its state (AgentBoard.since).
`_next_change` is the earliest of the board's next change, the end of attention and the end
of the old rule's ACTIVE_S, so the server re-renders right then.

The frames are drawn here with Pillow as one sprite sheet of GRID x GRID pixels each; the
template steps through it with a CSS animation, which the server captures as a loop for the
device and stores at GRID x GRID (data-scale).
"""

import base64
import io
from functools import cache

from PIL import Image, ImageDraw

GRID = 32
FPS = 6
ACTIVE_S = 180
CHANNEL = "claude"
STATES = ("working", "waiting", "done", "sleeping")
OPTION_STATES = ("auto", *STATES)
AGENTS = ("any", "claude", "codex")
NAMES = {"claude": "Claude", "codex": "Codex"}
ATTENTION_S = {"waiting": 300, "done": 20}  # how long a state asks for attention
MIN_SCALE, MAX_SCALE, DEFAULT_SCALE = 3, 6, 4
LANGS = ("de", "en")
# duration, refresh and time_format are taken out by the server before validate() runs.
# takeover is a reserved key the server handles itself; the page only reports _attention.
KEYS = ("state", "agent", "scale", "lang")

# auto needs a fresh look at the push inbox: re-render every 30 s unless refresh says
# otherwise, but only send a new picture when the state changes.
DEFAULT_REFRESH = 30
SKIP_UNCHANGED = True
# Only the time of a claude push matters, so no field of it is kept. The agent channel is
# read by the server into ctx.agents; listing it here opens it and wakes this page.
PUSH_KEYS = {CHANNEL: (), "agent": ("agent", "session", "state")}
# While shown, the device asks every 3 s, so a new state shows up within seconds.
LIVE_POLL = 3

TEXT = {
    "de": {"working": "{} arbeitet", "waiting": "{} braucht dich", "done": "{} ist fertig",
           "sleeping": "{} schläft"},
    "en": {"working": "{} is working", "waiting": "{} needs you", "done": "{} is done",
           "sleeping": "{} is asleep"},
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
CHECK = (48, 209, 88)  # the page's green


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
        elif eyes == "happy":  # content: eyes curved up like a smile
            d.ellipse(box, fill=BODY, outline=K)
            d.arc([cx - 3, 12 + dy, cx + 3, 17 + dy], 200, 340, fill=K)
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


def _done():
    frames = []
    # 2 s at 6 fps: the owl rests with happy eyes and takes one slow breath (frames 2..5)
    # beside a green check mark; at the end of the cycle the mark is drawn anew stroke by
    # stroke (frames 8..11). Frame 0 shows the whole mark, as the still picture should.
    # The check sits in the free corner right of the ear tuft, two pixels thick.
    check = [(25, 4), (26, 5), (27, 6), (28, 5), (29, 4), (30, 3), (31, 2), (31, 1)]
    for i in range(12):
        def draw(d, i=i):
            dy = 1 if 2 <= i < 6 else 0
            _owl(d, dy=dy, eyes="happy", wing_l=1, wing_r=1)
            d.line([13, 30, 14, 30], fill=BEAK)
            d.line([17, 30, 18, 30], fill=BEAK)
            shown = check if i < 8 else check[:2 * (i - 8)]
            for x, y in shown:
                d.rectangle([x, y - 1, x, y], fill=CHECK)
        frames.append(_frame(draw))
    return frames


_DRAW = {"working": _working, "sleeping": _sleeping, "waiting": _waiting, "done": _done}


def frames(state: str) -> list[Image.Image]:
    """The GRID x GRID frames of `state` (one of STATES)."""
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
    if options.get("agent", "any") not in AGENTS:
        raise ValueError(f"agent must be one of: {', '.join(AGENTS)}")
    if options.get("lang", "de") not in LANGS:
        raise ValueError("lang must be 'de' or 'en'")


def auto_state(agent: str, ctx) -> tuple[str, str | None, bool, float | None]:
    """(state, deciding agent or None, attention, next change or None) for state `auto`."""
    now = ctx.now.timestamp()
    board = ctx.agents
    if board.known(agent, now):
        state, who = board.state(agent, now)
        changes = [board.next_change(agent, now)]
        attention = False
        if state in ATTENTION_S:
            until = board.since(agent, now) + ATTENTION_S[state]
            attention = now < until
            changes.append(until)
        future = [t for t in changes if t is not None and t > now]
        return state, who, attention, min(future, default=None)
    if agent == "codex":
        return "sleeping", None, False, None
    pushed = ctx.pushed(CHANNEL)
    if pushed is not None and now - pushed.received_at < ACTIVE_S:
        return "working", "claude", False, pushed.received_at + ACTIVE_S
    return "sleeping", None, False, None


def fetch(options: dict, ctx) -> dict:
    lang = options.get("lang", ctx.lang if ctx.lang in LANGS else "de")
    state = options.get("state", "auto")
    agent = options.get("agent", "any")
    who, attention, next_change = None, False, None
    if state == "auto":
        state, who, attention, next_change = auto_state(agent, ctx)
    name = NAMES[who or ("codex" if agent == "codex" else "claude")]
    uri, n = sheet(state)
    scale = options.get("scale", DEFAULT_SCALE)
    data = {"state": state, "text": TEXT[lang][state].format(name), "sheet": uri, "frames": n,
            "scale": scale, "size": GRID * scale, "fps": FPS, "ms": round(n * 1000 / FPS),
            "_attention": attention}
    if next_change is not None:
        data["_next_change"] = next_change
    return data
