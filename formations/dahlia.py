"""Dahlia look-dev: a dahlia seen from above filling the frame, with neighbouring blooms and buds.

Placement: Douady & Couder (1992) iterative primordia (bloom.douady_couder), so the petals' golden
divergence and spiral rows emerge; Vogel (1979) r = c sqrt(n) sets where each petal's tip sits.
Reveal = the plant's development, every organ growing out of its own base (art.organ): the
foliage unfolds from the petioles, then the closed bud swells (green involucral bracts, bloom.bud),
its apex colours, and the bloom opens OUTWARD from that tight centre: each petal unfurls from its
base to its tip, ring after ring toward the rim, over the head's shadowed under-whorls (the bud's
skirt), so there is never a hole in the flower. The inner petals lie on top (as seen from above)
and open first, so a covered petal never has to show through a later one.
Per render: form (pompon: short cupped spoons; decorative: long, gently cupped, pointed), palette,
petal count, G (the spiral rows), neighbours, buds, leaves, light (art.L).
"""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix
from bloom import bud, douady_couder, memo, petal_outline, petal_shader, petal_shadow, velvet
from leaf import paint_leaf

TURNS = [0, -24, 20]   # magenta -> red ('Bishop of Llandaff') -> purple ('Thomas Edison'); coral ->
                       # orange / rose; burgundy -> deep red / plum; sunset -> yellow-orange / scarlet
LAST_GBUFFER = None

PALETTES = [   # (base, tip, rim): only colours whose two turns are real dahlia colours too
    ("8e0f55", "f06ab5", "ffd0ea"),   # magenta
    ("c9341f", "ff9c6e", "ffe0cc"),   # coral
    ("4a0716", "a3203c", "e46a7f"),   # burgundy
    ("d9480f", "ffd43b", "fff3bf"),   # sunset bicolour
]
GREENS = (hexc("1c3a16"), hexc("5d8a3a"), hexc("8fae62"))   # bracts: dark, light, vein


def bloom_head(cv, rng, cx, cy, R, n, pompon, pal, depth, t0, t1):
    """One head: bud (t0 .. ~t0+0.25 of the span), then the petals open from the centre outward."""
    th, div, G = douady_couder(rng, n, g_end=rng.uniform(0.03, 0.08))
    base, tip, rim = (hexc(c) for c in pal)
    c = R / math.sqrt(n)
    span = t1 - t0
    t_bud, t_open = t0 + 0.12 * span, t0 + 0.3 * span
    pspan = 0.11 * span                      # one petal, base to tip
    t_last = t1 - pspan
    q_min = math.sqrt(1 / n)

    def ts_of(q):                            # when the petal whose tip sits at q = r/R starts to unfurl
        return t_open + (t_last - t_open) * ((q - q_min) / (1 - q_min)) ** 1.15

    # the under-whorls show at radius r only as the petal front gets there (the petals whose tips
    # sit at r are nearly grown), so they fill the gaps between petals and never lead as a disc
    skirt_t = lambda r: (ts_of(np.clip(r / R, q_min, 1)) + 0.6 * pspan).astype(np.float32)
    bud(cv, rng, cx, cy, 0.3 * R, t0, t_bud - t0 + 0.1 * span, GREENS, depth=depth,
        rings=((1.0, 11), (0.7, 8), (0.45, 5)),
        skirt=(0.86 * R, base * 0.45, skirt_t), peek=(mix(base, tip, 0.3), t_open - 0.04 * span))
    for k in range(n):                       # outer (oldest) painted first, the inner ones lie over them
        q = math.sqrt((n - k) / n)
        a = th[k] + rng.normal(0, 0.02)
        r_tip = c * math.sqrt(n - k)
        if pompon:
            L = R * (0.16 + 0.22 * q) * rng.uniform(0.92, 1.08)
            Wd = L * rng.uniform(0.95, 1.15)
            shape = dict(tip=0.35, base_w=0.55)
            cup = -0.9
        else:
            L = R * (0.22 + 0.55 * q) * rng.uniform(0.9, 1.08)
            Wd = L * rng.uniform(0.38, 0.5)
            shape = dict(tip=0.75, base_w=0.3)
            cup = -0.5
        r_base = max(0.0, r_tip - L)
        bx, by = cx + r_base * math.cos(a), cy + r_base * math.sin(a)
        ex, ey = bx + L * math.cos(a), by + L * math.sin(a)
        pts = petal_outline(bx, by, a, L, Wd, **shape)
        dark = 0.55 + 0.45 * q                  # the inner petals sit deeper in shadow of the outer
        col_b = mix(base, tip, 0.25 * (1 - q))
        jit = rng.uniform(0.9, 1.08)                  # no two petals quite alike
        sh = petal_shader(bx, by, a, L, Wd, np.clip(col_b * jit, 0, 1), np.clip(tip * jit, 0, 1), cup=cup,
                          vein_k=34, gloss=0.1, glow=0.5, depth=depth * dark, tint=rim, ao=0.6)
        tf = memo(art.organ(bx, by, ex, ey, ts_of(q), pspan, width=0.5 * Wd))
        petal_shadow(cv, pts, tf, dist=0.06 * L / SS + 2, soft=0.04 * L / SS + 1.5, alpha=0.45)
        cv.poly(pts, sh, t=tf)


def closed_bud(cv, rng, cx, cy, r, pal, depth, t0, t1):
    """A neighbouring bud that has not opened yet: bracts, the petal colour just showing."""
    base, tip, _ = (hexc(c) for c in pal)
    bud(cv, rng, cx, cy, r, t0, 0.6 * (t1 - t0), GREENS, depth=depth, rings=((1.0, 9), (0.66, 6), (0.4, 4)),
        peek=(mix(base, tip, 0.4), t0 + 0.75 * (t1 - t0)))


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    velvet(cv, rng, "06050a", "1d1626")
    cv.base()
    pal = PALETTES[int(rng.integers(len(PALETTES)))]
    pompon = rng.random() < 0.5
    greens = (hexc("0f2412"), hexc("2f5a26"), hexc("6c8f4a"))
    for _ in range(int(rng.integers(6, 9))):     # the foliage unfolds first (petiole -> tip)
        bx, by = w * rng.uniform(-0.05, 1.05), h * rng.choice([rng.uniform(-0.1, 0.15), rng.uniform(0.85, 1.1)])
        ang = math.atan2(h / 2 - by, w / 2 - bx) + rng.normal(0, 0.5) + math.pi
        paint_leaf(cv, rng, bx, by, ang, rng.uniform(0.35, 0.55) * h, rng.uniform(0.22, 0.32) * h,
                   rng.uniform(0, 0.06), rng.uniform(0.15, 0.22), 0.7, greens, coarse=2.2, shift=0.0, growth="organ")
    # neighbours: partly off the frame, a shade dimmer; one or two still closed buds
    spots = [(rng.uniform(-0.06, 0.1), rng.uniform(0.15, 0.85)), (rng.uniform(0.9, 1.06), rng.uniform(0.15, 0.85)),
             (rng.uniform(0.15, 0.35), rng.choice([rng.uniform(-0.1, 0.05), rng.uniform(0.95, 1.1)])),
             (rng.uniform(0.65, 0.85), rng.choice([rng.uniform(-0.1, 0.05), rng.uniform(0.95, 1.1)]))]
    n_buds = int(rng.integers(1, 3))
    for i, (fx, fy) in enumerate(spots):
        if i >= len(spots) - n_buds:
            closed_bud(cv, rng, w * fx, h * fy, h * rng.uniform(0.07, 0.1), pal, 0.75, 0.08, 0.6)
            continue
        Rn = h * rng.uniform(0.22, 0.32)
        bloom_head(cv, rng, w * fx, h * fy, Rn, int(rng.integers(45, 70)), pompon, pal, 0.68, 0.05, 0.8)
    R = h * rng.uniform(0.5, 0.6)
    bloom_head(cv, rng, w * rng.uniform(0.42, 0.58), h * rng.uniform(0.44, 0.56), R,
               int(rng.integers(100, 140)), pompon, pal, 1.0, 0.1, 0.98)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.25, 0.7)
    return cv.finish()
