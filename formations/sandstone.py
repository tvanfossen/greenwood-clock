"""Sandstone look-dev: Liesegang-banded "wonderstone", a polished slab.

Growth model: iron-bearing water seeps into the sandstone from its fractures and edges; iron
oxide precipitates in bands parallel to each front, at depths from the source that follow the
Liesegang / Jablczynski spacing law (geology.liesegang: x_(n+1) = x_n (1 + p)), p drawn per
render. Bands precipitate one after another away from each source, so the reveal follows that
order. Per render: the fracture network, p and the band rhythm, each band's tint and strength,
the grain, and the light."""

import math

import numpy as np
from PIL import Image, ImageDraw

from art import SS, Canvas, L, hexc, mix, noise
from geology import liesegang

TURNS = [0, -14, 16]   # iron bands: rust-orange -> ochre-yellow (goethite/limonite) -> maroon (hematite)
LAST_GBUFFER = None
LO = 4   # distance field computed at 1/LO of the canvas


def fractures(rng, w, h):
    """A few gently wandering fractures crossing the slab (polylines, canvas px)."""
    lines = []
    for _ in range(int(rng.integers(2, 5))):
        if rng.random() < 0.5:
            x, y, a = rng.uniform(0, w), 0.0, rng.uniform(0.35, 2.8)
        else:
            x, y, a = 0.0, rng.uniform(0, h), rng.uniform(-1.2, 1.2)
        pts = [(x, y)]
        while -50 <= x <= w + 50 and -50 <= y <= h + 50 and len(pts) < 400:
            a += rng.normal(0, 0.06)
            x += math.cos(a) * 12 * SS
            y += math.sin(a) * 12 * SS
            pts.append((x, y))
        lines.append(pts)
    return lines


def distance(lines, w, h):
    """Distance (canvas px) from every pixel to the nearest fracture or slab edge."""
    lw, lh = w // LO, h // LO
    ys, xs = np.mgrid[0:lh, 0:lw].astype(np.float32)
    d = np.minimum(np.minimum(xs, lw - 1 - xs), np.minimum(ys, lh - 1 - ys)) * LO
    for pts in lines:
        p = np.array(pts, np.float32) / LO
        for (x0, y0), (x1, y1) in zip(p[:-1], p[1:]):
            dx, dy = x1 - x0, y1 - y0
            ln = dx * dx + dy * dy + 1e-6
            t = np.clip(((xs - x0) * dx + (ys - y0) * dy) / ln, 0, 1)
            seg = np.hypot(xs - (x0 + t * dx), ys - (y0 + t * dy)) * LO
            d = np.minimum(d, seg)
    img = Image.fromarray(d).resize((w, h), Image.BILINEAR)
    return np.asarray(img, np.float32)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    lines = fractures(rng, w, h)
    d = distance(lines, w, h)
    d = d + (noise(rng, w, h, 70 * SS) - 0.5) * 28 * SS + (noise(rng, w, h, 18 * SS, 3) - 0.5) * 6 * SS
    d = np.maximum(d, 0)

    # bands by the spacing law, from the source inward; each its own tint and strength
    p = rng.uniform(0.07, 0.22)
    xs = np.array(liesegang(rng.uniform(12, 20) * SS, p, float(d.max()) + 1, jitter=0.2, rng=rng), np.float32)
    nb = len(xs)
    idx = np.clip(np.searchsorted(xs, d) - 1, 0, nb - 1)
    lo, hi = xs[idx], np.append(xs[1:], xs[-1] * (1 + p))[idx]
    u = np.clip((d - lo) / np.maximum(hi - lo, 1e-3), 0, 1)            # place within the band gap
    width = rng.uniform(0.25, 0.6, nb)[idx]                            # the iron band's share
    sharp = np.clip((width - u) / 0.05, 0, 1)                           # band at the inner edge of each gap
    strength = rng.uniform(0.6, 1.0, nb)[idx] * (0.55 + 0.45 * np.exp(-xs[idx] / (rng.uniform(0.6, 1.4) * d.max())))
    tints = [hexc("8a2e12"), hexc("b0521f"), hexc("c98a34"), hexc("5e2410"), hexc("9b3f2a"), hexc("d39a4a")]
    tint = np.array(tints, np.float32)[rng.integers(0, len(tints), nb)][idx]
    halo = np.clip(1 - u / (width * 2.2), 0, 1) * 0.35                  # iron staining fades past the band

    # sandstone: cream grains with fine speckle
    grain = noise(rng, w, h, 3 * SS, 2)
    speck = rng.random((h, w)) > 0.992
    sand = mix(hexc("efe3c8"), hexc("dcc9a4"), grain)
    sand = np.where(speck[..., None], hexc("9a8768"), sand)
    iron = np.clip(sharp + halo, 0, 1) * strength
    alb = mix(sand, tint * (0.85 + 0.25 * grain)[..., None], iron)

    # fractures themselves: dark iron-filled veins
    vm = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(vm)
    for pts in lines:
        dr.line(pts, fill=255, width=int(2.5 * SS))
    vein = np.asarray(vm, np.float32) / 255.0
    alb = mix(alb, hexc("3b1a0b"), vein)

    # polished slab: grains give a faint bump, the face a soft gloss toward the light
    gy, gx = np.gradient(grain * 0.6 * SS)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    diff = np.clip(nrm @ L, 0, 1)
    hv = L + np.array([0, 0, 1.0])
    hv /= np.linalg.norm(hv)
    sx, sy = w * (0.5 + 0.42 * hv[0] / hv[2]), h * (0.5 + 0.42 * hv[1] / hv[2])
    gloss = np.exp(-(((X - sx) / (w * 0.3)) ** 2 + ((Y - sy) / (h * 0.25)) ** 2))
    col = alb * (0.45 + 0.65 * diff)[..., None] + (0.07 * gloss)[..., None]

    # plain sandstone first (the slab cut), then the bands precipitate away from each source
    t_sand = np.clip(0.08 * (X / w + Y / h) * 0.5 + 0.02 * grain, 0, 0.1).astype(np.float32)
    sand_col = sand * (0.45 + 0.65 * diff)[..., None] + (0.07 * gloss)[..., None]
    cv.rgb[:] = np.clip(sand_col, 0, 1)
    cv.a[:] = 1.0
    cv.t[:] = t_sand
    cv.alb[:] = sand
    cv.nrm[:] = nrm
    cv.gl[:] = 0.12
    cv.base()
    banded = (iron > 0.03) | (vein > 0.3)
    # the model's order (nearer the source first) with the diffusion time law: the front's depth
    # goes as sqrt(t) (Liesegang time law), so the stained AREA grows ~ sqrt(t): t = rank^2. Colour
    # sweeps in fast at first (a quarter of the bands by 15% of the growth, half by 35%) and the wide inner
    # bands close last, instead of the slab staying cream until late
    dsel = d[banded]
    rk = np.empty(dsel.size, np.float32)
    rk[np.argsort(dsel, kind="stable")] = np.linspace(0, 1, dsel.size, dtype=np.float32)
    tb = np.full(d.shape, 2.0, np.float32)
    tb[banded] = 0.1 + 0.86 * rk * rk
    tb = np.where(vein > 0.3, 0.1, tb).astype(np.float32)
    cv.rgb[:] = np.where(banded[..., None], np.clip(col, 0, 1), cv.rgb)
    cv.alb[:] = np.where(banded[..., None], alb, cv.alb)
    cv.m[:] = np.where(banded, 1.0, cv.m)
    cv.t[:] = np.where(banded, tb, cv.t)
    cv.tc[:] = np.where(banded, tb, cv.tc)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.12, 0.85)
    return cv.finish()
