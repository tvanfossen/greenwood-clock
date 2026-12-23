"""Agate look-dev: a polished slice of a banded nodule filling the frame. The host lava and the
empty gas cavity are there first; a rough rind lines the cavity wall, then translucent
chalcedony bands (fortification pattern) grow inward layer by layer, closing on a druzy quartz
heart.

Growth model: Liesegang banding (Jablczynski 1923 spacing law, geology.liesegang): band n sits at
depth x_n from the rind with x_(n+1) = x_n (1 + p), p drawn per render; bands precipitate one
after another from the wall inward, so the reveal follows that rhythm. Light: the per-render key
light art.L sets the polished sheen's place, the cavity's shaded wall, the rind's lit side and the
quartz points' facets."""

import math

import numpy as np

from art import L, SS, Canvas, half_vector, hexc, mix, noise
from fieldkit import cells
from geology import liesegang
from malachite import background, field_paint, host_rock

# carnelian / sard is the base; chalcedony really also comes grey-blue (blue lace / Holley blue)
# and lavender-purple (e.g. Turkish purple chalcedony)
TURNS = [0, 165, 100]   # carnelian -> blue chalcedony -> lavender chalcedony

# (colour, weight, opacity): translucent amber-red and grey bands, milky ones rarer and never white
PALETTES = [
    [("cfc3b6", 1, 0.9), ("b4582c", 3, 0.45), ("8a3418", 3, 0.35), ("d39a68", 2, 0.7),
     ("9c8c80", 2, 0.3), ("c46e3a", 3, 0.55), ("5e2a16", 1, 0.4)],
    [("d0c6b8", 1, 0.9), ("a86434", 3, 0.5), ("7a3c1c", 3, 0.35), ("c99a6a", 2, 0.75),
     ("8f8478", 2, 0.3), ("b8763e", 3, 0.55), ("53301c", 1, 0.45)],
]


def band_field(cv, cx, cy, rx, ry, rng, X, Y):
    """q: 1 at the rind falling to 0 at the heart, through warped, angular (fortification) rings."""
    big = noise(rng, cv.w, cv.h, 220 * SS)
    mid = noise(rng, cv.w, cv.h, 60 * SS)
    rot = rng.uniform(0, math.pi)
    u = ((X - cx) * math.cos(rot) + (Y - cy) * math.sin(rot)) / rx
    v = (-(X - cx) * math.sin(rot) + (Y - cy) * math.cos(rot)) / ry
    ell = np.sqrt(u * u + v * v)
    p = 1.35
    ang = (np.abs(u) ** p + np.abs(v) ** p) ** (1 / p) * 0.82   # pointier: the fortification look
    q = 0.55 * ell + 0.45 * ang
    return q + 0.10 * (big - 0.5) + 0.025 * (mid - 0.5)


def bands(rng, palette, q_heart):
    """Band edges (descending q) by the spacing law, measured inward from the rind, with a colour
    and an opacity each; p and the band count are drawn per render."""
    depth = 0.965 - q_heart
    p = rng.uniform(0.05, 0.2)
    n = int(rng.integers(18, 40))
    xs = liesegang(depth * (1 + p) ** (-n), p, depth, jitter=0.25, rng=rng)
    xs = [0.0] + [x for x in xs if x > 0.002]
    wts = np.array([c[1] for c in palette], float)
    wts /= wts.sum()
    edges, cols, ops, last = [], [], [], -1
    for x in xs:
        k = int(rng.choice(len(palette), p=wts))
        if k == last:
            k = (k + 1) % len(palette)
        last = k
        edges.append(0.965 - x)
        cols.append(hexc(palette[k][0]))
        ops.append(palette[k][2] * rng.uniform(0.85, 1.1))
    return np.array(edges, np.float32), np.array(cols, np.float32), np.clip(ops, 0.2, 1).astype(np.float32)


def chalcedony(rng, cv, q, q_heart, palette, X, Y, cx, cy, rx):
    """The banded fill: colour per band, translucent bands deep (light goes in and is lost),
    milky ones bright but never white, fine growth lines, a polish sheen from L. Returns
    (colour, albedo, band index, position within the band, band count)."""
    edges, cols, ops = bands(rng, palette, q_heart)
    idx = np.clip(np.searchsorted(-edges, -q, side="left") - 1, 0, len(edges) - 1)
    top = edges[idx]
    bot = np.append(edges[1:], q_heart)[idx]
    within = np.clip((top - q) / np.maximum(top - bot, 1e-4), 0, 1)
    nxt = np.minimum(idx + 1, len(edges) - 1)
    ease = np.clip((within - 0.75) / 0.25, 0, 1)
    ease = ease * ease * (3 - 2 * ease)                                # soft, continuous band edges
    c = mix(cols[idx], cols[nxt], ease)
    op = ops[idx] * (1 - ease) + ops[nxt] * ease
    # translucency: a clear band shows the dark depth of the stone tinted by its own colour
    depthc = np.clip(c, 0, 1) ** 1.6 * 0.85                              # deeper, more saturated
    alb = mix(depthc, c, op)
    silk = noise(rng, cv.w, cv.h, 25 * SS, 2)
    fine = noise(rng, cv.w, cv.h, 6 * SS, 2)
    micro = 1 + 0.03 * np.sin(q * 700.0 + 5 * silk)                   # growth lines (~3-4 px apart)
    cloud = 1 + (0.22 * (1 - op)) * (silk - 0.5)                       # clouding in the clear bands
    alb = alb * (micro * cloud * (0.95 + 0.08 * fine))[..., None]
    # light through the slice: translucent bands glow on the side away from the light
    through = np.clip(-((X - cx) * L[0] + (Y - cy) * L[1]) / (0.8 * rx), -1, 1)
    glowc = depthc * (0.35 * (1 - op) * (0.6 + 0.4 * through))[..., None]
    hv = half_vector()
    sx, sy = cv.w * (0.5 + 0.45 * hv[0] / max(hv[2], 0.3)), cv.h * (0.5 + 0.45 * hv[1] / max(hv[2], 0.3))
    sheen = np.exp(-(((X - sx) / (cv.w * 0.33)) ** 2 + ((Y - sy) / (cv.h * 0.3)) ** 2))
    col = alb * (0.92 + 0.08 * L[2]) + glowc + 0.07 * sheen[..., None]
    return col, alb, idx, within, len(edges)


def druzy(rng, cv, q, q_heart, X, Y):
    """Quartz points lining what is left of the cavity: each cell a six-sided pyramid, its facets
    lit from L, the interstices dark. Returns colour (whole canvas; used inside the heart only)."""
    ox, oy, d1, d2 = cells(rng, X, Y, 13 * SS)
    a = np.arctan2(Y - oy, X - ox)
    rot = (np.sin(ox * 0.013 + oy * 0.029) * 43758.5) % (math.pi / 3)   # a turn per point
    sector = np.floor((a - rot) / (math.pi / 3)) + 0.5
    fa = rot + sector * math.pi / 3
    tilt = 0.6 * np.clip(d1 / (7 * SS), 0.2, 1)
    nx, ny, nz = np.cos(fa) * tilt, np.sin(fa) * tilt, np.ones_like(fa)
    nl = np.sqrt(nx * nx + ny * ny + nz * nz)
    lam = np.clip((nx * L[0] + ny * L[1] + nz * L[2]) / nl, 0, 1)
    hv = half_vector()
    sp = np.clip((nx * hv[0] + ny * hv[1] + nz * hv[2]) / nl, 0, 1) ** 40
    gap = np.clip((d2 - d1) / (3 * SS), 0, 1)                            # dark between points
    deep = np.clip(q / q_heart, 0, 1)                                    # deeper toward the middle
    base = mix(hexc("a9adb6"), hexc("6c7284"), 0.3 + 0.4 * (1 - deep))
    col = base * (0.22 + 0.7 * lam)[..., None] + (0.45 * sp)[..., None]
    return np.clip(col * (0.35 + 0.65 * gap)[..., None], 0, 0.9)


def render(seed=1):
    cv = Canvas(seed)
    rng = cv.rng
    palette = PALETTES[seed % len(PALETTES)]
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    cx = cv.w * rng.uniform(0.44, 0.56)
    cy = cv.h * rng.uniform(0.44, 0.56)
    rx, ry = 640 * SS * rng.uniform(0.95, 1.05), 395 * SS * rng.uniform(0.95, 1.05)
    q = band_field(cv, cx, cy, rx, ry, rng, X, Y)
    q_heart = rng.uniform(0.16, 0.24)

    # backdrop, from frame 0: dark host lava outside, the empty gas cavity inside, its far wall in
    # shadow on the light's side and catching light on the other (a hollow is lit from inside out)
    rock, ralb, rnrm = host_rock(rng, cv, X, Y, "16120f", "4a4038", scale=16)
    r = np.maximum(np.hypot(X - cx, Y - cy), 1)
    facing = ((X - cx) * L[0] + (Y - cy) * L[1]) / r
    inside = np.clip((1.02 - q) / 0.02, 0, 1)
    wall = np.clip(q / 1.02, 0, 1) ** 2
    cavity = ralb * (0.5 + 0.6 * wall * np.clip(-facing * 0.7 + 0.5, 0, 1))[..., None] + 0.03
    background(cv, mix(rock, cavity, inside), ralb, rnrm, 0.15)

    # the rind: a rough crust lining the wall, thickening inward first (it is host, so no burst)
    rn = noise(rng, cv.w, cv.h, 12 * SS, 3)
    rind = np.clip((q - 0.958) / 0.008, 0, 1) * np.clip((1.025 - q) / 0.006, 0, 1)
    rindc = mix(hexc("2a251c"), hexc("5c5040"), np.clip(rn + 0.35 * facing, 0, 1))
    t_rind = np.clip((1.025 - q) / 0.067, 0, 1) * 0.08
    field_paint(cv, rindc, t_rind, alpha=rind, gloss=0.1, shift=0.0)

    # chalcedony bands: band k forms at its turn, filling from its outer edge inward
    col, alb, idx, within, nb = chalcedony(rng, cv, q, q_heart, palette, X, Y, cx, cy, rx)
    band = np.clip((0.966 - q) / 0.006, 0, 1) * np.clip((q - q_heart) / 0.004, 0, 1)
    band_turn = (idx + 0.6 * within) / nb
    depth = np.clip((0.965 - q) / (0.965 - q_heart), 0, 1)
    t_band = 0.08 + 0.74 * (0.5 * band_turn + 0.5 * depth)
    field_paint(cv, np.clip(col, 0, 1), t_band, alpha=band, alb=alb, gloss=0.7)

    # druzy quartz heart: points grow from the last band inward
    ys, xs = np.nonzero(q < q_heart * 1.02)
    x0, x1 = max(0, int(xs.min()) - 4), min(cv.w, int(xs.max()) + 5)
    y0, y1 = max(0, int(ys.min()) - 4), min(cv.h, int(ys.max()) + 5)
    hq = q[y0:y1, x0:x1]
    hcol = druzy(rng, cv, hq, q_heart, X[y0:y1, x0:x1] - x0, Y[y0:y1, x0:x1] - y0)
    hmask = np.clip((q_heart - hq) / 0.004, 0, 1)
    t_heart = (0.82 + 0.17 * np.clip(1 - hq / q_heart, 0, 1)).astype(np.float32)
    cv.paint(x0, y0, x1, y1, hmask, lambda X_, Y_: (hcol, 1.0, hcol, (0.0, 0.0, 1.0), 0.8),
             t=lambda X_, Y_: t_heart, shift=0.0)   # colourless quartz: no burst
    cv.glow(5, 0.2, 0.75)
    return cv.finish()
