"""Crack networks for the look-dev (lapis veins, septarian septa): fronts propagate step by step,
wander, branch at a steep angle, and stop where they meet an earlier crack (a T-junction), after
Iben & O'Brien (2006, SCA 177-185); rasterised into a mask and a time map for one paint."""

import math

import numpy as np
from PIL import Image, ImageDraw


def grow(rng, tips, inside, step=4.0, speed=400.0, wander=0.12, branch_p=0.04, branch_angle=(1.0, 1.4),
         max_steps=4000, steer=None, cell=3.0):
    """Propagate crack tips. tips: [(x, y, angle, t0, depth)]. inside(x, y) -> bool keeps cracks
    in the material; steer(x, y, a) -> angle nudges direction (e.g. radial). Returns segments
    [(x0, y0, x1, y1, t, depth)] in the order they formed."""
    occ = {}
    segs = []
    live = [dict(x=x, y=y, a=a, t=t, d=d, id=i, n=0) for i, (x, y, a, t, d) in enumerate(tips)]
    next_id = len(live)
    for _ in range(max_steps):
        if not live:
            break
        born = []
        for tip in live:
            a = tip["a"] + rng.normal(0, wander)
            if steer is not None:
                a = steer(tip["x"], tip["y"], a)
            nx, ny = tip["x"] + step * math.cos(a), tip["y"] + step * math.sin(a)
            key = (int(nx // cell), int(ny // cell))
            other = occ.get(key)
            hit = other is not None and (other[0] != tip["id"] or tip["n"] - other[1] > 3)
            if not inside(nx, ny):
                tip["dead"] = True
                continue
            segs.append((tip["x"], tip["y"], nx, ny, tip["t"], tip["d"]))
            if hit:
                tip["dead"] = True   # met an earlier crack: a T-junction
                continue
            occ[key] = (tip["id"], tip["n"])
            tip.update(x=nx, y=ny, a=a, t=tip["t"] + step / speed, n=tip["n"] + 1)
            if rng.random() < branch_p:
                side = 1 if rng.random() < 0.5 else -1
                born.append(dict(x=nx, y=ny, a=a + side * rng.uniform(*branch_angle), t=tip["t"],
                                 d=tip["d"] + 1, id=next_id, n=0))
                next_id += 1
        live = [t for t in live if not t.get("dead")] + born
    return segs


def raster(shape, segs, width, value, scale=1.0):
    """Draw segments (display px, x scale) into a float mask and value map at `shape` (h, w).
    width(seg) -> px, value(seg) -> float. Later segments draw over earlier ones."""
    h, w = shape
    mask = Image.new("L", (w, h), 0)
    val = Image.new("F", (w, h), 0.0)
    dm, dv = ImageDraw.Draw(mask), ImageDraw.Draw(val)
    for s in segs:
        x0, y0, x1, y1 = (c * scale for c in s[:4])
        wd = max(1, int(round(width(s) * scale)))
        v = float(value(s))
        dm.line([(x0, y0), (x1, y1)], fill=255, width=wd)
        dv.line([(x0, y0), (x1, y1)], fill=v, width=wd)
        if wd > 2:
            r = wd / 2
            dm.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=255)
            dv.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=v)
    return np.asarray(mask, np.float32) / 255.0, np.asarray(val, np.float32)
