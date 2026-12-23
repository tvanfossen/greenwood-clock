"""Dendritic agate: milky blue-grey chalcedony with black manganese dendrites suspended in it.

Growth: Chopard, Herrmann & Vicsek (1991, Nature 353, 409): Mn-bearing solution seeps along
hairline fractures and around inclusions in the still-gelatinous silica; the reactant diffuses
and precipitates where it meets the aggregate, giving fractal, fern-like dendrites (DLA, Witten &
Sander 1981; dla_fast.grow): one plume per entry point, points along one or two hairline cracks
plus interior inclusions, each fed a lognormal share of the solution; sticking probability and reach drawn per render. The dendrites sit at
several depths in the translucent stone: each depth is its own aggregate, the deeper ones softer
and veiled by the chalcedony (depth haze). Reveal time = precipitation order, deep layers first.
Light: per-render key light L: the polished face's broad glare and a soft reflection on L's
side; the chalcedony's colour shifts, the oxide stays black.
"""

import math

import numpy as np
from PIL import Image, ImageFilter

from art import SS, Canvas, L, hexc, mix, noise
from dla_fast import grow, precipitate_map

# the burst is the dendrites only (the chalcedony is host stone, painted before base()):
TURNS = [0, 16, -100]   # black-brown Mn oxide -> red-brown iron plumes -> green moss agate
LAST_GBUFFER = None

MILK, BLUE, GREY, RIND = hexc("dfe5ec"), hexc("9fb1c4"), hexc("7d8896"), hexc("c9c2b4")
OX_D, OX_L = hexc("1a130e"), hexc("5a3a20")   # black-brown cores, brown twigs (colour a burst can turn)
# one sharp layer: the veiled deep layers read as pre-printed 'ghosts' of dendrites still to come
DEPTHS = ((0.0, 0.0, 0.97, 2),)   # (haze, blur, opacity, cell)


def chalcedony(cv):
    """The polished face: milky, cloudy, translucent blue-grey; a faint banded rind along one
    edge; broad polish glare and a soft reflection toward L."""
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    cloud = noise(rng, w, h, 200 * SS, 4)
    fine = noise(rng, w, h, 18 * SS, 3)
    alb = mix(GREY, BLUE, np.clip(0.2 + 0.9 * cloud, 0, 1))
    alb = mix(alb, MILK, np.clip((cloud - 0.45) * 1.8 + 0.25 * (fine - 0.5), 0, 0.85))
    # (no edge rind or straight milky band: both read as a stripe artefact along one screen edge)
    gx, gy = (0.5 + 0.45 * L[0]) * w, (0.5 + 0.45 * L[1]) * h
    glare = np.exp(-(((X - gx) / (0.5 * w)) ** 2 + ((Y - gy) / (0.45 * h)) ** 2)) * (1 - 0.5 * L[2])
    cx = (0.5 + 0.35 * L[0]) * w
    refl = np.exp(-((X - cx + 0.25 * (Y - gy)) / (0.06 * w)) ** 2 - ((Y - gy) / (0.3 * h)) ** 2)
    col = alb * (0.72 + 0.18 * L[2] + 0.12 * glare)[..., None] + (0.06 * glare + 0.1 * refl)[..., None]
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.a[:] = 1.0
    cv.m[:] = 1.0
    cv.alb[:] = alb
    nrm = np.zeros((h, w, 3), np.float32)
    nrm[..., 2] = 1.0
    cv.nrm[:] = nrm
    cv.gl[:] = 0.8
    cv.t[:] = (0.06 * cloud).astype(np.float32)
    return alb


def sources(rng, gw, gh):
    """Where the solution entered: points along one or two hairline cracks (it wells up from the
    crack and each point grows its own plume) plus scattered interior inclusions. Returns seed
    cells, a supply weight per seed (lognormal: some plumes get far more solution) and the
    side each plume grows toward (away from its crack)."""
    seeds, fan = [], []
    for _ in range(int(rng.integers(1, 3))):
        x, y = rng.uniform(0, gw), rng.uniform(0, gh)
        a = rng.uniform(0, 2 * math.pi)
        side = a + math.pi / 2 * (1 if rng.random() < 0.5 else -1)   # the plumes rise off one side
        for _ in range(int(rng.uniform(0.3, 0.7) * gw)):
            if not (0 <= x < gw and 0 <= y < gh):
                break
            if rng.random() < 1 / 22:
                seeds.append((int(x), int(y)))
                fan.append(side + rng.normal(0, 0.25))
            a += rng.normal(0, 0.05)
            x, y = x + math.cos(a), y + math.sin(a)
    for _ in range(int(rng.integers(3, 8))):
        seeds.append((int(rng.uniform(0.03, 0.97) * gw), int(rng.uniform(0.03, 0.97) * gh)))
        fan.append(rng.uniform(0, 2 * math.pi))
    supply = rng.lognormal(0, 0.8, len(seeds))
    return seeds, supply, np.array(fan)


def layer(cv, rng, cell, stone, haze, blur, opac, t0, span):
    """One depth of dendrites: grown, drawn by precipitation order, blurred and veiled by the
    stone above it (deeper = softer, so grown on a coarser lattice of `cell` px); painted with its
    own time function."""
    gw, gh = 1024 // cell, 600 // cell
    seeds, supply, fan = sources(rng, gw, gh)
    stick = rng.uniform(0.6, 1.0)
    n = int(rng.uniform(0.09, 0.14) * gw * gh)
    parent, pts = grow(rng, gw, gh, seeds, n, stick, walkers=3000, near_frac=1.0, r_near=(6, 20), supply=supply, fan=fan,
                       max_iter=60000)
    n_seed = int(sum(1 for p in parent if p < 0))
    tmap, near = precipitate_map(cv.w, cv.h, parent, pts, n_seed, cell * SS, width=(0.35, 0.28), jitter=0.3)
    has = np.isfinite(tmap)
    cov = Image.fromarray((has * 255).astype(np.uint8))
    if blur > 0:
        cov = cov.filter(ImageFilter.GaussianBlur(blur * SS))
    cov = np.asarray(cov, np.float32) / 255.0
    if blur > 0:
        cov = np.clip(cov * 1.6, 0, 1)
    mottle = noise(rng, cv.w, cv.h, 5 * SS, 2)

    def tfun(X, Y):
        xi, yi = X.astype(np.int32), Y.astype(np.int32)
        return t0 + span * np.clip(near[yi, xi], 0, 1)

    def shade(X, Y):
        xi, yi = X.astype(np.int32), Y.astype(np.int32)
        alb = mix(OX_D, OX_L, np.clip(mottle[yi, xi] * 0.9 + 0.35 * (1 - cov[yi, xi]), 0, 1))   # thin twigs browner
        alb = mix(alb, stone[yi, xi] * 0.8, haze)
        rgb = alb * (0.75 + 0.25 * max(0.0, float(L[2])))
        return np.clip(rgb, 0, 1), cov[yi, xi] * opac, alb, np.array([0.0, 0.0, 1.0]), 0.05

    cv.paint(0, 0, cv.w, cv.h, np.isfinite(near).astype(np.float32), shade, t=tfun, shift=1.0)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    stone = chalcedony(cv)
    cv.base()
    for i, (haze, blur, opac, cell) in enumerate(DEPTHS):
        layer(cv, rng, cell, stone, haze, blur, opac, 0.06, 0.9)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.06, 0.85)
    return cv.finish()
