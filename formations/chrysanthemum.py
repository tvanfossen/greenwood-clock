"""Chrysanthemum look-dev: incurved and quill (spider-type) mums filling the frame, with neighbours and leaves.

Placement: Douady & Couder (1992) iterative primordia (bloom.douady_couder) give each ray floret's
angle - the golden divergence and the spiral rows emerge - and Vogel (1979) r = c sqrt(n) its base
on the receptacle; the oldest florets sit outermost and are the longest. Reveal = the plant's
development: the leaves unfold from their petioles, the closed bud swells (green involucral
bracts, bloom.bud) with the floret colour showing at its apex, then the head opens from the rim
inward over the bud and the head's shadowed under-whorls (the bud's skirt), each floret growing
along its own centreline from its base to its tip; the young centre closes last.
Forms (per render): incurved - broad straps that arch up and curve back in over the centre, the
paler reverse showing on the turn, building a ball; quill (spider type) - long rolled tubes,
tapering to a fine point and curving gently, around a tight cushion of young florets. Also per
render: palette (bronze, gold, magenta), floret count, G (spiral rows), twist, neighbours,
leaves, light (art.L).
"""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix
from bloom import bud, douady_couder, memo, strip_coords, velvet
from leaf import paint_leaf

TURNS = [0, -22, 20]   # bronze -> gold / red; gold -> green-yellow ('Yoko Ono') / orange;
                       # magenta -> red / purple: all real mum colours
LAST_GBUFFER = None

PALETTES = [   # (base, face, reverse)
    ("6b2a0a", "c8641c", "f0b070"),   # bronze
    ("9a6a05", "f2b81e", "fde68a"),   # gold
    ("5e0a3e", "c2287e", "f2a8d2"),   # magenta
]
M = 22   # samples along a floret's centreline
GREENS = (hexc("17321a"), hexc("4e7a3a"), hexc("86a466"))   # bud bracts: dark, light, vein


def floret(cv, rng, cx, cy, a, r_b, L, wd, form, twist, cols, depth, ts, tspan, rim_k):
    """One ray floret from its base at (angle a, radius r_b): a centreline path in projection, a
    height profile along it (the arch), shaded as a strap/tube by distance to the centreline."""
    base, face, rev = cols
    s = np.linspace(0, 1, M if form == "incurved" else 2 * M)
    if form == "incurved":
        # seen from above: the floret rises at the rim (r_b), arches over and curls in toward the
        # centre, its tip sweeping sideways with the head's twist; L = how far in it reaches
        sm = s * s * (3 - 2 * s)
        rr = r_b + 0.05 * L * np.sin(np.pi * s) - L * sm
        ph = a + twist * sm
        hh = np.sin(np.pi * (0.35 + 0.65 * s))                    # the arch's top near the rim
        width = wd * (0.75 + 0.35 * np.sin(np.pi * np.clip(s * 0.8 + 0.1, 0, 1))) * (1 - 0.6 * s ** 5)
        px, py = cx + rr * np.cos(ph), cy + rr * np.sin(ph)
    else:
        # a quill: a rolled tube that leaves the cushion, curves gently (one bend, no hook) and
        # tapers to a fine point; its tip droops a little (a lower arch)
        bend = rng.choice([-1, 1]) * rng.uniform(0.25, 0.7)
        head = a + twist * 0.4 * s + bend * s * s
        ds = L / (len(s) - 1)
        px = cx + r_b * math.cos(a) + np.concatenate([[0], np.cumsum(np.cos(head[1:]) * ds)])
        py = cy + r_b * math.sin(a) + np.concatenate([[0], np.cumsum(np.sin(head[1:]) * ds)])
        hh = 0.35 * np.sin(np.pi * 0.8 * s)
        width = wd * (0.65 + 0.55 * np.sin(np.pi * 0.5 * np.clip(s / 0.55, 0, 1))) * (1 - 0.88 * np.clip((s - 0.55) / 0.45, 0, 1) ** 1.4)
    half = 0.5 * width
    got = strip_coords(cv, px, py, half)
    if got is None:
        return
    x0, y0, x1, y1, X, Y, sb, v, mask, tang = got
    # surface: a strap curved across (tube-like for quills), tilted along by the arch's slope
    slope = np.interp(sb, s, np.gradient(hh, s)) / max(1e-3, L / (60 * SS))
    cz = np.sqrt(np.clip(1 - v * v, 0.02, 1))
    ex, ey = -np.sin(tang), np.cos(tang)                 # across direction
    tx, ty = np.cos(tang), np.sin(tang)
    curl = 0.85 if form != "incurved" else 0.38
    nx = ex * v * curl - tx * slope * 0.6
    ny = ey * v * curl - ty * slope * 0.6
    nrm = np.dstack([nx, ny, cz])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ art.L, 0, 1)
    sp = np.clip(nrm @ art.half_vector(), 0, 1) ** 24 * 0.18
    # colour: deep at the base, the face colour along, the paler reverse past the apex of an incurve
    if form == "incurved":
        alb = mix(np.asarray(face), np.asarray(rev), 0.55 * np.sin(np.pi * np.clip(sb * 1.4, 0, 1)))
        alb = mix(alb, np.asarray(base), np.clip(1 - sb * 6, 0, 1) * 0.6 + np.clip((sb - 0.8) / 0.2, 0, 1) * 0.35)
    else:
        alb = mix(np.asarray(base), np.asarray(face), np.clip(sb * 2.2, 0, 1))
    alb = mix(alb, np.asarray(rev), np.clip(np.abs(v) - 0.7, 0, 1) * rim_k)   # translucent edges
    streak = 0.5 + 0.5 * np.cos(v * 9 + sb * 3)
    alb = alb * (1 - 0.07 * streak ** 4)[..., None]
    hgt = np.interp(sb, s, hh)
    occl = 0.45 + 0.55 * np.clip(hgt * 1.3, 0, 1)        # deep in the head it is dark
    thru = np.clip(0.4 + 0.6 * ((X - cx) * art.L[0] + (Y - cy) * art.L[1]) / (L + 1e-3), 0, 1) * 0.25
    lit = (alb * (0.16 + 0.85 * lam + thru)[..., None] + sp[..., None]) * (occl * depth)[..., None]
    # grows along its own centreline from its base; the flanks lag a little so the growing tip is
    # rounded like an unrolling petal, never a square-cut stub
    tmap = (ts + tspan * np.clip(sb + 0.12 * v * v, 0, 1.2)).astype(np.float32)
    tf = memo(lambda Xa, Ya, tm=tmap: tm)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (np.clip(lit, 0, 1), 1.0, alb, nrm, 0.12), t=tf)


def mum(cv, rng, cx, cy, R, n, form, pal, depth, t0, t1):
    th, div, G = douady_couder(rng, n, g_end=rng.uniform(0.03, 0.07))
    cols = tuple(hexc(c) for c in pal)
    rb_max = R * (0.95 if form == "incurved" else 0.18)
    c = rb_max / math.sqrt(n)
    twist = rng.uniform(0.1, 0.3) * rng.choice([-1, 1])
    span = t1 - t0
    base, face, rev = cols
    t_open = t0 + 0.26 * span
    fspan = 0.18 * span                              # one floret, base to tip
    t_last = t1 - fspan
    # the closed bud (and, for the incurved ball, the shadowed under-whorls it opens over)
    if form == "incurved":
        rb, Rs = 0.5 * R, 0.88 * R
        skirt_t = lambda r: (t_open - 0.02 + 0.3 * (t_last - t_open) * np.clip(1 - (r / rb_max) ** 2, 0, 1)).astype(np.float32)
    else:
        rb, Rs = 0.26 * R, 0.34 * R
        skirt_t = lambda r: np.full_like(r, t_open - 0.02, dtype=np.float32)
    bud(cv, rng, cx, cy, rb, t0, 0.2 * span, GREENS, depth=depth, rings=((1.0, 11), (0.7, 8), (0.45, 5)),
        skirt=(Rs, base * 0.6, skirt_t), peek=(mix(base, face, 0.5), t0 + 0.22 * span))
    # younger (inner) florets painted first, so the older, longer ones arch over them; the reveal
    # still opens the outer ones first (times are per floret, not paint order)
    for k in range(n - 1, -1, -1):
        q = math.sqrt((n - k) / n)                       # 1 = oldest, outermost
        r_b = c * math.sqrt(n - k)
        if form == "incurved":
            L = r_b * rng.uniform(0.55, 0.85)
            wd = R * (0.1 + 0.07 * q) * rng.uniform(0.85, 1.15)
        else:
            L = R * (0.1 + 0.72 * q ** 1.6) * rng.uniform(0.85, 1.1)
            wd = R * (0.045 + 0.035 * q) * rng.uniform(0.85, 1.15)
        a = th[k] + rng.normal(0, 0.02)
        ts = t_open + (t_last - t_open) * (k / n)
        floret(cv, rng, cx, cy, a, r_b, L, wd, form, twist * (0.6 + 0.4 * q), cols,
               depth * (0.7 + 0.3 * q), ts, fspan, 0.5)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    velvet(cv, rng, "050608", "181c14")
    cv.base()
    pal = PALETTES[int(rng.integers(len(PALETTES)))]
    form = "incurved" if rng.random() < 0.55 else "quill"
    greens = (hexc("132a12"), hexc("3a6326"), hexc("7c9a52"))
    for _ in range(int(rng.integers(5, 8))):
        bx, by = w * rng.uniform(-0.05, 1.05), h * rng.choice([rng.uniform(-0.1, 0.2), rng.uniform(0.8, 1.1)])
        ang = math.atan2(h / 2 - by, w / 2 - bx) + rng.normal(0, 0.5) + math.pi
        paint_leaf(cv, rng, bx, by, ang, rng.uniform(0.4, 0.6) * h, rng.uniform(0.22, 0.32) * h,
                   rng.uniform(0, 0.06), 0.2, 0.7, greens, coarse=2.2, shift=0.0, growth="organ")
    nn = (150, 220) if form == "incurved" else (110, 160)
    spots = [(rng.uniform(-0.04, 0.12), rng.uniform(0.15, 0.85)), (rng.uniform(0.88, 1.04), rng.uniform(0.15, 0.85)),
             (rng.uniform(0.2, 0.8), rng.choice([rng.uniform(-0.08, 0.05), rng.uniform(0.95, 1.08)]))]
    for fx, fy in spots:
        mum(cv, rng, w * fx, h * fy, h * rng.uniform(0.22, 0.3), int(rng.integers(*nn)) // 2 + 20,
            form, pal, 0.68, 0.05, 0.8)
    R = h * rng.uniform(0.42, 0.5)
    mum(cv, rng, w * rng.uniform(0.42, 0.58), h * rng.uniform(0.45, 0.55), R, int(rng.integers(*nn)),
        form, pal, 1.0, 0.1, 0.98)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.22, 0.72)
    return cv.finish()
