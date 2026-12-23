"""Lilies in bloom, filling the frame: open flowers, buds and lanceolate leaves at night.

Opening and tepal shape: Liang & Mahadevan (2011), PNAS 108, 5516, "Growth, geometry, and mechanics
of a blooming lily". The lily opens because the tepal margin grows more than its midrib: the excess
margin growth g = (margin length / midrib length) bends the midrib back (recurvature) and, past a
threshold, ruffles the margin in waves whose amplitude takes up the excess length (a sinusoid of
wavelength lam and amplitude A has length ~ 1 + (pi A / lam)^2, so A = (lam / pi) sqrt(g - 1)).
Here each flower draws its own g; the midrib's elevation angle falls from the throat to the tip by
an amount set by g, the 3-D midrib is integrated and projected, and the margin waves are added with
g growing toward the tip. Reveal: leaves, then buds, then each flower's outer tepals, inner tepals
(each from its base outward, margins last), then stamens and style.
"""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix, organ
from flora import backdrop, bezier, closed_bud, fill_points, lamina, lamina_timed, leaf, shadow_offset, tube, veins

TURNS = [0, 24, -20]   # YIQ turns: stargazer pink -> deeper fuchsia-pink, red -> raspberry, gold -> apricot;
                      # pink -> crimson-red, red -> scarlet-orange, orange -> golden, gold -> lemon (no lime)
LAST_GBUFFER = None
SPOT_N, SPOT_M = 400, 160   # the spot chart along x across a tepal

MORPHS = {   # edge, centre, throat, spots (None = unspotted)
    "stargazer": ("fbeef2", "d8245e", "c8d870", "8a0b30"),
    "tiger": ("ff9a3c", "f0601a", "f2c040", "3a0c10"),
    "casablanca": ("fbfaf2", "f4ecc8", "b8d080", None),
    "asiatic": ("e8283a", "b8101e", "f08a30", "4a0610"),
    "golden": ("ffd640", "ffb020", "f8e070", "8a3a10"),
    "blush": ("fff0e8", "f6a8b8", "d8e090", "b03060"),
}


def tepal(cv, rng, cx, cy, ang, R, width, g, lam, phase, morph, fore, t0, span, inner):
    """One tepal: the midrib profile from L&M's excess margin growth g, then shaded and timed."""
    edge, centre, throat, spot = (hexc(c) if c else None for c in MORPHS[morph])
    s = np.linspace(0, 1, 200)
    a0 = math.radians(rng.uniform(48, 66))
    a1 = -math.radians(min(150, 50 + 260 * (g - 1)))   # more excess margin -> more recurved
    alpha = a0 + (a1 - a0) * s ** rng.uniform(1.1, 1.6)
    alpha = np.maximum(alpha, -1.5)   # past straight back the tip curls under, out of sight
    ds = R / len(s)
    rho = np.concatenate([[0], np.cumsum(np.cos(alpha[:-1]) * ds)])
    zz = np.concatenate([[0], np.cumsum(np.sin(alpha[:-1]) * ds)])
    length = rho[-1] * fore
    u_of_s = rho / rho[-1]
    s_of_u = lambda u: np.interp(u, u_of_s, s)
    z_of_u = lambda u: np.interp(u, u_of_s, zz)
    a_of_u = lambda u: np.interp(u, u_of_s, alpha)
    under_c = mix(mix(edge, hexc("e8eccc"), 0.35), centre, 0.2) * 0.7   # the paler, greener underside
    nectary = hexc("c4d65a")
    claw = 0.12 if inner else 0.08

    def hw(u):
        sv = s_of_u(np.clip(u, 0, 1))
        p = np.sin(math.pi * np.clip(sv, 0, 1) ** 0.72) ** 0.85 * (1 - 0.25 * sv) + claw * (1 - sv) ** 4
        wav = 1 + 0.09 * np.sin(2 * math.pi * sv * R / lam + phase) * sv
        return width * p * wav

    groove = width * rng.uniform(0.06, 0.12)
    cup = width * rng.uniform(0.15, 0.3)
    spots = []
    if spot is not None:
        for _ in range(int(rng.integers(18, 40))):
            su = rng.uniform(0.06, 0.6) ** 1.15
            spots.append((su, rng.uniform(-0.75, 0.75) * (1 - su * 0.6), rng.uniform(0.006, 0.018) * R))

    if spots:
        cs, cv_ = np.meshgrid(np.linspace(0, 1, SPOT_N), np.linspace(-1.05, 1.05, SPOT_M), indexing="ij")
        chart = np.zeros_like(cs)
        for su, sv0, r in spots:
            q = ((cs - su) * R / (r * 1.8)) ** 2 + ((cv_ - sv0) * width / r) ** 2
            chart = np.maximum(chart, np.exp(-q ** 2))

    def z(U, V, S):
        sv = s_of_u(U)
        gs = 1 + (g - 1) * sv ** 1.5
        amp = lam / math.pi * np.sqrt(np.maximum(gs - 1, 0)) * 1.3
        ruff = amp * np.abs(V) ** 2.5 * np.sin(2 * math.pi * sv * R / lam + phase + 0.6 * V)
        relief = 0.004 * R * veins(U, V, 13, 8, 0.5) \
            + 0.006 * R * np.clip(1 - sv / 0.35, 0, 1) * np.clip((np.sin(U * 260 + V * 31) * np.sin(V * 47 - U * 90) - 0.55) * 4, 0, 1)
        return z_of_u(U) + cup * V ** 2 * (1 - sv) - groove * np.exp(-(V / 0.14) ** 2) + ruff + relief

    def col(U, V, S):
        sv = s_of_u(U)
        band = np.exp(-(V / (0.35 + 0.35 * (1 - sv))) ** 2) * (1 - sv ** 2.2)
        c = mix(edge, centre, np.clip(band * 1.1, 0, 1))
        c = mix(c, throat, np.clip(np.exp(-sv / 0.11) * (1 - 0.6 * np.abs(V)), 0, 1))
        c = c * (1 - 0.07 * veins(U, V, 13, 8, 0.5))[..., None]
        # the nectary furrow: a green-yellow stripe down the midrib from the throat
        c = mix(c, nectary, np.clip(np.exp(-(V / 0.1) ** 2) * (1 - sv / 0.7), 0, 1) * 0.85)
        if spots:   # the spots live on a small (s, V) chart; look them up per pixel
            gi = np.clip(sv * (SPOT_N - 1), 0, SPOT_N - 1.001)
            gj = np.clip((V + 1.05) / 2.1 * (SPOT_M - 1), 0, SPOT_M - 1.001)
            i, j = gi.astype(int), gj.astype(int)
            fi, fj = gi - i, gj - j
            d = (chart[i, j] * (1 - fi) * (1 - fj) + chart[i + 1, j] * fi * (1 - fj)
                 + chart[i, j + 1] * (1 - fi) * fj + chart[i + 1, j + 1] * fi * fj)
            c = mix(c, spot, np.clip(d * 1.2, 0, 1) * 0.92)
        # where the tepal has curled back, or its margin rolls over, the underside shows
        under = np.clip((-a_of_u(U) - 0.25) / 0.7, 0, 1) ** 1.5
        under = np.maximum(under, np.clip((np.abs(V) - 0.84) / 0.14, 0, 1) * np.clip((sv - 0.45) / 0.2, 0, 1))
        return mix(c, under_c, under * 0.85)

    ao = lambda U, V: 0.22 + 0.78 * np.clip(s_of_u(U) / 0.28, 0, 1) ** 0.8
    mott = rng.uniform(0, 6.3, 2)

    def thin(U, V):   # tissue thins toward the margin and the tip, and between the veins
        sv = s_of_u(U)
        t = 0.1 + 0.55 * np.abs(V) ** 2 + 0.45 * sv
        t = t * (1 - 0.3 * veins(U, V, 13, 8, 0.5))
        return t * (0.88 + 0.12 * np.sin(U * 23 + V * 5 + mott[0]) * np.sin(V * 9 - U * 7 + mott[1]))

    lamina_timed(cv, cx, cy, ang, length, hw, t0, span, shadow=(0.09 * R, 0.5), z_fn=z, col_fn=col, gloss=0.1, sss=0.72,
                 thin_fn=thin, ao_fn=ao, amb=0.17, sss_tint=(hexc("ffd8a0"), 0.45))   # warm light through the tepal


def stamen(cv, rng, cx, cy, ang, ln, R, t0, span, style=False):
    """A filament (or the style) as a tapered tube on a Bezier arc rising out of the throat and
    arching outward, with its anther (a pollen-dusted rod across the tip) or 3-lobed stigma."""
    ca, sa = math.cos(ang), math.sin(ang)
    px, py = -sa, ca
    bend = rng.uniform(-0.3, 0.3) * ln
    c = np.array([cx, cy])
    d, p = np.array([ca, sa]), np.array([px, py])
    P = bezier(c, c + d * 0.3 * ln, c + d * 0.75 * ln + p * bend, c + d * ln + p * bend * 0.55)
    H = R * rng.uniform(0.28, 0.42)
    zs = lambda s: H * (1 - (1 - s) ** 2)
    r0, r1 = (0.022 * R, 0.016 * R) if style else (0.016 * R, 0.009 * R)
    tip = P[-1]
    if style:
        heads = [tip + 0.018 * R * np.array([math.cos(ang + k * 2.1), math.sin(ang + k * 2.1)]) for k in range(3)]
        ends = heads
    else:
        ha = math.atan2(P[-1, 1] - P[-4, 1], P[-1, 0] - P[-4, 0]) + math.pi / 2 + rng.uniform(-0.6, 0.6)
        hl = 0.06 * R
        ends = [tip - hl * np.array([math.cos(ha), math.sin(ha)]), tip + hl * np.array([math.cos(ha), math.sin(ha)])]
    tf = organ(cx, cy, float(P[-1, 0]), float(P[-1, 1]), t0, span)   # the filament extends from the throat
    ox, oy = shadow_offset(H * 0.7)
    tube(cv, P + np.array([ox, oy]) * np.linspace(0, 1, len(P))[:, None], r0 * 3, r1 * 3, None, None, tf,
         opacity=0.4, soft=0.012 * R, flat=True)
    fcol = hexc("9cb860") if style else hexc("c8d496")
    tube(cv, P, r0, r1, zs, lambda s, dn: mix(fcol * 0.85, fcol, s)[None] * np.ones(s.shape + (3,)) if False
         else fcol[None, None] * (0.85 + 0.15 * s[..., None]), tf, gloss=0.3, sss=0.5, amb=0.3)
    seed = rng.uniform(0, 100)
    if style:
        for hd in heads:   # the stigma: three moist lobes
            tube(cv, [tip, hd], 0.022 * R, 0.02 * R, lambda s: H + 0.01 * R + 0 * s,
                 lambda s, dn: hexc("6c7a2c")[None, None] * (0.8 + 0.2 * (1 - dn[..., None])), tf, gloss=0.65, sss=0.2)
    else:
        base = mix(hexc("5a1a08"), hexc("8a3010"), rng.uniform())

        def anther(s, dn):   # pollen-dusted: orange grains over a dark rust rod
            g = np.sin(s * 211 + seed) * np.sin(dn * 37 + s * 53 + seed) * np.sin(s * 97 - dn * 19)
            dust = np.clip((g - 0.1) * 4, 0, 1) * (1 - dn ** 2)
            return mix(base[None, None] * np.ones(s.shape + (3,)), hexc("e8782a"), dust * 0.8)

        tube(cv, ends, 0.019 * R, 0.019 * R, lambda s: H + 0.02 * R + 0 * s, anther, tf, gloss=0.06, sss=0.1)


def bud(cv, rng, x, y, ang, ln, morph, t0, span):
    """A closed bud on its stalk: green at the base, flushing with the flower colour at the tip."""
    edge, centre = hexc(MORPHS[morph][0]), hexc(MORPHS[morph][1])
    green = hexc("6c9a3a")
    wd = ln * rng.uniform(0.15, 0.2)
    ca, sa = math.cos(ang), math.sin(ang)
    stalk = ln * rng.uniform(0.35, 0.6)
    tf = lamina_timed(cv, x - stalk * ca, y - stalk * sa, ang, stalk, lambda u: 2.4 * SS + 0 * u, t0, span * 0.4,
                      z_fn=lambda U, V, S: 2.4 * SS * np.sqrt(np.maximum(1 - V ** 2, 0)),
                      col_fn=lambda U, V, S: green * 0.8 * np.ones(U.shape + (3,)), gloss=0.2, sss=0.2)
    flush = rng.uniform(0.3, 0.9)
    lamina(cv, x, y, ang, ln, lambda u: wd * np.sin(math.pi * np.clip(u, 0, 1) ** 0.75) ** 0.6 * (1 - 0.35 * u),
           lambda U, V, S: wd * 1.3 * np.sqrt(np.maximum(1 - V ** 2, 0)) + 0.06 * wd * np.cos(V * 3 * math.pi) ** 8,
           lambda U, V, S: mix(green, mix(centre, edge, 0.5), np.clip((U - 0.25) / 0.6, 0, 1) * flush)
           * (1 - 0.18 * np.cos(V * 1.5 * math.pi) ** 20)[..., None],
           t=organ(x, y, x + ln * ca, y + ln * sa, t0 + span * 0.3, span * 0.7, wd),
           gloss=0.25, sss=0.4)
    return tf


def flower(cv, rng, cx, cy, R, morph, start):
    edge, centre = hexc(MORPHS[morph][0]), hexc(MORPHS[morph][1])
    closed_bud(cv, rng, cx, cy, 0.17 * R, hexc("6c9a3a"), start - 0.1, 0.06, n=3, twist=0.2,
               peek=mix(centre, edge, 0.5), open_=0.25, flush=mix(centre, edge, 0.5), tips=0.15)
    g = rng.uniform(1.08, 1.45)                        # L&M: margin / midrib growth
    lam = R * rng.uniform(0.13, 0.24)
    th0 = rng.uniform(0, 2 * math.pi)
    tilt, tdir = rng.uniform(0, 0.4), rng.uniform(0, 2 * math.pi)
    fore = lambda a: 1 - tilt * max(0.0, math.cos(a - tdir)) * 0.9
    for inner in (False, True):
        for k in range(3):
            a = th0 + (math.pi / 3 if inner else 0) + k * 2 * math.pi / 3 + rng.uniform(-0.12, 0.12)
            t0 = start + (0.0 if inner else 0.03) + rng.uniform(0, 0.03)   # top whorl first: keeps the under-stack shallow
            wd = R * (rng.uniform(0.27, 0.32) if inner else rng.uniform(0.2, 0.24))
            tepal(cv, rng, cx, cy, a, R * rng.uniform(0.95, 1.05), wd, g, lam, rng.uniform(0, 6.3), morph,
                  fore(a), t0, 0.2, inner)
    for k in range(6):
        a = th0 + k * math.pi / 3 + rng.uniform(-0.3, 0.3)
        stamen(cv, rng, cx, cy, a, R * rng.uniform(0.42, 0.6) * fore(a), R, start + 0.28 - 0.01 * k, 0.08)
    a = rng.uniform(0, 2 * math.pi)
    stamen(cv, rng, cx, cy, a, R * rng.uniform(0.5, 0.68) * fore(a), R, start + 0.21, 0.07, style=True)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    backdrop(cv, rng, hexc("040805"), hexc("12201a"), hexc("1e3a22"))
    greens = [hexc("24441e"), hexc("2c5224"), hexc("1e3818")]
    whorls = fill_points(rng, w, h, 230 * SS)
    for i, (x, y) in enumerate(whorls):   # lily leaves come in whorls round the stem; deeper ones darker
        depth = 0.45 + 0.55 * (i / len(whorls)) ** 0.7
        k = int(rng.integers(4, 8))
        a0, curl = rng.uniform(0, 2 * math.pi), rng.uniform(0.06, 0.16) * rng.choice([-1, 1])
        t0 = rng.uniform(0, 0.22)
        for j in range(k):
            ln = rng.uniform(120, 260) * SS
            leaf(cv, rng, x, y, a0 + j * 2 * math.pi / k + rng.uniform(-0.45, 0.45), ln, ln * rng.uniform(0.075, 0.1),
                 t0 + 0.01 * (k - 1 - j), 0.12, greens[int(rng.integers(3))] * depth * rng.uniform(0.9, 1.1), "lance", 0.3,
                 bend=curl * rng.uniform(0.6, 1.4))
    morphs = list(MORPHS)
    main = morphs[int(rng.integers(len(morphs)))]
    alt = morphs[int(rng.integers(len(morphs)))] if rng.random() < 0.5 else main
    flowers = []   # best-candidate (Mitchell) placement: an even spread that fills the frame
    nf = int(rng.integers(7, 10))
    for _ in range(nf):
        best, bd = None, -1.0
        for _ in range(40):
            x, y = rng.uniform(0.02, 0.98) * w, rng.uniform(0.04, 0.96) * h
            d = min([math.hypot(x - fx, y - fy) for fx, fy, _ in flowers] + [1e9])
            if d > bd:
                best, bd = (x, y), d
        flowers.append((best[0], best[1], rng.uniform(190, 280) * SS))
    for _ in range(int(rng.integers(3, 6))):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        bud(cv, rng, x, y, rng.uniform(0, 2 * math.pi), rng.uniform(110, 170) * SS,
            main if rng.random() < 0.7 else alt, rng.uniform(0.1, 0.35), 0.18)
    starts = np.sort(rng.uniform(0.22, 0.56, len(flowers)))
    order = rng.permutation(len(flowers))
    for st, k in zip(starts, order):
        x, y, R = flowers[k]
        flower(cv, rng, x, y, R, main if rng.random() < 0.7 else alt, st)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.22, 0.72)
    return cv.finish()
