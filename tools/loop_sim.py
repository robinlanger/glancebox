#!/usr/bin/env python3
"""Render samples with their animated regions to what the device would show.

    server/.venv/bin/python tools/loop_sim.py OUTDIR [name ...]

Names come from SAMPLES in tools/render_previews.py (all of them when none are given). Per name
it writes OUTDIR/<name>.png: an animated PNG of the still JPEG with each region's quantized
frames pasted in at device timing, or a still PNG when the page has no loops. Regions with
different timing change on multiples of their frame times; the animation covers one full cycle
of all regions, at most MAX_TOTAL_MS. Prints the regions, frames and blob size per name.
"""
import asyncio
import io
import math
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "tools"))

import render_previews as rp

from glancebox.loops import Loops
from glancebox.render import Renderer

MAX_TOTAL_MS = 20_000


def animation(still: Image.Image, loops: Loops) -> tuple[list[Image.Image], list[int]]:
    """Frames and their durations (ms) of one cycle of all regions, at most MAX_TOTAL_MS."""
    caps = loops.captures
    cycle = math.lcm(*(c.region.ms * len(c.frames) for c in caps))
    total = min(cycle, MAX_TOTAL_MS)
    # A frame changes on a multiple of some region's ms, so these are all multiples of their
    # greatest common divisor; equal neighbours are merged instead of repeated.
    times = sorted({t for c in caps for t in range(0, total, c.region.ms)})
    images = []
    for t in times:
        img = still.copy()
        for c in caps:
            img.paste(c.frames[(t // c.region.ms) % len(c.frames)], (c.region.x, c.region.y))
        images.append(img)
    durations = [b - a for a, b in zip(times, [*times[1:], total])]
    return images, durations


async def simulate(out: Path, names: list[str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    async with Renderer() as renderer:
        for name in names:
            html, _anim = rp.sample_html(name)
            jpeg, loops = await renderer.render_html_loops(html, label=name)
            still = Image.open(io.BytesIO(jpeg)).convert("RGB")
            if loops is None:
                still.save(out / f"{name}.png")
                print(f"{name}: no loops (jpeg {len(jpeg)} B)")
                continue
            images, durations = animation(still, loops)
            # APNG: lossless like the device; loop=0 plays forever.
            images[0].save(out / f"{name}.png", save_all=True, append_images=images[1:],
                           duration=durations, loop=0)
            frames = "+".join(str(len(c.frames)) for c in loops.captures)
            print(f"{name}: {len(loops.captures)} region(s), frames {frames}, "
                  f"blob {len(loops.blob)} B (jpeg {len(jpeg)} B)")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: loop_sim.py OUTDIR [name ...]", file=sys.stderr)
        return 2
    names = argv[2:] or list(rp.SAMPLES)
    unknown = [n for n in names if n not in rp.SAMPLES]
    if unknown:
        print(f"unknown sample(s): {', '.join(unknown)}; known: {', '.join(rp.SAMPLES)}",
              file=sys.stderr)
        return 1
    asyncio.run(simulate(Path(argv[1]), names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
