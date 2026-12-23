"""Render look-dev frames into out/: <tag>.png (on black), <tag>_rgb.jpg (final), _base.jpg
(background), _u0.jpg (the pixel's own top crystal, before every crystal touching it has arrived),
_u1.jpg.._u4.jpg (the crystals under it, four deep), _ta.png (R final time, G background time,
B u0 time), _tu.png (u1..u3 times) and _tm.png (R colour-shift weight, G u4 time). Times:
255 first .. 1 last, 0 never. Usage: run.py name[:seed] ..."""

import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)


def tq(arr):
    return np.where(arr > 1.5, 0, 255 - np.clip(arr, 0, 1) * 254).astype(np.uint8)


for arg in sys.argv[1:]:
    name, _, seed = arg.partition(":")
    t0 = time.time()
    mod = __import__(name)
    rgba, t, m, brgb, tb, us, tus = mod.render(int(seed)) if seed else mod.render()
    tag = f"{name}_{seed}" if seed else name
    black = Image.new("RGB", (1024, 600))
    fg = Image.fromarray(rgba, "RGBA")
    black.paste(fg, (0, 0), fg)
    black.save(OUT / f"{tag}.png")
    black.save(OUT / f"{tag}_rgb.jpg", quality=90, subsampling=0)
    Image.fromarray(brgb).save(OUT / f"{tag}_base.jpg", quality=90, subsampling=0)
    for k in range(len(us)):
        Image.fromarray(us[k]).save(OUT / f"{tag}_u{k}.jpg", quality=90, subsampling=0)
    Image.fromarray(np.dstack([tq(t), tq(tb), tq(tus[0])])).save(OUT / f"{tag}_ta.png")
    Image.fromarray(np.dstack([tq(tus[1]), tq(tus[2]), tq(tus[3])])).save(OUT / f"{tag}_tu.png")
    mq = (np.clip(m, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(np.dstack([mq, tq(tus[4]), np.zeros_like(mq)])).save(OUT / f"{tag}_tm.png")
    gb = getattr(mod, "LAST_GBUFFER", None)
    if gb is not None:   # surface data for the live-relighting prototype
        Image.fromarray(gb[0]).save(OUT / f"{tag}_alb.jpg", quality=92, subsampling=0)
        Image.fromarray(gb[1]).save(OUT / f"{tag}_nrm.png")
        Image.fromarray(gb[2]).save(OUT / f"{tag}_gl.png")
        import json
        import art
        (OUT / f"{tag}_light.json").write_text(json.dumps([float(v) for v in art.L]))   # the baked light
        mod.LAST_GBUFFER = None
    print(f"{tag}: {time.time() - t0:.1f}s")
