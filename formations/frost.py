"""Frost look-dev: frost ferns spreading over a dark night window pane.

Growth model: noise-reduced diffusion-limited aggregation on a hexagonal lattice (Witten & Sander
1981 DLA; Nittmann & Stanley 1986 noise reduction, frostkit.grow): ice's six-fold anisotropy and
the averaged-out walk noise make each frond a strong straight stem with dense, regular side
branches at 60 degrees. Fronds nucleate on the pane's edges and along scratches; each nucleation
group grows on its own crystal orientation (a rotated lattice), so fronds cross and overlap. A
cell's joining order is its reveal time; branches are drawn cell to parent, thicker toward the
stem (by how much grew beyond them). Light (art.L, new every render) lights the ridges' edges."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import art
from art import SS, Canvas, hexc, mix, noise
from fieldkit import blur
from frostkit import HexPane, grow

TURNS = [0, 150, -70]   # icy blue -> warm sunrise gold -> lilac
LAST_GBUFFER = None
CELL = 3 * SS            # lattice spacing (canvas px)


def group_seeds(rng, pane, w, h):
    """One nucleation group: a few points on one pane edge, or a short scratch mid-pane."""
    pts = []
    if rng.random() < 0.7:
        e = int(rng.integers(0, 4))
        for _ in range(int(rng.integers(2, 4))):
            f = rng.uniform(0.05, 0.95)
            pts.append([(f * w, h - 2), (2, f * h), (w - 2, f * h), (f * w, 2)][e])
    else:
        x0, y0 = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
        a, ln = rng.uniform(0, math.pi), rng.uniform(40, 120) * SS
        for k in range(0, int(ln), 3 * CELL):
            pts.append((x0 + k * math.cos(a), y0 + k * math.sin(a)))
    return [pane.to_qr(x, y) for x, y in pts]


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    lx, ly = art.L[0], art.L[1]
    lxy = math.hypot(lx, ly) or 1.0
    # the dark pane, a little brighter on the light's side
    n = noise(rng, w, h, 160 * SS)
    side = ((X / w - 0.5) * lx + (Y / h - 0.5) * ly) / lxy
    night = mix(hexc("02040a"), hexc("13254a"), np.clip(0.35 + 0.45 * n + 0.35 * side, 0, 1))
    cv.rgb[:] = night
    cv.a[:] = 1.0
    cv.m[:] = 0.0
    cv.t[:] = 0.0
    cv.alb[:] = night
    cv.nrm[:] = (0.0, 0.0, 1.0)
    cv.gl[:] = 0.6
    cv.base()

    segs_all = []
    groups = int(rng.integers(3, 5))
    for g in range(groups):
        pane = HexPane(w, h, CELL, rng.uniform(0, math.pi / 3))
        nvalid = int(pane.valid.sum())
        cells, parent = grow(rng, pane, group_seeds(rng, pane, w, h), int(nvalid * rng.uniform(0.05, 0.08)),
                             m=int(rng.integers(10, 18)))
        npts = len(cells)
        size = np.ones(npts)
        for i in range(npts - 1, -1, -1):   # subtree sizes: children always come after parents
            if parent[i] >= 0:
                size[parent[i]] += size[i]
        px, py = pane.cell_xy(cells[:, 0], cells[:, 1])
        P = np.stack([px, py], 1) + rng.uniform(-0.12, 0.12, (npts, 2)) * CELL
        order = (g * 0.12 + np.arange(npts) / max(1, npts - 1)) / (1 + 0.12 * (groups - 1))
        for i in range(npts):
            if parent[i] >= 0:
                segs_all.append((P[parent[i]], P[i], size[i], order[i]))

    lum = Image.new("L", (w, h), 0)
    dl = ImageDraw.Draw(lum)
    tim = Image.new("I", (w, h), 1_000_000)
    dt = ImageDraw.Draw(tim)
    segs = []
    for (x0, y0), (x1, y1), sz, t in segs_all:
        wd = min(6.0 * SS, 0.7 * SS * sz ** 0.36)
        segs.append((x0, y0, x1, y1, wd, 1.0, t))
    for x0, y0, x1, y1, wd, br, t in sorted(segs, key=lambda s: -s[6]):
        dt.line([(x0, y0), (x1, y1)], fill=int(t * 900_000), width=max(1, int(wd + 2 * SS)))
    for x0, y0, x1, y1, wd, br, t in sorted(segs, key=lambda s: s[4]):
        dl.line([(x0, y0), (x1, y1)], fill=int(255 * br), width=max(1, int(round(wd))))
    core = np.asarray(lum, np.float32) / 255.0
    tarr = np.asarray(tim, np.float32) / 900_000.0
    # ice relief: thickness from the drawn fronds, so ridges catch the light on one flank
    ht = blur(core, 2 * SS) * 4 * SS
    gy, gx = np.gradient(ht)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    Lv = np.asarray(art.L, np.float32)
    lit_e = np.clip(nrm @ Lv, 0, 1)
    hv = Lv + np.array([0, 0, 1.0], np.float32)
    hv /= np.linalg.norm(hv)
    glint = np.clip(nrm @ hv, 0, 1) ** 40
    soft = blur(core, 3 * SS)
    wide = blur(core, 14 * SS)
    haze = np.clip(wide * 1.6, 0, 1) * (0.5 + 0.5 * noise(rng, w, h, 8 * SS, 3))
    sheen = np.clip(0.75 + 0.35 * side, 0.5, 1.1)[..., None]
    ice, blue = hexc("e8f2ff"), hexc("7fb4e6")
    alb = mix(night, blue * 0.55, np.clip(haze * 0.45, 0, 1))
    alb = mix(alb, blue * 0.8, np.clip(soft * 0.7, 0, 1))
    alb = mix(alb, ice, np.clip(core * 0.72, 0, 1))                    # translucent: the pane shows through
    col = alb * (0.55 + 0.6 * lit_e[..., None]) * sheen + (0.55 * glint * core)[..., None]
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.alb[:] = alb
    cv.nrm[:] = nrm
    cv.gl[:] = 0.15 + 0.6 * np.clip(soft * 1.5, 0, 1)
    weight = np.clip(core + soft * 0.8 + haze * 0.6, 0, 1)
    cv.m[:] = weight
    on = tarr < 1.0
    cv.tc[:] = np.where(on, tarr * 0.97, np.inf)   # glow and haze wait for the nearest frost
    cv.t[:] = np.where(on, tarr * 0.97, cv.t)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.3, 0.6)
    return cv.finish()
