"""Hydrangea look-dev: mophead (Hydrangea macrophylla) heads filling the frame over big leaves.

Floret placement: Douady & Couder (1992), PRL 68:2098, phyllotaxis as a self-organized growth
process: each new primordium forms on the edge of the growing zone where the inhibition from the
existing ones (E = sum d^-3) is least. Here the zone is a dome (the corymb) whose front widens
from its crown, so florets appear from the centre outward, packing the dome; each floret opens
from its centre, sepals outward.
Sepal colour: one anthocyanin (delphinidin 3-glucoside) for every colour; blue appears where
Al3+ forms the 1:1:1 "hydrangea blue-complex" with it and a 5-O-acylquinic acid co-pigment
(Ito et al. 2018, Molecules, ESI-MS of the complex; Ito, Aoki, Fukushima & Yoshida 2019, Sci Rep,
mapping it in blue sepal cells). Without aluminium the same sepals stay pink; uptake past a
threshold turns them blue and more does not make them bluer. Per seed: soil aluminium (so the
mix of pink, mauve, lavender and blue heads), each floret's uptake, crown age (young central
florets still green-cream), head sizes and tilts, the light.
"""

import math

import numpy as np

import flora
import hibkit
from art import SS, Canvas, hexc, mix

TURNS = [0, -40, 22]   # as grown (pink..mauve..blue by soil Al) -> pinker, low-Al heads (pink, rose-red)
                       # -> bluer, high-Al heads (violet, periwinkle); YIQ turns, no head reaches cyan
LAST_GBUFFER = None

PINK, MAUVE, BLUE = hexc("e08cb6"), hexc("b08ad8"), hexc("7893e4")
YOUNG = hexc("b8c890")


def rotation(rng, max_tilt):
    """Tilt the head's axis away from the viewer by up to max_tilt, in a random direction."""
    t, a = rng.uniform(0, max_tilt), rng.uniform(0, 2 * math.pi)
    k = np.array([-math.sin(a), math.cos(a), 0.0])
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def place_florets(rng, R, spacing, theta_max=1.45):
    """Douady-Couder: the front widens from the crown; each new floret goes where inhibition
    from the existing ones is least. Returns unit positions on the dome, in order of formation."""
    pts = [np.array([0.0, 0.0, 1.0])]
    area = 0.9 * spacing ** 2 / R ** 2          # dome area per floret (unit sphere)
    phis = np.linspace(0, 2 * math.pi, 72, endpoint=False)
    n = 1
    while True:
        th = math.acos(max(-1.0, 1 - n * area / (2 * math.pi)))
        if th > theta_max:
            break
        cand = np.stack([np.sin(th) * np.cos(phis), np.sin(th) * np.sin(phis), np.full_like(phis, math.cos(th))], 1)
        cand += rng.normal(0, 0.01, cand.shape)
        P = np.array(pts)
        d = np.linalg.norm(cand[:, None, :] - P[None, :, :], axis=2) * R
        E = (np.maximum(d, 1e-3) / spacing) ** -3.0
        best = cand[int(np.argmin(E.sum(1)))]
        pts.append(best / np.linalg.norm(best))
        n += 1
    return np.array(pts)


def sepal_colour(c):
    """Al uptake c -> sepal colour: the blue-complex forms past a threshold (sigmoid)."""
    f = 1 / (1 + math.exp(-(c - 0.5) / 0.09))
    return mix(mix(PINK, MAUVE, min(1, 2 * f)), BLUE, max(0, 2 * f - 1))


def floret(cv, rng, cx, cy, n3, size, t0, span, colr, depth):
    """Four (sometimes three or five) sepals in the plane with normal n3, projected; one organ."""
    nz = max(n3[2], 0.12)
    gx, gy = float(np.clip(-n3[0] / nz, -2.5, 2.5)), float(np.clip(-n3[1] / nz, -2.5, 2.5))
    e1 = np.cross(n3, [0, 0, 1.0])
    e1 = e1 / np.linalg.norm(e1) if np.linalg.norm(e1) > 1e-4 else np.array([1.0, 0, 0])
    e2 = np.cross(n3, e1)
    k = int(rng.choice([3, 4, 5], p=[0.07, 0.83, 0.1]))
    a0 = rng.uniform(0, 2 * math.pi)
    sep = []
    for j in range(k):
        a = a0 + j * 2 * math.pi / k + rng.normal(0, 0.12)
        d3 = math.cos(a) * e1 + math.sin(a) * e2
        p3 = -math.sin(a) * e1 + math.cos(a) * e2
        f = math.hypot(d3[0], d3[1])
        if f < 0.15:
            continue
        sa = math.atan2(d3[1], d3[0])
        wf = abs(p3[0] * -math.sin(sa) + p3[1] * math.cos(sa))
        ln = size * rng.uniform(0.85, 1.1) * f
        wd = size * rng.uniform(0.62, 0.74) * max(wf, 0.3)
        sep.append((sa, ln, wd))
    if not sep:
        return
    reach = max(ln for _, ln, _ in sep)
    tf = flora.radial(cx, cy, reach, t0, span)   # the floret opens from its centre, sepals outward
    shade = 0.55 + 0.45 * depth           # florets deep in the dome are in each other's shade
    edge = np.clip(colr * 1.12 + 0.06, 0, 1)
    pale = mix(colr, hexc("f2f0e4"), 0.55)
    thin = lambda U, V: 0.5 + 0.5 * np.clip(U, 0, 1)
    parts = []
    for sa, ln, wd in sep:
        ca, s_ = math.cos(sa), math.sin(sa)
        cup = rng.uniform(0.1, 0.22) * ln
        hw = lambda u, wd=wd: wd * np.sin(math.pi * np.clip(u, 0, 1) ** 0.62) ** 0.5   # broad, rounded

        def z(U, V, S, ln=ln, ca=ca, s_=s_, cup=cup):
            return (gx * ca + gy * s_) * U * ln + (-gx * s_ + gy * ca) * S + cup * U ** 2 + 0.05 * ln * V ** 2 \
                - 0.03 * ln * np.exp(-(V / 0.12) ** 2) * U

        def col(U, V, S):
            c = mix(colr, edge, np.clip(0.6 * U ** 1.5 + 0.3 * np.abs(V), 0, 1))
            c = mix(c, pale, np.clip((0.18 - U) / 0.18, 0, 1) * 0.6)
            vn = flora.veins(U, V, 7, 5, 0.6) * np.clip(U * 3, 0, 1)
            return mix(c, colr * 0.78, 0.12 * vn) * shade

        parts.append((cx, cy, sa, ln, hw, z, col, thin))
    if rng.random() < 0.8:   # the tiny fertile bead at the centre: small, soft, in the sepal's own hue
        rb = size * rng.uniform(0.035, 0.07)
        bead = mix(colr * rng.uniform(0.7, 0.95), hexc("f2f0e4"), rng.uniform(0.15, 0.55)) * shade
        parts.append((cx - rb, cy, 0.0, 2 * rb, lambda u: rb * np.sqrt(np.clip(1 - (2 * np.clip(u, 0, 1) - 1) ** 2, 0, 1)),
                      lambda U, V, S: 0.08 * size + 0.6 * rb * np.sqrt(np.clip(1 - (2 * U - 1) ** 2 - V * V, 0, 1)),
                      lambda U, V, S: np.broadcast_to(bead, U.shape + (3,)), lambda U, V: 0.5 + 0 * U))
    hibkit.multi_lamina(cv, parts, tf, gloss=0.06, sss=0.38)


def head(cv, rng, cx, cy, R, t0, dur, soil):
    Rot = rotation(rng, 0.55)
    size = R * rng.uniform(0.15, 0.18)
    pts = place_florets(rng, R, 1.3 * size, theta_max=2.0)   # past the equator: the rim overhangs
    n = len(pts)
    disc = lambda u: R * np.sqrt(np.clip(1 - (2 * np.clip(u, 0, 1) - 1) ** 2, 0, 1))
    ring = [(cx + R * math.cos(a), cy + R * math.sin(a)) for a in np.linspace(0, 6.28, 24)]
    tf_mass = flora.radial(cx, cy, R, t0, dur)
    hibkit.soft_shadow(cv, ring, tf_mass, 0.22 * R, 0.55)
    Rm = 0.8 * R                                   # the inner mass stays well inside the rim florets
    disc = lambda u: Rm * np.sqrt(np.clip(1 - (2 * np.clip(u, 0, 1) - 1) ** 2, 0, 1))
    base = sepal_colour(soil)
    under = base * 0.2
    ns = rng.uniform(0, 6.3, 4)

    def mass_z(U, V, S):   # deeper florets: a lumpy, matte mass, not a smooth ball
        bumps = np.sin(U * 70 + ns[0]) * np.sin(V * 55 + ns[1]) + 0.6 * np.sin(U * 31 - V * 40 + ns[2])
        return Rm * 0.35 * np.sqrt(np.clip(1 - (2 * U - 1) ** 2 - V * V, 0, 1)) + 0.012 * R * bumps

    flora.lamina(cv, cx - Rm, cy, 0.0, 2 * Rm, disc, mass_z,          # the inner mass seen between florets
                 lambda U, V, S: under * (0.6 + 0.5 * (0.5 + 0.5 * np.sin(U * 70 + ns[0]) * np.sin(V * 55 + ns[1])))[..., None],
                 t=tf_mass, gloss=0.0, sss=0.1)
    order = np.arange(n)
    ga = rng.uniform(0, 2 * math.pi)
    gdir, grad = (math.cos(ga), math.sin(ga)), rng.uniform(0.05, 0.16)
    world = (Rot @ pts.T).T
    vis = world[:, 2] > -0.4                  # florets just past the limb stick out, tilted and foreshortened
    for i in np.argsort(world[:, 2]):          # paint back to front; time from the model's order
        if not vis[i]:
            continue
        p = world[i]
        th = math.acos(np.clip(pts[i, 2], -1, 1))
        age = order[i] / n                      # 0 = first formed (crown) .. 1 = last (rim)
        c = soil + grad * (p[0] * gdir[0] + p[1] * gdir[1]) + rng.normal(0, 0.025)   # smooth across the head
        colr = sepal_colour(c)
        colr = mix(colr, YOUNG, max(0.0, 0.32 - age * 1.4) * rng.uniform(0.6, 1.0))   # young crown florets
        colr = colr * rng.uniform(0.8, 0.95)
        depth = 0.25 + 0.75 * float(np.clip(p[2], 0, 1)) ** 0.6
        floret(cv, rng, cx + R * p[0], cy + R * p[1], p, size * (1 - 0.15 * age), t0 + dur * 0.85 * age,
               0.07, colr, depth)
    for _ in range(int(rng.integers(8, 16))):   # loose florets on long pedicels at the rim
        a = rng.uniform(0, 2 * math.pi)
        r = R * rng.uniform(1.0, 1.12)
        nrm = np.array([math.cos(a), math.sin(a), rng.uniform(0.25, 0.8)])
        nrm /= np.linalg.norm(nrm)
        colr = sepal_colour(soil + grad * (math.cos(a) * gdir[0] + math.sin(a) * gdir[1]) + rng.normal(0, 0.03)) * rng.uniform(0.8, 0.95)
        floret(cv, rng, cx + r * math.cos(a), cy + r * math.sin(a), nrm, size * rng.uniform(0.8, 0.95),
               t0 + dur * rng.uniform(0.85, 0.98), 0.07, colr, 0.75)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    flora.backdrop(cv, rng, hexc("060b08"), hexc("131f17"), hexc("2a4227"))
    fill = flora.fill_points(rng, cv.w, cv.h, 190 * SS)
    for i, (x, y) in enumerate(fill):   # later-painted (in front) leaves come first: covered ones never show
        ln = rng.uniform(200, 290) * SS
        hibkit.leaf(cv, rng, x, y, rng.uniform(0, 2 * math.pi), ln, ln * rng.uniform(0.32, 0.4),
                    0.02 + 0.18 * (1 - i / len(fill)), 0.14, hexc("2c5a24") * rng.uniform(0.8, 1.15),
                    serrate=1.2, teeth=22, gloss=0.4)
    soil = rng.uniform(0.3, 0.7)                 # mean aluminium available to the roots
    heads = []
    for _ in range(3000):
        if len(heads) >= 6:
            break
        R = rng.uniform(0.3, 0.42) * cv.h
        x, y = rng.uniform(0.0, 1.0) * cv.w, rng.uniform(0.0, 1.0) * cv.h
        if all(math.hypot(x - a, y - b) > 0.85 * (R + r) for a, b, r in heads):
            heads.append((x, y, R))
    for i, (x, y, R) in enumerate(sorted(heads, key=lambda h: h[2])):
        t0 = 0.15 + 0.3 * rng.random()
        head(cv, rng, x, y, R, t0, 0.5, float(np.clip(soil + rng.normal(0, 0.12), 0, 1)))
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.12, 0.85)
    return cv.finish()
