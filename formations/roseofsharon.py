"""Rose of Sharon (Hibiscus syriacus) look-dev: leafy flowering branches filling the frame.

Shoot growth: each branch elongates from its base and lays down nodes at a constant plastochron,
the leaves at 2/5 phyllotaxis (divergence 144 deg; Douady & Couder 1992, PRL 68:2098, phyllotaxis
as a self-organized growth process: each new primordium appears where the older ones inhibit
least, which settles at Fibonacci divergences). Seen from above, a leaf's side and foreshortening
follow its divergence angle. Flowers open in the axils from the base up (acropetally), younger
nodes carry buds. Petals: five, contorted, with gently ruffled margins by edge growth (Liang &
Mahadevan 2011, PNAS 108:5516; hibkit.ruffle), a crimson eye with fine crimson rays, the short
staminal column. Randomized per seed: branch paths, plastochron, which nodes flower, ruffle
strain and length, the cultivar colour (lavender, pink or white), light.
"""

import math

import numpy as np

import flora
import hibkit
from art import SS, Canvas, hexc

TURNS = [0, 45, -22]   # YIQ turns: lavender -> blue-violet ('Blue Bird'), pink -> lavender, red eye -> purple eye;
                       # lavender -> orchid pink ('Aphrodite'), pink -> rose-red ('Lucy'), red eye -> scarlet
LAST_GBUFFER = None

CULTIVARS = [   # (petal, edge, vein, eye), weight
    ((hexc("a990d6"), hexc("cdbdf0"), hexc("8a6cc0"), hexc("8a0a34")), 0.55),   # lavender
    ((hexc("e09ac2"), hexc("f4c6de"), hexc("c278a6"), hexc("a00c3a")), 0.25),   # pink
    ((hexc("ece8ee"), hexc("fbf9fb"), hexc("d6d0dc"), hexc("a2102e")), 0.20),   # white, red eye
]
GOLDEN = math.radians(144.0)   # 2/5 phyllotaxis


def branch_path(rng, w, h):
    """A gently curving shoot entering from one edge and crossing the frame."""
    side = rng.integers(4)
    if side == 0:
        p0 = (rng.uniform(0, w), h + 40 * SS)
    elif side == 1:
        p0 = (-40 * SS, rng.uniform(0.3, 1.0) * h)
    elif side == 2:
        p0 = (w + 40 * SS, rng.uniform(0.3, 1.0) * h)
    else:
        p0 = (rng.uniform(0, w), -40 * SS)
    tgt = (rng.uniform(0.25, 0.75) * w, rng.uniform(0.25, 0.75) * h)
    a = math.atan2(tgt[1] - p0[1], tgt[0] - p0[0])
    length = rng.uniform(0.75, 1.05) * math.hypot(w, h)
    bend = rng.normal(0, 0.0006 / SS)
    pts, x, y = [], p0[0], p0[1]
    step = 14 * SS
    for _ in range(int(length / step)):
        pts.append((x, y))
        a += bend * step + rng.normal(0, 0.012)
        x, y = x + math.cos(a) * step, y + math.sin(a) * step
    return pts


def flower(cv, rng, x, y, R, t0, pal, eps0, ell_f):
    p = dict(zip(("petal", "edge", "vein", "eye"), pal))
    # the closed bud from above (calyx lobes over the furled petals, the epicalyx round it), which
    # the five petals then cover as they unfurl from the centre
    flora.closed_bud(cv, rng, x, y, 0.27 * R, hexc("4d7a36"), t0 - 0.13, 0.06, n=5, twist=0.15,
                     peek=p["petal"] * 0.92, open_=0.3, tips=0.2, bracts=(int(rng.integers(6, 9)), 0.4))
    phi0 = rng.uniform(0, 2 * math.pi)
    spin = rng.choice([-1, 1])
    # the petal painted last (on top) opens first: where petals overlap, the covered one never
    # shows, so the kit's 4-deep under-stack keeps bud and leaf (else they fall off: black holes)
    for k in range(5):
        a = phi0 + spin * k * 2 * math.pi / 5 + rng.normal(0, 0.07)
        ln = R * rng.uniform(0.9, 1.05)
        hibkit.petal(cv, rng, x + math.cos(a) * 0.05 * R, y + math.sin(a) * 0.05 * R, a, ln,
                     R * rng.uniform(0.48, 0.56), t0 + 0.02 * (4 - k), 0.13, p, eps0, ell_f * ln,
                     eye=rng.uniform(0.17, 0.23), rays=(int(rng.integers(9, 13)), rng.uniform(0.45, 0.6)),
                     cup=0.14, shadow=(0.07 * R, 0.45))
    hibkit.column(cv, rng, x, y, rng.uniform(0, 2 * math.pi), R * rng.uniform(0.32, 0.42), R * 0.045,
                  t0 + 0.11, 0.08, mix_white(p["petal"]), hexc("f3e6a8"), hexc("f0eadc"), n_anthers=22)


def bud(cv, rng, *args):
    hibkit.bud(cv, rng, *args)


def mix_white(c):
    return 0.55 * c + 0.45 * np.ones(3, np.float32)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    flora.backdrop(cv, rng, hexc("060b08"), hexc("141f18"), hexc("2a4127"))
    pal = CULTIVARS[int(rng.choice(len(CULTIVARS), p=[c[1] for c in CULTIVARS]))][0]
    eps0 = rng.uniform(0.03, 0.08)
    ell_f = rng.uniform(0.06, 0.1)
    green = hexc("2a5424")
    # loose leaves from shoots behind, so the frame is full
    fill = flora.fill_points(rng, cv.w, cv.h, 150 * SS)
    for i, (x, y) in enumerate(fill):   # later-painted (in front) leaves come first: covered ones never show
        ln = rng.uniform(150, 215) * SS
        hibkit.leaf(cv, rng, x, y, rng.uniform(0, 2 * math.pi), ln, ln * 0.36, 0.12 * (1 - i / len(fill)),
                    0.12, green * rng.uniform(0.6, 0.85), lobes=0.8, serrate=1.6, teeth=9, gloss=0.25)
    n_br = int(rng.integers(3, 5))
    blooms = []   # flowers and buds go on after ALL the foliage: a later leaf's shadow fringe over an
                  # earlier flower would otherwise show the petal early, as a white halo round the leaf
    for b in range(n_br):
        pts = branch_path(rng, cv.w, cv.h)
        t0b, spanb = 0.04 + 0.06 * b / n_br, 0.42
        plast = rng.uniform(95, 135) * SS            # internode length (plastochron x elongation)
        p = np.asarray(pts)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        tot = cum[-1]
        nodes = []
        s, i = rng.uniform(0.3, 1.0) * plast, 0
        while s < tot - 0.3 * plast:
            k = int(np.searchsorted(cum, s))
            k = min(max(k, 1), len(p) - 1)
            nodes.append((s / tot, p[k], math.atan2(p[k, 1] - p[k - 1, 1], p[k, 0] - p[k - 1, 0]), i * GOLDEN))
            s += plast * rng.uniform(0.85, 1.15)
            i += 1
        behind = [n for n in nodes if math.cos(n[3]) < 0]
        front = [n for n in nodes if math.cos(n[3]) >= 0]

        def node_leaf(n):
            u, q, a, div = n
            side = 1 if math.sin(div) >= 0 else -1
            fore = 0.45 + 0.55 * abs(math.sin(div))     # foreshortened toward/away from the viewer
            ln = rng.uniform(120, 170) * SS * (1.05 - 0.35 * u) * fore
            la = a + side * rng.uniform(0.7, 1.0)
            hibkit.leaf(cv, rng, q[0], q[1], la, ln, ln * 0.4 / max(fore, 0.6), t0b + spanb * u + 0.02, 0.12,
                        green * rng.uniform(0.85, 1.1), lobes=0.8, serrate=1.6, teeth=9, gloss=0.3)
            return side, la

        for n in behind:
            node_leaf(n)
        hibkit.stem(cv, pts, 9 * SS, 3.5 * SS, t0b, spanb, hexc("6f8a4a"), hexc("6b5a48"))
        for n in front:
            node_leaf(n)
        for n in nodes:   # axillary flowers (older nodes) and buds (younger ones)
            u, q, a, div = n
            side = 1 if math.sin(div) >= 0 else -1
            fa = a + side * rng.uniform(0.3, 0.6)
            off = rng.uniform(25, 45) * SS
            fx, fy = q[0] + math.cos(fa) * off, q[1] + math.sin(fa) * off
            if u < 0.8 and rng.random() < 0.7:
                R = rng.uniform(68, 92) * SS
                blooms.append((flower, (fx, fy, R, 0.38 + 0.45 * u + rng.normal(0, 0.02), pal, eps0, ell_f)))
            elif rng.random() < 0.8:
                ln = rng.uniform(32, 48) * SS
                blooms.append((bud, (q[0], q[1], fa, ln, ln * 0.34, t0b + spanb * u + 0.05, 0.1, pal[0], hexc("4d7a36"))))
    for fn, args in blooms:
        fn(cv, rng, *args)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.15, 0.85)
    return cv.finish()
