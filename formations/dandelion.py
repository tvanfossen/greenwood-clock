"""Dandelion look-dev: dandelion clocks glowing against a dusk sky, with a flower head or two.

Seed head: the achenes sit on the receptacle in the order the florets formed - Douady & Couder
(1992) iterative primordia (bloom.douady_couder) for the angles, laid on the sphere at equal-area
latitudes (the spherical form of Vogel's r = c sqrt(n)). Each achene carries a straight beak and,
at its end, the pappus: about 100 bristles radiating as an open umbrella (Cummins et al. 2018,
Nature 562, 414 - the pappus is a highly porous disc, porosity ~0.92, whose bristles hold a
separated vortex ring in flight). Neighbouring pappi interlock into the sphere. Reveal = the
plant's development: the scape grows up from the ground, the closed involucre (green bracts) forms
at its top, then the clock opens radially from the receptacle: each beak grows out, then each
pappus's bristles grow out from the beak's end (never a whole fan at once: no polygon shards).
Yellow heads: the closed bud (bloom.bud), then the ligules open from the tight centre outward,
each from its base (art.organ). Lone seeds aloft (drift) are an open parasol of fine bristles.
The sky and grasses are the backdrop (before cv.base()); a burst recolours only the flowers.
Per render: clock count, sizes, tilts, seeds lost to the wind, drifting seeds, bristle count and
opening angle, sky, light (art.L).
"""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import art
from art import SS, Canvas, hexc, mix, noise
from bloom import blur, bud, douady_couder, memo, petal_outline, petal_shader, strip_coords

TURNS = [0, 28, 55]   # yellow -> orange (Agoseris aurantiaca, 'orange dandelion') -> pink
                      # (Taraxacum pseudoroseum, pink dandelion); the white clocks stay white
LAST_GBUFFER = None
GREENS = (hexc("1e3616"), hexc("5b7f36"), hexc("8faa62"))   # involucral bracts: dark, light, vein


def sky(cv, rng):
    """Dusk: indigo overhead to a warm glow low on the side the light comes from; meadow grasses
    in silhouette along the bottom."""
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    lxy = max(1e-3, math.hypot(art.L[0], art.L[1]))
    sx = w * (0.5 + 0.38 * art.L[0] / lxy)
    sy = h * rng.uniform(0.72, 0.9)
    v = np.clip(Y / h, 0, 1)
    col = mix(hexc("070a1f"), hexc("2a1f4a"), np.clip(v * 1.3, 0, 1))
    col = mix(col, hexc("8a4a52"), np.clip((v - 0.45) / 0.45, 0, 1) ** 1.5)
    d = np.hypot((X - sx) / w, (Y - sy) / h)
    sun = np.exp(-d * d / 0.05)
    col = col + hexc("ffb060") * (0.55 * sun)[..., None] + hexc("ffe0a0") * (0.5 * np.exp(-d * d / 0.004))[..., None]
    haze = noise(rng, w, h, 200 * SS)
    col = col * (0.9 + 0.2 * haze)[..., None]
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.a[:] = 1.0
    cv.alb[:] = np.clip(col, 0, 1)
    cv.gl[:] = 0.0
    cv.m[:] = 1.0
    cv.t[:] = 0.0
    # grasses: dark blades leaning in the evening air, rim-lit toward the sun
    im = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(im)
    for _ in range(int(rng.integers(160, 240))):
        x = rng.uniform(-0.05, 1.05) * w
        top = h * rng.uniform(0.62, 0.95)
        lean = rng.normal(0, 0.12) * h
        bw = rng.uniform(1.5, 4.5) * SS
        pts = [(x - bw, h), (x + bw, h), (x + lean, top)]
        dr.polygon(pts, fill=int(rng.uniform(160, 255)))
    g = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2 * SS)), np.float32) / 255.0
    grass = mix(hexc("05070a"), hexc("1a1c14"), 0.3) + hexc("ff9a50") * (0.18 * sun)[..., None]
    cv.rgb[:] = mix(cv.rgb, grass, g)
    cv.alb[:] = mix(cv.alb, grass, g)
    return sx, sy


def grown_lines(segs, x0, y0, W, H):
    """Rasterise organ lines that GROW: segs = (t_start, t_end, ax, ay, bx, by, brightness, width);
    each line is cut into short pieces with times rising from its base (a) to its tip (b), so a
    bristle or beak is revealed from where it is attached outward. Returns (brightness, time)."""
    lum = Image.new("F", (W, H), 0.0)
    tim = Image.new("F", (W, H), 9.0)
    dl, dt = ImageDraw.Draw(lum), ImageDraw.Draw(tim)
    pieces = []
    for ta, tb, ax, ay, bx, by, br, wd in segs:
        n = 4
        for j in range(n):
            f0, f1 = j / n, (j + 1) / n
            pieces.append((ta + (tb - ta) * f0, ax + (bx - ax) * f0 - x0, ay + (by - ay) * f0 - y0,
                           ax + (bx - ax) * f1 - x0, ay + (by - ay) * f1 - y0, br * (1 - 0.35 * f1), wd))
    for tt, px0, py0, px1, py1, br, wd in sorted(pieces, key=lambda q: -q[0]):   # earliest time wins
        dl.line([(px0, py0), (px1, py1)], fill=float(br), width=wd)
        dt.line([(px0, py0), (px1, py1)], fill=float(tt), width=wd + 2)
    return np.asarray(lum, np.float32), np.asarray(tim, np.float32)


def involucre(cv, rng, cx, cy, r, depth, t0, span):
    """The closed involucre at the top of the scape: green bracts wrapped into a pointed bud,
    growing up out of the stalk (art.organ, base -> tip); under the clock it is its base."""
    bxp, byp = cx, cy + 0.9 * r
    tf = memo(art.organ(bxp, byp, cx, cy - 1.1 * r, t0, span, width=0.8 * r))
    g_dark, g_light, _ = GREENS
    for j in range(5):
        off = (j - 2) * 0.32 * r
        ang = -math.pi / 2 + (j - 2) * 0.12
        L = 2.0 * r * rng.uniform(0.92, 1.05)
        Wd = 0.75 * r
        pts = petal_outline(bxp + off * 0.35, byp, ang, L, Wd, tip=0.9, base_w=0.6)
        sh = petal_shader(bxp + off * 0.35, byp, ang, L, Wd, g_dark, g_light, cup=0.7, vein_k=14,
                          gloss=0.2, glow=0.3, depth=depth * (0.8 + 0.2 * (1 - abs(j - 2) / 2)), ao=0.3)
        cv.poly(pts, sh, t=tf, shift=0.0)


def clock(cv, rng, cx, cy, R, depth, t0, t1, sun):
    """One seed head (a 'clock') centred at (cx, cy), outer radius about R (canvas px)."""
    n = int(rng.integers(140, 210))
    th, div, G = douady_couder(rng, n, g_end=rng.uniform(0.03, 0.07))
    span = t1 - t0
    involucre(cv, rng, cx, cy + 0.04 * R, 0.13 * R, depth, t0, 0.15 * span)
    # head axis: the stalk below, tipped toward or away from us
    A = np.array([rng.normal(0, 0.25), -1.0, rng.uniform(-0.4, 0.6)])
    A /= np.linalg.norm(A)
    e1 = np.cross(A, [0.0, 0.0, 1.0])
    e1 /= np.linalg.norm(e1) + 1e-9
    e2 = np.cross(A, e1)
    k = np.arange(n)
    z = 1 - 1.75 * (k + 0.5) / n                 # equal-area latitudes; the bottom cap holds the stalk
    rho = np.sqrt(np.clip(1 - z * z, 0, 1))
    D = (np.outer(rho * np.cos(th), e1) + np.outer(rho * np.sin(th), e2) + np.outer(z, A))
    keep = rng.random(n) > rng.choice([0.0, 0.0, 0.15, 0.4])   # some clocks have lost seeds to the wind
    if not keep.any():
        keep[:] = True
    r0, rbk = 0.09 * R, 0.6 * R                  # receptacle, beak end (pappus centre)
    ell = 0.42 * R                               # bristle length
    beta = math.radians(rng.uniform(55, 75))     # umbrella opening from the beak axis
    nb = int(rng.integers(90, 111))              # ~100 bristles a pappus
    t_rec = t0 + 0.17 * span
    # the receptacle: a small domed brown knob, achene pits
    rec = [(cx + r0 * 0.9 * math.cos(q), cy + r0 * 0.9 * math.sin(q)) for q in np.linspace(0, 2 * math.pi, 40, endpoint=False)]
    def rs(Xa, Ya):
        dx, dy = (Xa - cx) / (r0 * 0.9), (Ya - cy) / (r0 * 0.9)
        nz = np.sqrt(np.clip(1 - dx * dx - dy * dy, 0.05, 1))
        nn = np.dstack([dx, dy, nz])
        lam = np.clip(nn @ art.L, 0, 1)
        alb = hexc("b09a70") * np.ones_like(dx)[..., None]
        return np.clip(alb * (0.2 + 0.8 * lam)[..., None] * depth, 0, 1), 1.0, alb, nn, 0.1
    cv.poly(rec, rs, t=memo(lambda Xa, Ya: (t_rec + 0.03 * np.clip(np.hypot(Xa - cx, Ya - cy) / r0, 0, 1)).astype(np.float32)), shift=0.0)
    pad = int(R * 1.3)
    x0, y0 = max(0, int(cx - pad)), max(0, int(cy - pad))
    x1, y1 = min(cv.w, int(cx + pad)), min(cv.h, int(cy + pad))
    if x1 <= x0 or y1 <= y0:
        return
    W, H = x1 - x0, y1 - y0
    sdir = np.array([sun[0] - cx, sun[1] - cy])
    sdir /= np.linalg.norm(sdir) + 1e-6
    segs = []   # (t_start, t_end, x0, y0, x1, y1, brightness, width): every line grows from its base
    for i in np.nonzero(keep)[0]:
        d = D[i]
        lag = 0.12 * i / n                        # the receptacle's florets matured in order
        a = (cx + r0 * d[0], cy + r0 * d[1])
        b = (cx + rbk * d[0], cy + rbk * d[1])
        tb0 = t0 + span * (0.22 + lag)
        tb1 = tb0 + 0.1 * span                    # the beak lengthens
        segs.append((tb0, tb1, a[0], a[1], b[0], b[1], 0.35 + 0.2 * (1 - abs(d[2])), 1))
        u = np.cross(d, [0.3, 0.5, 0.8])
        u /= np.linalg.norm(u) + 1e-9
        vv = np.cross(d, u)
        phi = rng.uniform(0, 2 * math.pi) + np.arange(nb) * 2 * math.pi / nb + rng.normal(0, 0.04, nb)
        F = math.cos(beta) * d[None, :] + math.sin(beta) * (np.cos(phi)[:, None] * u + np.sin(phi)[:, None] * vv)
        L_ = ell * rng.uniform(0.9, 1.1, nb)
        tip = np.array([b[0], b[1]])[None, :] + (L_[:, None] * F[:, :2])
        fwd = np.clip(F[:, :2] @ sdir, 0, 1)
        br = (0.3 + 0.35 * (1 - np.abs(F[:, 2])) + 0.55 * fwd) * (0.75 if d[2] < -0.2 else 1.0)
        ts0 = tb1 + span * 0.18 * rng.uniform(0.0, 1.0)     # the pappus spreads once its beak is out
        ts1 = ts0 + span * rng.uniform(0.14, 0.2, nb)
        for j in range(nb):
            segs.append((ts0, float(ts1[j]), b[0], b[1], tip[j, 0], tip[j, 1], float(br[j]), 1))
    I, tm = grown_lines(segs, x0, y0, W, H)
    halo = blur(np.clip(I, 0, 1), 2.2 * SS)
    glowm = np.clip(I * 0.85 + halo * 0.55, 0, 1)
    tm = np.asarray(Image.fromarray(tm).filter(ImageFilter.MinFilter(7)), np.float32)
    tm = np.where(tm < 8, tm, t1)
    X, Y = cv.grid(x0, y0, x1, y1)
    side = np.clip(0.5 + 0.5 * ((X - cx) * sdir[0] + (Y - cy) * sdir[1]) / R, 0, 1)
    col = mix(hexc("e8e4f0"), hexc("ffe2b0"), side)          # sky-cool on the shadow side, sun-warm on the lit
    lit = np.clip(col * (0.4 + 0.5 * glowm)[..., None] * depth, 0, 1)
    nrm = np.dstack([(X - cx) / R * 0.6, (Y - cy) / R * 0.6, np.ones_like(X)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    tf = memo(lambda Xa, Ya, tm=tm: tm)
    cv.paint(x0, y0, x1, y1, glowm * 0.95, lambda Xa, Ya: (lit, 1.0, col, nrm, 0.3), t=tf, shift=0.0)


def stalk(cv, rng, x_top, y_top, R, depth, t0):
    """The hollow scape: a pale green tube curving from the frame's foot up to the head."""
    h = cv.h
    xb = x_top + rng.normal(0, 0.12) * cv.w
    s = np.linspace(0, 1, 26)
    bend = rng.normal(0, 0.08) * cv.w
    px = xb + (x_top - xb) * s + bend * np.sin(np.pi * s)
    py = (h + 20 * SS) + (y_top - (h + 20 * SS)) * s
    half = np.full_like(s, max(2.5 * SS, 0.035 * R)) * (1 - 0.25 * s)
    got = strip_coords(cv, px, py, half)
    if got is None:
        return
    x0, y0, x1, y1, X, Y, sb, v, mask, tang = got
    cz = np.sqrt(np.clip(1 - v * v, 0.02, 1))
    nrm = np.dstack([-np.sin(tang) * v, np.cos(tang) * v, cz])
    lam = np.clip(nrm @ art.L, 0, 1)
    sp = np.clip(nrm @ art.half_vector(), 0, 1) ** 30 * 0.3
    alb = mix(hexc("3c5a22"), hexc("9ab06a"), np.clip(0.3 + 0.5 * sb, 0, 1))
    lit = np.clip((alb * (0.15 + 0.7 * lam)[..., None] + sp[..., None]) * depth, 0, 1)
    tm = (t0 + 0.12 * sb).astype(np.float32)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (lit, 1.0, alb, nrm, 0.3), t=memo(lambda Xa, Ya, tm=tm: tm), shift=0.0)


def flower(cv, rng, cx, cy, R, depth, t0, t1):
    """A dandelion flower head: the closed bud (green bracts), then the ligulate florets (in
    phyllotaxis, five teeth at each tip) open from the tight centre outward, each from its base."""
    n = int(rng.integers(110, 160))
    th, div, G = douady_couder(rng, n, g_end=rng.uniform(0.03, 0.07))
    c = R / math.sqrt(n)
    span = t1 - t0
    t_open = t0 + 0.3 * span
    pspan = 0.14 * span
    t_last = t1 - pspan
    q_min = math.sqrt(1 / n)
    bud(cv, rng, cx, cy, 0.42 * R, t0, 0.24 * span, GREENS, depth=depth, rings=((1.0, 10), (0.66, 7), (0.4, 4)),
        peek=(hexc("e8a400"), t0 + 0.26 * span))
    for k in range(n):                      # outer painted first; the inner lie over them and open first
        q = math.sqrt((n - k) / n)
        a = th[k] + rng.normal(0, 0.03)
        L = R * (0.28 + 0.7 * q) * rng.uniform(0.9, 1.08)
        Wd = L * rng.uniform(0.18, 0.24)
        r_tip = c * math.sqrt(n - k) + 0.1 * R
        r_b = max(0.0, r_tip - L)
        bx, by = cx + r_b * math.cos(a), cy + r_b * math.sin(a)
        pts = petal_outline(bx, by, a, L, Wd, tip=0.15, base_w=0.5, notch=0.35)
        col_b = mix(hexc("d98a00"), hexc("ffc81a"), q)
        sh = petal_shader(bx, by, a, L, Wd, col_b, hexc("ffe14a"), cup=0.3, vein_k=30, gloss=0.08,
                          glow=0.6, depth=depth * (0.6 + 0.4 * q), ao=0.5)
        ts = t_open + (t_last - t_open) * (q - q_min) / (1 - q_min)
        tf = memo(art.organ(bx, by, bx + L * math.cos(a), by + L * math.sin(a), ts, pspan, width=0.5 * Wd))
        cv.poly(pts, sh, t=tf)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    sun = sky(cv, rng)
    cv.base()
    heads = []
    nclk = int(rng.integers(3, 6))
    for i in range(nclk):
        big = i == nclk - 1
        R = h * (rng.uniform(0.3, 0.36) if big else rng.uniform(0.13, 0.24))
        cx = w * ((i + rng.uniform(0.2, 0.8)) / nclk)
        cy = h * (rng.uniform(0.35, 0.55) if big else rng.uniform(0.18, 0.6))
        heads.append((0.75 + 0.25 * big, "clock", cx, cy, R))
    for _ in range(int(rng.integers(2, 4))):     # the flowers carry the burst: big enough to see it
        heads.append((rng.uniform(0.75, 0.95), "flower", w * rng.uniform(0.08, 0.92), h * rng.uniform(0.66, 0.86),
                      h * rng.uniform(0.11, 0.16)))
    for depth, kind, cx, cy, R in sorted(heads, key=lambda q: q[0]):
        t0 = rng.uniform(0.0, 0.15)
        stalk(cv, rng, cx, cy, R, depth, t0)          # the scape grows up first (t0 .. t0 + 0.12)
        if kind == "clock":
            clock(cv, rng, cx, cy, R, depth, t0 + 0.1, rng.uniform(0.85, 0.98), sun)
        else:
            flower(cv, rng, cx, cy, R, depth, t0 + 0.1, rng.uniform(0.75, 0.95))
    # seeds adrift: lone parachutes caught in the evening air
    for _ in range(int(rng.integers(3, 8))):
        cx, cy = w * rng.uniform(0.05, 0.95), h * rng.uniform(0.05, 0.5)
        drift(cv, rng, cx, cy, h * rng.uniform(0.035, 0.06), sun, rng.uniform(0.6, 0.9))
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.4, 0.55)
    return cv.finish()


def drift(cv, rng, cx, cy, r, sun, t):
    """A single seed aloft, seen from the side and a little below or above: the achene (a ribbed
    brown spindle) hangs at the bottom of its long beak; the pappus at the top is an open parasol
    of fine separate bristles (Cummins et al. 2018: a porous disc, bristles turned up ~60-80 deg
    from the beak), not a solid disc. Grows achene -> beak -> bristles out from the beak's end."""
    x0, y0 = max(0, int(cx - 1.6 * r)), max(0, int(cy - 1.4 * r))
    x1, y1 = min(cv.w, int(cx + 1.6 * r)), min(cv.h, int(cy + 2.6 * r))
    if x1 <= x0 or y1 <= y0:
        return
    W, H = x1 - x0, y1 - y0
    tilt = rng.normal(0, 0.3)
    st, ct = math.sin(tilt), math.cos(tilt)
    px, py = cx, cy                                            # the pappus centre (beak top)
    ax, ay = cx + st * 1.5 * r, cy + ct * 1.5 * r              # beak foot = achene top
    el = rng.uniform(0.15, 0.4) * rng.choice([-1, 1])          # we see the parasol a little from below/above
    beta = math.radians(rng.uniform(62, 80))
    segs = [(t, t + 0.02, ax + st * 0.45 * r, ay + ct * 0.45 * r, ax, ay, 0.45, 3),   # achene
            (t + 0.01, t + 0.04, ax, ay, px, py, 0.5, 1)]                          # beak
    nbr = int(rng.integers(55, 75))
    for j in range(nbr):
        phi = j * 2 * math.pi / nbr + rng.normal(0, 0.05)
        lx = math.sin(beta) * math.cos(phi)                     # parasol frame: up = beak axis
        ly = -math.cos(beta) * math.cos(el) + math.sin(beta) * math.sin(phi) * math.sin(el)
        ln = r * rng.uniform(0.85, 1.1)
        ex, ey = lx * ln, ly * ln
        tx, ty = px + ex * ct + ey * st, py - ex * st + ey * ct
        br = 0.32 + 0.25 * (0.5 + 0.5 * math.sin(phi))         # the near bristles a touch brighter
        segs.append((t + 0.04, t + 0.04 + rng.uniform(0.04, 0.07), px, py, tx, ty, br, 1))
    I, tm = grown_lines(segs, x0, y0, W, H)
    m = np.clip(I + 0.35 * blur(np.clip(I, 0, 1), 1.0 * SS), 0, 1)
    tm = np.asarray(Image.fromarray(tm).filter(ImageFilter.MinFilter(5)), np.float32)
    tm = np.where(tm < 8, tm, t + 0.12)
    X, Y = cv.grid(x0, y0, x1, y1)
    lxy = math.hypot(art.L[0], art.L[1]) + 1e-6
    toward = np.clip(0.5 + 0.5 * ((X - cx) * art.L[0] + (Y - cy) * art.L[1]) / (lxy * r), 0, 1)
    col = mix(hexc("d8d4e4"), hexc("fff0d8"), toward)
    achene = np.clip(1 - np.hypot(X - (ax + st * 0.22 * r), Y - (ay + ct * 0.22 * r)) / (0.3 * r), 0, 1)
    col = mix(col, hexc("6a4a2a"), np.clip(achene * 2, 0, 1))
    nrm = np.array([0.0, 0.0, 1.0], np.float32)
    cv.paint(x0, y0, x1, y1, m * 0.9, lambda X_, Y_: (col, 1.0, col, nrm, 0.2), t=memo(lambda X_, Y_, tm=tm: tm), shift=0.0)
