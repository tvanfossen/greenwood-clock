"""Monkeyflowers (Mimulus): two-lipped flowers whose spots are painted by reaction-diffusion.

Spots: Ding, Patterson, Holalu, ... Yuan (2020), Current Biology 30, 802, "Two MYB proteins in a
self-organizing activator-inhibitor system produce spotted pigmentation patterns": the red anthocyanin spots of the Mimulus nectar guide are a
Turing pattern of two interacting factors, an activator (NEGAN, which also activates its own
inhibitor) and an inhibitor (RTO) that diffuses faster; mutants and transgenic lines shift the
pattern between spots, stripes and solid fill. (The reaction-diffusion framework: Kondo & Miura
(2010), Science 329, 1616.) Here each flower solves its own two-component reaction-diffusion field
(Gray-Scott form; Pearson (1993), Science 261, 189, maps its spot / stripe / labyrinth regimes) with
randomized rates and diffusion scale, gated by a prepattern for where pigment can form (the
lower-lip nectar guide and throat; for blotched forms one patch per lobe).
Reveal: lobes unfurl from the throat outward (upper lip, then lower lip), the throat and its
ridges, then the spots develop outward from the throat.
"""

import math

import numpy as np

from art import SS, Canvas, hexc, mix
from flora import backdrop, fill_points, lamina, lamina_timed, leaf, radial, veins

TURNS = [0, 16, 40]   # yellow guttatus -> orange-copper (M. cupreus) -> brick red (M. cardinalis tones);
                      # a pink lewisii head turns rose-magenta, still a lewisii colour
LAST_GBUFFER = None
N = 112   # reaction-diffusion grid per flower

MORPHS = {   # petal, throat, pigment, prepattern ("guide": lower lip + throat, "blotch": per lobe)
    "guttatus": ("eec83c", "d49a2c", "8a2a16", "guide"),
    "luteus": ("ecc23a", "d09224", "7c201a", "blotch"),
    "cupreus": ("e6983e", "c47028", "5e1a12", "guide"),
    "lewisii": ("dc8cac", "eac444", "8a1e2a", "guide"),
    "naiandinus": ("f2e6cc", "e8c460", "70224c", "blotch"),
}
REGIMES = [(0.035, 0.065), (0.030, 0.062), (0.037, 0.064), (0.025, 0.060)]   # Pearson's spot regimes


def gray_scott(rng, b, steps=1400):
    """b fields at once: returns v (b, N, N) after steps, each with its own (F, k) and diffusion."""
    weights = np.array([0.35, 0.25, 0.25, 0.15])
    regime = rng.choice(len(REGIMES), b, p=weights)
    F = np.array([REGIMES[r][0] for r in regime], np.float32)[:, None, None] * rng.uniform(0.96, 1.04, (b, 1, 1)).astype(np.float32)
    k = np.array([REGIMES[r][1] for r in regime], np.float32)[:, None, None]
    s = rng.uniform(0.3, 0.55, (b, 1, 1)).astype(np.float32)   # pattern scale (wavelength ~ sqrt(D))
    du, dv = 0.16 * s, 0.08 * s
    u = np.ones((b, N, N), np.float32)
    v = np.zeros((b, N, N), np.float32)
    seeds = rng.random((b, N, N)) < 0.04
    v[seeds], u[seeds] = 0.5, 0.5
    v += rng.uniform(0, 0.02, v.shape).astype(np.float32)

    lu, lv = np.empty_like(u), np.empty_like(v)

    def lap(a, out):   # 5-point Laplacian, zero-flux edges, without temporaries from np.roll
        out[:] = -4 * a
        out[:, 1:] += a[:, :-1]
        out[:, :-1] += a[:, 1:]
        out[:, :, 1:] += a[:, :, :-1]
        out[:, :, :-1] += a[:, :, 1:]
        out[:, 0] += a[:, 0]
        out[:, -1] += a[:, -1]
        out[:, :, 0] += a[:, :, 0]
        out[:, :, -1] += a[:, :, -1]
        return out

    for _ in range(steps):
        uvv = u * v * v
        u += du * lap(u, lu) - uvv + F * (1 - u)
        v += dv * lap(v, lv) + uvv - (F + k) * v
    return v, regime


def sampler(field, cx, cy, rot, Rf, gate):
    """A function (X, Y) -> pigment opacity: the flower's field in its own frame, times the gate."""
    ca, sa = math.cos(rot), math.sin(rot)
    ext = 1.15 * Rf

    def f(X, Y):
        lx = (X - cx) * ca + (Y - cy) * sa          # along the lower lip
        ly = -(X - cx) * sa + (Y - cy) * ca
        gx = np.clip((lx + ext) / (2 * ext) * (N - 1), 0, N - 1.001)
        gy = np.clip((ly + ext) / (2 * ext) * (N - 1), 0, N - 1.001)
        i, j = gx.astype(int), gy.astype(int)
        fx, fy = gx - i, gy - j
        v = (field[j, i] * (1 - fx) * (1 - fy) + field[j, i + 1] * fx * (1 - fy)
             + field[j + 1, i] * (1 - fx) * fy + field[j + 1, i + 1] * fx * fy)
        spot = np.clip((v - 0.2) / 0.025, 0, 1)   # crisp-edged dots
        return spot * gate(lx / Rf, ly / Rf)

    return f


def flower(cv, rng, cx, cy, Rf, rot, morph, field, start):
    pc, tc, gc, pre = MORPHS[morph]
    petal_c, throat_c, pig_c = hexc(pc), hexc(tc), hexc(gc)
    tilt, tdir = rng.uniform(0, 0.35), rng.uniform(0, 2 * math.pi)
    fore = lambda a: 1 - tilt * max(0.0, math.cos(a - tdir)) * 0.9
    up_sp, lo_sp = math.radians(rng.uniform(28, 40)), math.radians(rng.uniform(46, 60))
    lobes = [(rot + math.pi - up_sp, 0.72, 0.34, 0), (rot + math.pi + up_sp, 0.72, 0.34, 0),
             (rot - lo_sp, 0.92, 0.4, 1), (rot + lo_sp, 0.92, 0.4, 1), (rot, 1.0, 0.44, 1)]
    lam = rng.uniform(0.25, 0.4)
    notch_d = rng.uniform(0.03, 0.06)
    if pre == "guide":   # nectar guide: the lower lip and the throat, fading outward
        gate = lambda x, y: np.clip(1.2 - np.hypot(np.maximum(x, 0) * 0.9, y * 1.2) / (0.55 + 0.3 * lam), 0, 1) \
            * np.clip(x * 4 + 1.0, 0, 1)
    else:                # one blotch near the middle of each lobe, plus the throat
        cen = [(math.cos(a - rot) * 0.55 * ln, math.sin(a - rot) * 0.55 * ln) for a, ln, _, _ in lobes]
        gate = lambda x, y: np.clip(np.maximum.reduce([1.3 - np.hypot(x - bx, y - by) / 0.2 for bx, by in cen]
                                                      + [1.3 - np.hypot(x, y) / 0.3]), 0, 1)
    pigment = sampler(field, cx, cy, rot, Rf, gate)
    r0 = 0.12 * Rf
    organs = []
    for j, (a, ln, wd, lower) in enumerate(lobes):
        L = Rf * ln * fore(a) * rng.uniform(0.94, 1.04)
        W = Rf * wd * rng.uniform(0.92, 1.08)
        bx, by = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
        def hw(u, W=W):   # obovate: narrow claw at the throat, broad rounded limb
            u = np.clip(u, 0, 1)
            body = 0.32 + 0.68 * np.clip(u / 0.62, 0, 1) ** 0.8
            tip = np.sqrt(np.clip(1 - ((u - 0.62) / 0.38) ** 2, 0, 1))
            return W * np.where(u < 0.62, body, tip)

        curl = rng.uniform(0.05, 0.16) * Rf
        ph = rng.uniform(0, 6.3)

        def z(U, V, S, curl=curl, ph=ph, W=W):
            return curl * np.sin(math.pi * U * 0.9) - 0.12 * W * V ** 2 + 0.03 * W * np.sin(V * 7 + ph) * U

        def col(U, V, S, lower=lower):
            g = np.clip(U / 0.5, 0, 1)
            c = mix(throat_c, petal_c, g * g * (3 - 2 * g))
            vn = veins(U, V, 17, 16, 0.6) * np.clip(1 - U / 0.7, 0, 1) ** 1.3   # fine dark veins into the throat
            grain = 1 - 0.05 * np.abs(np.sin(U * 173 + V * 61) * np.sin(V * 149 - U * 37))   # velvet
            return c * ((1 - 0.32 * vn) * grain)[..., None]

        notch = lambda U, V, S, nd=notch_d: np.clip((1 - nd * np.exp(-(V / 0.2) ** 2) - U) * 60 + 0.5, 0, 1)
        t0 = start + (0.0 if not lower else 0.04) + rng.uniform(0, 0.02)
        tf = lamina_timed(cv, bx, by, a, L, hw, t0, 0.16, shadow=(0.08 * Rf, 0.45), z_fn=z, col_fn=col,
                          gloss=0.04, sss=0.55, alpha_fn=notch, amb=0.24, sss_tint=(hexc("fff0c0"), 0.4),
                          thin_fn=lambda U, V: 0.3 + 0.5 * U + 0.3 * np.abs(V) ** 2,
                          ao_fn=lambda U, V: 0.35 + 0.65 * np.clip(U / 0.3, 0, 1))
        organs.append((bx, by, a, L, hw, z, notch))
    # the throat: a dark opening, and two hairy golden ridges running out onto the lower lip
    ro = 0.15 * Rf
    ca, sa = math.cos(rot), math.sin(rot)
    rl, rw = 0.3 * Rf * fore(rot), 0.065 * Rf
    ridges = [(cx + side * 0.075 * Rf * -sa, cy + side * 0.075 * Rf * ca) for side in (-1, 1)]
    pts = [(cx - ro * ca, cy - ro * sa), (cx + ro * -sa, cy + ro * ca), (cx - ro * -sa, cy - ro * ca)]
    pts += [(x + rl * ca + s_ * rw * -sa, y + rl * sa + s_ * rw * ca) for x, y in ridges for s_ in (-1, 1)]
    tf_th = radial(cx, cy, max(ro, rl + 0.1 * Rf), start + 0.12, 0.07)   # throat, then ridges outward
    hseed = rng.uniform(0, 6.3)

    def throat_hairs(U, V, S):   # a dark tube, fringed with fine pale hairs pointing inward
        x, y = 2 * U - 1, V
        r, an = np.clip(np.hypot(x, y), 0, 1), np.arctan2(y, x)
        hairs = np.abs(np.cos(an * 46 + 3 * np.sin(an * 7 + hseed) + r * 4)) ** 24 * np.clip((r - 0.35) / 0.4, 0, 1)
        c = throat_c * (0.08 + 0.45 * r ** 2)[..., None]
        return mix(c, mix(throat_c, hexc("ffe08a"), 0.5), np.clip(hairs * 0.9, 0, 1))

    lamina(cv, cx - ro * ca, cy - ro * sa, rot, 2 * ro, lambda u: ro * np.sqrt(np.clip(1 - (2 * u - 1) ** 2, 0, 1)),
           lambda U, V, S: -0.5 * ro * np.sqrt(np.clip(1 - (2 * U - 1) ** 2 - V ** 2 * 0.0, 0, 1)) * np.sqrt(np.clip(1 - V ** 2, 0, 1)),
           throat_hairs,
           t=tf_th, gloss=0.05, sss=0.1, soft=0.25 * ro)
    hair = rng.uniform(0, 50)
    for x, y in ridges:
        rhw = lambda u: rw * np.clip(np.sin(math.pi * np.clip(u, 0, 1) ** 0.6), 0, 1) ** 0.5

        def rz(U, V, S):
            return rw * 0.45 * np.sqrt(np.clip(1 - V ** 2, 0, 1)) * np.clip(np.sin(math.pi * U), 0, 1) ** 0.4

        def rcol(U, V, S):
            fuzz = 0.9 + 0.15 * (np.sin(U * 140 + hair) * np.sin(V * 9 + U * 30) > 0.25)
            return mix(throat_c, hexc("ffe24a"), 0.4) * fuzz[..., None]

        lamina(cv, x, y, rot, rl, rhw, rz, rcol, t=tf_th, gloss=0.05, sss=0.3)
        organs.append((x, y, rot, rl, rhw, rz, None))
    # the spots: one pigment layer per organ, developing outward from the throat
    tp = start + 0.22 + rng.uniform(0, 0.03)
    for bx, by, a, L, hw, z, notch in organs:
        tf = lambda X, Y: tp + 0.12 * np.clip(np.hypot(X - cx, Y - cy) / Rf, 0, 1.3)
        lamina(cv, bx, by, a, L, hw, z, lambda U, V, S: pig_c * np.ones(U.shape + (3,)), t=tf, gloss=0.12,
               sss=0.35, alpha_fn=notch, alpha_xy=pigment, opacity=0.95,
               ao_fn=lambda U, V: 0.4 + 0.6 * np.clip(U / 0.3, 0, 1))


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    backdrop(cv, rng, hexc("050703"), hexc("16200e"), hexc("223c1a"))
    greens = [hexc("2c5020"), hexc("24441a"), hexc("345a26")]
    pts = fill_points(rng, w, h, 115 * SS)
    for i, (x, y) in enumerate(pts):   # opposite, toothed, ovate leaves
        depth = 0.45 + 0.55 * (i / len(pts)) ** 0.7
        a = rng.uniform(0, 2 * math.pi)
        ln = rng.uniform(55, 130) * SS
        g = greens[int(rng.integers(3))] * depth
        for side in (0, math.pi):
            leaf(cv, rng, x, y, a + side + rng.uniform(-0.2, 0.2), ln, ln * rng.uniform(0.28, 0.36),
                 0.22 * (1 - i / len(pts)), 0.12, g, "ovate", 0.2, 1.0)
    morphs = list(MORPHS)
    main = morphs[int(rng.integers(len(morphs)))]
    alt = morphs[int(rng.integers(len(morphs)))]
    spots = []
    nf = int(rng.integers(14, 19))
    for _ in range(nf):   # best-candidate placement: an even spread that fills the frame
        best, bd = None, -1.0
        for _ in range(40):
            x, y = rng.uniform(0.02, 0.98) * w, rng.uniform(0.04, 0.96) * h
            d = min([math.hypot(x - fx, y - fy) for fx, fy in spots] + [1e9])
            if d > bd:
                best, bd = (x, y), d
        spots.append(best)
    fields, _ = gray_scott(rng, nf)
    starts = np.sort(rng.uniform(0.2, 0.55, nf))
    for st, k in zip(starts, rng.permutation(nf)):
        x, y = spots[k]
        rot = math.pi / 2 + rng.uniform(-0.8, 0.8)   # lower lip mostly downward
        flower(cv, rng, x, y, rng.uniform(85, 135) * SS, rot, main if rng.random() < 0.65 else alt, fields[k], st)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.18, 0.75)
    return cv.finish()
