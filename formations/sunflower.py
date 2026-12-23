"""Sunflower look-dev: a sunflower head filling much of the frame, with neighbour heads and leaves.

Florets: Douady & Couder (1992) iterative primordium placement (bloom.douady_couder): each new
primordium forms where its neighbours crowd it least, and the golden divergence and Fibonacci
parastichies emerge by themselves (G falls as the head enlarges). Radii by Vogel (1979):
r = c sqrt(n). Reveal = the plant's development, each organ out of its own base (art.organ): the
leaves unfold from their petioles; the capitulum swells as a closed bud of green phyllaries
(bloom.bud) that covers the whole disc; the ray florets unfurl from the disc's rim, base to tip;
then the disc florets open centripetally, rim to centre (anthesis), over the green bud, toward
the green-gold centre. The disc is never empty: before its florets open it is the bud.
Randomized per render: head size and place, c, the G schedule's end (parastichy numbers), petal
count (34 or 55) and shape, palette, neighbours, leaves, light (art.L).
"""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix
from bloom import bud, memo, douady_couder, petal_outline, petal_shader, velvet
from leaf import paint_leaf

TURNS = [0, -18, 22]    # golden -> lemon ('Lemon Queen') -> orange-bronze ('Autumn Beauty')
LAST_GBUFFER = None
PHYLLARIES = (hexc("16300f"), hexc("4f7a2a"), hexc("86a457"))   # bud bracts: dark, light, vein


def floret(cv, x, y, rad, ang, col, open_k, t0, depth, shift):
    """One disc floret: a domed pad, a pollen star on top once open (outer florets)."""
    pts = [(x + rad * math.cos(ang + k * math.pi / 3), y + rad * math.sin(ang + k * math.pi / 3)) for k in range(6)]
    tf = memo(art.organ(x, y + rad, x, y - rad, t0, 0.03, width=rad))   # a floret opens as one small organ

    def shade(X, Y):
        dx, dy = (X - x) / rad, (Y - y) / rad
        d2 = np.clip(dx * dx + dy * dy, 0, 1)
        nz = np.sqrt(1 - 0.85 * d2)
        nrm = np.dstack([dx * 0.8, dy * 0.8, nz])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        lam = np.clip(nrm @ art.L, 0, 1)
        sp = np.clip(nrm @ art.half_vector(), 0, 1) ** 25 * 0.12
        alb = np.asarray(col) * (1 - 0.35 * d2)[..., None]
        if open_k > 0:   # the open floret's yellow anther tube and pollen
            star = np.clip(1 - d2 * 3.5, 0, 1) * open_k
            alb = mix(alb, hexc("e8b923"), star)
        lit = (alb * (0.2 + 0.9 * lam)[..., None] + sp[..., None]) * depth
        return np.clip(lit, 0, 1), 1.0, alb, nrm, 0.12

    cv.poly(pts, shade, t=tf, shift=shift)


def head(cv, rng, cx, cy, R, th, depth, t0, t1, palette, n_petals, petal_len):
    """One capitulum of radius R (disc) at (cx, cy) from D&C angles th (formation order)."""
    N = len(th)
    c = R / math.sqrt(N)
    fr = 1.02 * c
    petal_a, petal_b, disc_out, disc_mid, disc_in = palette
    span = t1 - t0
    # the closed bud: green phyllaries over the whole disc, swelling from the apex outward; the
    # outermost ring ends at the rim (anything past it is one layer too many under the petals)
    bud(cv, rng, cx, cy, R, t0, 0.22 * span, PHYLLARIES, depth=depth,
        rings=((1.0, 21), (0.8, 13), (0.56, 8), (0.34, 5)))
    # ray florets: the first primordia, two whorls, each unfurling from its base at the rim
    t_open = t0 + 0.24 * span
    for layer in (1, 0):
        for k in range(layer, n_petals * 2, 2):
            a = th[k % N] + rng.normal(0, 0.04)
            bx, by = cx + R * 0.93 * math.cos(a), cy + R * 0.93 * math.sin(a)
            L = petal_len * rng.uniform(0.85, 1.1) * (0.92 if layer else 1.0)
            Wd = 2 * math.pi * R / n_petals * rng.uniform(1.05, 1.35)
            pts = petal_outline(bx, by, a, L, Wd, tip=0.55, base_w=0.3)
            sh = petal_shader(bx, by, a, L, Wd, petal_b, petal_a, cup=0.45, vein_k=30, gloss=0.08,
                              glow=0.6, depth=depth * (0.85 if layer else 1.0))
            ts = t_open + span * 0.2 * (k / (2 * n_petals))
            tf = memo(art.organ(bx, by, bx + L * math.cos(a), by + L * math.sin(a), ts, span * 0.16, width=0.5 * Wd))
            # no cast shadow here: at the rim leaf + bud + two whorls + floret already fill the
            # canvas's under-stack, and each neighbour's shadow would be one more layer (dark holes)
            cv.poly(pts, sh, t=tf)
    # disc florets open rim to centre (anthesis); the receptacle between them darkens just ahead
    t_f = lambda q: t0 + span * (0.5 + 0.48 * (1 - q * q))
    disc = [(cx + 0.96 * R * math.cos(a), cy + 0.96 * R * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 90, endpoint=False)]
    def rec(X, Y):
        q = np.clip(np.hypot(X - cx, Y - cy) / R, 0, 1)
        alb = mix(disc_in * 0.5, disc_mid * 0.6, np.clip(q * 1.6, 0, 1))
        nrm = np.dstack([(X - cx) / R * 0.3, (Y - cy) / R * 0.3, np.ones_like(q)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        lam = np.clip(nrm @ art.L, 0, 1)
        return np.clip(alb * (0.3 + 0.7 * lam)[..., None] * depth, 0, 1), 1.0, alb, nrm, 0.05
    rec_t = memo(lambda X, Y: (t_f(np.clip(np.hypot(X - cx, Y - cy) / R, 0, 1)) - 0.012).astype(np.float32))
    cv.poly(disc, rec, t=rec_t, shift=0.3)
    for k in range(N):
        n = N - k                                  # Vogel: the oldest are outermost
        r = c * math.sqrt(n)
        x, y = cx + r * math.cos(th[k]), cy + r * math.sin(th[k])
        q = r / R
        col = mix(disc_in, disc_mid, np.clip((q - 0.15) / 0.35, 0, 1))
        col = mix(col, disc_out, np.clip((q - 0.7) / 0.3, 0, 1))
        open_k = float(np.clip((q - 0.62) / 0.25, 0, 1)) * (1.0 if rng.random() < 0.85 else 0.3)
        floret(cv, x, y, fr * (0.75 + 0.35 * q), th[k] + math.pi / 6, col, open_k,
               float(t_f(q)), depth, 0.35)


def leaf(cv, rng, bx, by, ang, length, width, t0):
    """Sunflower foliage: leaf.paint_leaf (Runions venation), coarse veins, broad and dark; it
    unfolds from its petiole first and never takes part in a burst."""
    greens = (hexc("1a3a14"), hexc("4a7a26"), hexc("90ac5a"))
    paint_leaf(cv, rng, bx, by, ang, length, width, t0, 0.22, 0.75, greens, coarse=2.2, shift=0.0, growth="organ")


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    velvet(cv, rng, "050705", "1a2a14")
    cv.base()
    palettes = [
        (hexc("ffc61a"), hexc("e07f05"), hexc("4a2a0c"), hexc("2a1406"), hexc("8f9a2c")),
        (hexc("ffd43b"), hexc("f29a0d"), hexc("5b3410"), hexc("24110a"), hexc("a4a838")),
        (hexc("ffb703"), hexc("c75c04"), hexc("3d200a"), hexc("1d0d05"), hexc("7d8f2a")),
    ]
    pal = palettes[int(rng.integers(len(palettes)))]
    # leaves first (behind), toward the corners
    for _ in range(int(rng.integers(6, 9))):
        side = rng.choice([-1, 1])
        bx = w * (0.5 + side * rng.uniform(0.25, 0.55))
        by = h * rng.uniform(0.55, 1.1)
        ang = math.atan2(-rng.uniform(0.2, 1.0), side * rng.uniform(0.3, 1.0))
        leaf(cv, rng, bx, by, ang, rng.uniform(0.45, 0.7) * h, rng.uniform(0.3, 0.45) * h, rng.uniform(0.0, 0.06))
    n_main = int(rng.integers(900, 1200))
    th, div, g_end = douady_couder(rng, n_main)
    # neighbour heads, smaller and dimmer, partly off the frame
    sides = [rng.uniform(-0.06, 0.1), rng.uniform(0.9, 1.06)]
    if rng.random() < 0.6:
        sides.append(rng.choice([rng.uniform(0.0, 0.15), rng.uniform(0.85, 1.0)]))
    for fx in sides:   # neighbours on both sides
        nx_ = w * fx
        ny_ = h * rng.uniform(0.05, 0.95)
        Rn = h * rng.uniform(0.14, 0.22)
        sub = th[: int(n_main * rng.uniform(0.35, 0.55))]
        head(cv, rng, nx_, ny_, Rn, sub, 0.6, 0.06, 0.8, pal, 34, Rn * rng.uniform(0.6, 0.8))
    R = h * rng.uniform(0.29, 0.35)
    cx, cy = w * rng.uniform(0.4, 0.6), h * rng.uniform(0.45, 0.55)
    head(cv, rng, cx, cy, R, th, 1.0, 0.1, 0.98, pal, int(rng.choice([34, 55])), R * rng.uniform(0.62, 0.85))
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.2, 0.7)
    return cv.finish()
