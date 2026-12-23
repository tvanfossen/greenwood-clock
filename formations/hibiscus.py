"""Hibiscus look-dev: large tropical hibiscus blooms over glossy toothed leaves, night garden.

Petals: five broad obovate petals, contorted (each overlapping the next), whose margins ruffle by
edge growth (Liang & Mahadevan 2011, PNAS 108:5516; hibkit.ruffle): per seed, the excess edge
strain and its decay length are drawn, so the ruffle amplitude and wavelength differ. A dark eye at
the base with feathered rays, fine radiating veins, the long staminal column with yellow anthers
and five stigma pads. The pigmented base carries the diffraction-grating sheen of Vignolini et al.
(2015, New Phytol 205:97), lit-side and angle dependent. The bloom opens petal by petal, each from
its base, then the column extends.
"""

import math

import numpy as np

import flora
import hibkit
from art import SS, Canvas, hexc

TURNS = [0, 18, -30]   # red -> cerise / deep pink -> orange: all common H. rosa-sinensis colours
                       # (YIQ turns; the old +40 landed on neon magenta)
LAST_GBUFFER = None

REDS = [  # (petal, edge, vein, eye): scarlet, crimson, red-orange
    (hexc("cc1228"), hexc("e8304a"), hexc("9c0a20"), hexc("4a0410")),
    (hexc("b00c2a"), hexc("d42644"), hexc("80061c"), hexc("3a020c")),
    (hexc("d8281e"), hexc("ee4c34"), hexc("a8141a"), hexc("520812")),
]


def place_blooms(rng, w, h):
    """Random sequential packing: a few large blooms, well apart so the foliage reads between them,
    their centres inside the frame."""
    out = []
    want = int(rng.integers(4, 6))
    for _ in range(4000):
        if len(out) >= want:
            break
        r = rng.uniform(0.21, 0.28) * h
        x, y = rng.uniform(0.1, 0.9) * w, rng.uniform(0.12, 0.88) * h
        if all(math.hypot(x - a, y - b) > 1.15 * (r + c) for a, b, c in out):
            out.append((x, y, r))
    return out


def place_buds(rng, w, h, blooms, k):
    """Buds that have not opened yet, in the gaps between the blooms."""
    out = []
    for _ in range(600):
        if len(out) >= k:
            break
        x, y = rng.uniform(0.05, 0.95) * w, rng.uniform(0.06, 0.94) * h
        if all(math.hypot(x - a, y - b) > c * 1.05 for a, b, c in blooms) and \
                all(math.hypot(x - a, y - b) > 0.12 * h for a, b in out):
            out.append((x, y))
    return out


def bloom(cv, rng, x, y, R, t0, pal, eps0, ell_f):
    p = dict(zip(("petal", "edge", "vein", "eye"), pal))
    # first the closed bud seen from above: five calyx lobes over the furled, twisted petals,
    # the epicalyx bracts round it; the opening petals cover it from the centre out
    flora.closed_bud(cv, rng, x, y, 0.26 * R, hexc("4a7a30"), t0 - 0.15, 0.07, n=5, twist=0.15,
                     peek=p["petal"] * 0.9, open_=0.25, tips=0.25, bracts=(int(rng.integers(6, 9)), 0.45))
    phi0 = rng.uniform(0, 2 * math.pi)
    spin = rng.choice([-1, 1])
    # the petal painted last (on top) opens first: where petals overlap, the covered one never
    # shows, so the kit's 4-deep under-stack keeps bud and leaf (else they fall off: black holes)
    for k in range(5):
        a = phi0 + spin * k * 2 * math.pi / 5 + rng.normal(0, 0.06)
        ln = R * rng.uniform(0.92, 1.05)
        bx, by = x + math.cos(a) * 0.05 * R, y + math.sin(a) * 0.05 * R
        hibkit.petal(cv, rng, bx, by, a, ln, R * rng.uniform(0.54, 0.62), t0 + 0.022 * (4 - k), 0.15, p,
                     eps0, ell_f * ln, eye=rng.uniform(0.2, 0.27), irid=0.9, cup=0.16,
                     shadow=(0.06 * R, 0.45))
    ang = rng.uniform(0, 2 * math.pi)
    hibkit.column(cv, rng, x, y, ang, R * rng.uniform(0.85, 1.1), R * 0.032, t0 + 0.13, 0.12,
                  hexc("c8203c"), hexc("f2c02a"), hexc("8e0a26"))


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    flora.backdrop(cv, rng, hexc("050c08"), hexc("13221a"), hexc("27452a"))
    eps0 = rng.uniform(0.08, 0.2)           # excess edge strain (Liang & Mahadevan)
    ell_f = rng.uniform(0.06, 0.11)          # its decay length, as a fraction of the petal
    fill = flora.fill_points(rng, cv.w, cv.h, 190 * SS)
    for i, (x, y) in enumerate(fill):   # later-painted (in front) leaves come first: covered ones never show
        ln = rng.uniform(150, 230) * SS
        hibkit.leaf(cv, rng, x, y, rng.uniform(0, 2 * math.pi), ln, ln * rng.uniform(0.3, 0.38),
                    0.02 + 0.22 * (1 - i / len(fill)), 0.14, hexc("1c4419") * rng.uniform(0.85, 1.2), serrate=1.0, gloss=0.45)
    blooms = place_blooms(rng, cv.w, cv.h)
    pal = REDS[int(rng.integers(len(REDS)))]                     # one shrub, one colour
    for x, y in place_buds(rng, cv.w, cv.h, blooms, int(rng.integers(2, 5))):   # buds still closed
        ln = rng.uniform(70, 100) * SS
        hibkit.bud(cv, rng, x, y, rng.uniform(0, 2 * math.pi), ln, ln * 0.3, rng.uniform(0.16, 0.3), 0.1,
                   pal[0], hexc("4d7a36"))
    for i, (x, y, r) in enumerate(blooms):
        t0 = 0.34 + 0.36 * i / max(1, len(blooms) - 1) + rng.normal(0, 0.02)
        bloom(cv, rng, x, y, r, float(np.clip(t0, 0.32, 0.72)), pal, eps0, ell_f)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.15, 0.85)
    return cv.finish()
