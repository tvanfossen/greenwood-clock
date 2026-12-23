"""Turquoise look-dev: a polished slab of spiderweb turquoise: robin's-egg-blue nodules set in a
dark limonite / chert host whose thin, wandering veins net the whole stone (the "web").

Growth: turquoise precipitates as nodules inside the fractured host: nuclei appear at a constant
rate wherever the host is still open and grow at one speed until their fronts meet (JMAK,
geology.poisson_nuclei / first_free / impinge, on a plane warped by smooth noise so the fronts are
wavy rather than straight). Where two nodules meet they never quite fuse: the host stays between
them as a thin vein (the web), wider where the fronts arrived late and the gap never closed. The
host is there from frame 0; the nodules grow into it. Light: per-render key light L: low, chalky
nodule relief (polished cabochon slab, barely domed) and a broad polish glare.
"""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise
from fieldkit import blur
from geology import first_free, poisson_nuclei
from malachite import background, field_paint, host_rock, smooth_up

# turquoise really runs sky blue (copper) to blue-green and lime / apple green (iron-rich, e.g.
# Carico Lake): the bursts stay on that copper -> iron axis, never Persian blue or purple
TURNS = [0, 35, 75]   # sky blue -> blue-green -> iron lime green
LAST_GBUFFER = None


def nodules(rng, w, h):
    """JMAK nodules on the half-res grid: (x, y, t) kept only where the host is still open."""
    span = 0.8 * math.hypot(w, h) / 6.0
    nuc = poisson_nuclei(rng, rng.uniform(170, 240) / span, span, w * 1.1, h * 1.1)
    kept = []
    for x, y, t in nuc:
        x, y = x - 0.05 * w, y - 0.05 * h
        if first_free(kept, 1.0, x, y, t):
            kept.append((x, y, t))
    return kept


def impinge2(X, Y, nuclei):
    """JMAK arrival (unit speed) with the owner and the SECOND-earliest arrival: second - best is
    about twice the distance to the seam where two nodules meet."""
    best = np.full(X.shape, np.inf, np.float32)
    second = np.full(X.shape, np.inf, np.float32)
    owner = np.full(X.shape, -1, np.int32)
    for i, (x, y, t) in enumerate(nuclei):
        a = t + np.hypot(X - x, Y - y)
        m = a < best
        second = np.where(m, best, np.minimum(second, a))
        best = np.where(m, a, best)
        owner[m] = i
    return best, second, owner


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    # host: dark brown-black limonite / chert with rusty and golden patches
    rock, ralb, rnrm = host_rock(rng, cv, X, Y, "120c08", "5a3c1e", scale=10, relief=0.6)
    gold = np.clip((noise(rng, w, h, 30 * SS, 3) - 0.7) * 5, 0, 1)
    rock = mix(rock, rock * np.array([1.6, 1.3, 0.8], np.float32), gold * 0.6)
    background(cv, rock, ralb, rnrm, 0.2)

    # nodule growth on a half-res, noise-warped plane (wavy fronts, wandering web)
    warp_a = noise(rng, w, h, 120 * SS, 3) - 0.5
    warp_b = noise(rng, w, h, 120 * SS, 3) - 0.5
    wig = noise(rng, w, h, 14 * SS, 2) - 0.5
    Xw = X + 46 * SS * warp_a + 9 * SS * wig
    Yw = Y + 46 * SS * warp_b - 9 * SS * wig
    kept = nodules(rng, w, h)
    bh, sh, oh = impinge2(Xw[::2, ::2], Yw[::2, ::2], kept)
    best = smooth_up(bh, w, h)
    gapw = smooth_up(np.minimum(sh - bh, 400.0 * SS), w, h)   # ~2x distance to the nearest seam
    owner = np.repeat(np.repeat(oh, 2, 0), 2, 1)[:h, :w]
    n = len(kept)
    kt = np.array([k[2] for k in kept], np.float32)
    dist = np.maximum(best - kt[owner], 0)
    reach = np.zeros(n, np.float32)
    np.maximum.at(reach, owner.ravel(), dist.ravel())
    rel = dist / (reach[owner] + 1.0)

    # the web: where nodules met. Thin (about 1-3.5 screen px), wandering, wider where the fronts
    # closed late; pockets that never closed stay host rock
    p80, p97, p99 = np.percentile(best, [80, 97, 99.5])
    late = np.clip((best - p80) / (p99 - p80), 0, 1)
    width = (2.0 + 5.0 * noise(rng, w, h, 60 * SS, 2)) * (1 + 2.5 * late)
    web = np.clip((width - gapw) / 2.0 + 0.5, 0, 1)
    gap = np.clip((best - p97) / (4 * SS), 0, 1)
    cover = np.clip(1 - np.maximum(web, gap), 0, 1)

    # nodule colour: robin's-egg blue, each nodule its own shade, mottled, chalky
    tone = rng.random(n).astype(np.float32)[owner]
    mott = noise(rng, w, h, 60 * SS, 3)
    fine = noise(rng, w, h, 6 * SS, 2)
    alb = mix(hexc("3e9fae"), hexc("6fb9b4"), np.clip(0.5 * tone + 0.8 * (mott - 0.5) + 0.25, 0, 1))
    alb = mix(alb, hexc("a3d0cc"), np.clip((fine - 0.6) * 2.5, 0, 1) * 0.35)    # chalky specks
    alb = mix(alb, hexc("2c7f8a"), np.clip((0.4 - mott) * 2, 0, 1) * 0.4)       # deeper clouds
    # the nodule edge takes a little of the host's iron: a faint greenish-brown halo
    halo = np.clip((rel - 0.75) / 0.25, 0, 1) * 0.25
    alb = mix(alb, hexc("4f8a70"), halo)
    # low relief: each nodule barely domed (polished), so light falls gently across it
    hgt = np.sqrt(np.clip(1 - rel ** 2, 0, 1)) * 5 * SS + 1.5 * SS * mott   # smooth polish, no grain
    gy, gx = np.gradient(blur(hgt, 2))
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L.astype(np.float32), 0, 1)
    hv = half_vector().astype(np.float32)
    sheen = np.clip(nrm @ hv, 0, 1) ** 30
    gxp, gyp = (0.5 + 0.45 * L[0]) * w, (0.5 + 0.45 * L[1]) * h
    glare = np.exp(-(((X - gxp) / (0.5 * w)) ** 2 + ((Y - gyp) / (0.45 * h)) ** 2)) * (1 - L[2])
    col = alb * (0.5 + 0.55 * lam)[..., None] + (0.12 * sheen + 0.06 * glare)[..., None]

    tt = np.clip((best - best.min()) / (p97 - best.min() + 1e-6), 0, 1) * 0.95
    field_paint(cv, np.clip(col, 0, 1), tt, alpha=cover, alb=alb, nrm=nrm, gloss=0.35)
    LAST_GBUFFER = cv.gbuffer()
    return cv.finish()
