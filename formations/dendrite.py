"""Manganese dendrites ("fossil ferns") on a cream limestone bedding plane.

Growth: Chopard, Herrmann & Vicsek (1991, Nature 353, 409): manganese-bearing water seeps in
from fractures; the reactant diffuses through the rock and precipitates (as Mn oxide) where it
meets the growing aggregate, which gives fractal, fern-like dendrites growing away from the
fracture. Modelled as diffusion-limited aggregation (Witten & Sander 1981, geology.dla) seeded
along the fractures, with a sticking probability drawn per render (lower sticking = denser,
bushier ferns, as at higher reactant supply in the paper). The solution enters along two or three
fractures; a few points along each (lognormal supply) grow their own ferns, all out of the side
of the fracture the solution seeps into (dla_fast.grow with walkers fanned to that side), so the
ferns plume away from the crack instead of lining it as a ribbon; the particle budget keeps them to
about half the stone. Reveal time = precipitation order.
Light: per-render key light L on the stone's bedding relief; the oxide is matte, with a faint
rust halo where the solution stained the rock around it.
"""

import math

import numpy as np
from PIL import Image, ImageFilter

from art import SS, Canvas, L, half_vector, hexc, mix, noise
from dla_fast import grow, precipitate_map

# only the oxide (and its stain halo) takes a burst; the limestone is host rock, painted before base()
TURNS = [0, 16, -14]   # black-brown Mn oxide -> red-brown hematite dendrites -> ochre limonite dendrites
LAST_GBUFFER = None

CREAM, BUFF, STAIN = hexc("efe3c6"), hexc("cdb48a"), hexc("a8774a")
OXIDE_D, OXIDE_L = hexc("1c130c"), hexc("5e3d22")   # black-brown cores, browner twigs
CELL = 2   # one lattice cell = CELL screen px (no vertical row of ticks: seeds are sparse)


def fractures(rng, gw, gh):
    """Two to four fractures across the bedding plane: wandering cracks, some running in from a
    screen edge. Returns their polylines (lattice cells)."""
    lines = []
    for _ in range(int(rng.integers(2, 4))):
        side = rng.integers(0, 4)
        x, y = [(rng.uniform(0, gw), 0.0), (0.0, rng.uniform(0, gh)), (rng.uniform(0, gw), gh - 1.0),
                (gw - 1.0, rng.uniform(0, gh))][side]
        a = math.atan2(gh / 2 - y, gw / 2 - x) + rng.normal(0, 0.6)
        pts = []
        for _ in range(int(rng.uniform(0.4, 1.1) * (gw + gh))):
            if not (0 <= x < gw and 0 <= y < gh):
                break
            pts.append((x, y))
            a += rng.normal(0, 0.05)
            x, y = x + math.cos(a), y + math.sin(a)
        lines.append(pts)
    return lines


def sources(rng, lines):
    """Where the solution wells out of each fracture: a few points along it (each grows its own
    fern), all on the side the solution seeps into (a fracture feeds one face of the bedding
    plane), each fed a lognormal share. Returns seeds (cells), fan angles, supply weights."""
    seeds, fan = [], []
    for pts in lines:
        if len(pts) < 4:
            continue
        side = 1.0 if rng.random() < 0.5 else -1.0
        k = int(rng.integers(3, 12))
        while k < len(pts) - 2:
            (x0, y0), (x1, y1) = pts[k - 2], pts[k + 2]
            a = math.atan2(y1 - y0, x1 - x0) + side * math.pi / 2
            seeds.append((int(pts[k][0]), int(pts[k][1])))
            fan.append(a + rng.normal(0, 0.2))
            k += int(rng.integers(28, 60))
    return seeds, np.array(fan), rng.lognormal(0, 0.7, len(seeds))


def limestone(cv):
    """The bedding plane: cream to buff, faint laminae and pores, lit by L through its relief."""
    rng = cv.rng
    w, h = cv.w, cv.h
    n = noise(rng, w, h, 260 * SS)
    f = noise(rng, w, h, 10 * SS, 3)
    X, Y = cv.grid(0, 0, w, h)
    ang = rng.uniform(0, math.pi)
    lam = 0.5 + 0.5 * np.sin(((X * math.cos(ang) + Y * math.sin(ang)) / (30 * SS)) + 5 * n)
    alb = mix(CREAM, BUFF, np.clip(0.25 + 0.5 * n + 0.15 * lam, 0, 1))
    alb = mix(alb, STAIN, np.clip((n - 0.62) * 2.5, 0, 1) * 0.35)
    alb = alb * (1 - 0.12 * np.clip((0.3 - f) * 5, 0, 1))[..., None]     # pores
    hgt = 3.0 * SS * (0.6 * f + 0.4 * lam)
    gy, gx = np.gradient(hgt)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    k = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = np.clip(alb * (0.45 + 0.6 * k)[..., None], 0, 1)
    cv.a[:] = 1.0
    cv.alb[:] = alb
    cv.nrm[:] = nrm
    cv.gl[:] = 0.03
    cv.m[:] = 0.0
    cv.t[:] = (0.08 * (0.6 * n + 0.4 * lam)).astype(np.float32)


def stain_lines(cv, lines):
    """Each fracture shows as a faint, slightly darker iron-stained trace in the stone."""
    from PIL import ImageDraw as _D
    m = Image.new("L", (cv.w, cv.h), 0)
    d = _D.Draw(m)
    s = CELL * SS
    for pts_l in lines:
        if len(pts_l) > 1:
            d.line([((x + 0.5) * s, (y + 0.5) * s) for x, y in pts_l], fill=255, width=max(1, SS))
    k = np.asarray(m.filter(ImageFilter.GaussianBlur(2.5 * SS)), np.float32) / 255.0
    k = np.clip(k * 1.6, 0, 1)[..., None]
    cv.rgb[:] = cv.rgb * (1 - 0.25 * k) + STAIN * 0.6 * 0.25 * k
    cv.alb[:] = cv.alb * (1 - 0.25 * k) + STAIN * 0.6 * 0.25 * k


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    limestone(cv)
    gw, gh = 1024 // CELL, 600 // CELL
    lines = fractures(rng, gw, gh)
    stain_lines(cv, lines)
    cv.base()
    seeds, fan, supply = sources(rng, lines)
    stick = rng.uniform(0.55, 0.95)
    n_target = int(rng.uniform(0.065, 0.085) * gw * gh)   # caps the ferns at about half the stone (check 1: 0.06 gave ~1/3)
    parent, pts = grow(rng, gw, gh, seeds, n_target, stick, walkers=4000, near_frac=1.0, r_near=(6, 20),
                       supply=supply, fan=fan, fan_spread=0.55, max_iter=60000)
    n_seed = int(sum(1 for q in parent if q < 0))
    tmap, near = precipitate_map(cv.w, cv.h, parent, pts, n_seed, CELL * SS, width=(0.45, 0.4), jitter=0.3)
    has = np.isfinite(tmap)
    halo = np.asarray(Image.fromarray((has * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5 * SS)),
                      np.float32) / 255.0
    halo = np.clip(halo * 2.2, 0, 1)
    mottle = noise(rng, cv.w, cv.h, 6 * SS, 2)
    hv = half_vector()

    def tfun(X, Y):
        xi, yi = X.astype(np.int32), Y.astype(np.int32)
        return 0.1 + 0.88 * np.clip(near[yi, xi], 0, 1)

    def shade(X, Y):
        xi, yi = X.astype(np.int32), Y.astype(np.int32)
        ox = has[yi, xi].astype(np.float32)
        hl = halo[yi, xi]
        alb_ox = mix(OXIDE_D, OXIDE_L, np.clip(mottle[yi, xi] * 0.8, 0, 1))
        alb = mix(mix(STAIN * 0.85, OXIDE_D, 0.2), alb_ox, ox)
        k = 0.55 + 0.45 * max(0.0, float(L[2]))
        sp = max(0.0, float(hv[2])) ** 30 * 0.08
        rgb = np.clip(alb * k + sp * ox[..., None], 0, 1)
        a = np.clip(ox * 0.96 + (1 - ox) * hl * 0.32, 0, 1)
        return rgb, a, alb, np.array([0.0, 0.0, 1.0]), 0.06

    cv.paint(0, 0, cv.w, cv.h, np.isfinite(near).astype(np.float32), shade, t=tfun, shift=1.0)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.08, 0.85)
    return cv.finish()
