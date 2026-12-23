"""Shared kit for the flower formations: phyllotaxis, petals, the night-garden background.

Phyllotaxis: Douady & Couder (1992), PRL 68, 2098, "Phyllotaxis as a physical self-organized growth
process". Primordia form one at a time at the edge of the meristem (radius R0), each where the
repulsion from those already there is least (energy sum of d^-3), and all move outward as the
meristem grows (radius times (1 + G) per period). For small G the divergence angle between
successive primordia settles on the golden angle by itself and Fibonacci spirals appear. The
radii are then laid out by Vogel (1979), Math. Biosci. 44, 179: r = c sqrt(n), so the florets
pack a head evenly while keeping the angles the D&C process chose.

Growth (round 6): every organ reveals out of its own base (art.organ, or along its own centreline),
never by hull inflation. bud() is the closed, bract-wrapped stage every head passes through; the
petals painted later cover it. Petal shadows share their petal's time function (one organ).
"""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import art
from art import SS, hexc, mix, noise


def douady_couder(rng, n, g_end=None, g_start=0.6):
    """Angles (radians) of n primordia in the order they formed, by D&C's least-energy rule, with
    G falling slowly from g_start to g_end as the meristem enlarges (D&C: the pattern then stays
    on the Fibonacci branch and the divergence converges on the golden angle).
    Returns (angles, divergence of the last 100 in degrees, g_end)."""
    g_end = g_end if g_end is not None else rng.uniform(0.02, 0.06)
    cand = np.linspace(0, 2 * math.pi, 1440, endpoint=False)
    cc, cs = np.cos(cand)[:, None], np.sin(cand)[:, None]
    th = np.zeros(n)
    rr = np.zeros(n)
    th[0], rr[0] = rng.uniform(0, 2 * math.pi), 1.0
    for i in range(1, n):
        G = g_end + (g_start - g_end) * math.exp(-i / (0.035 * n))
        rr[:i] *= 1 + G
        lo = max(0, i - int(4.0 / G) - 10)          # primordia within a few radii still matter
        t, r = th[lo:i], rr[lo:i]
        dx = cc - r * np.cos(t)
        dy = cs - r * np.sin(t)
        e = np.sum((dx * dx + dy * dy) ** -1.5, axis=1)
        th[i] = cand[int(np.argmin(e))] + rng.normal(0, 0.002)
        rr[i] = 1.0
    d = np.degrees(np.mod(np.diff(th[-100:]), 2 * math.pi))
    d = np.where(d > 180, 360 - d, d)
    return th, float(d.mean()), g_end


def velvet(cv, rng, base_hex="06080a", tint_hex="15241a"):
    """A dark, soft night-garden background lit faintly from L: blurred out-of-focus foliage."""
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    n1 = noise(rng, w, h, 260 * SS)
    n2 = noise(rng, w, h, 90 * SS)
    lxy = max(1e-3, math.hypot(art.L[0], art.L[1]))
    side = np.clip(0.5 + 0.5 * ((X / w - 0.5) * art.L[0] + (Y / h - 0.5) * art.L[1]) / lxy, 0, 1)
    k = np.clip(0.15 + 0.55 * n1 * n2 * 2.2 * (0.4 + 0.6 * side), 0, 1)
    col = mix(hexc(base_hex), hexc(tint_hex), k)
    cv.rgb[:] = col
    cv.a[:] = 1.0
    cv.alb[:] = col
    cv.gl[:] = 0.0
    cv.m[:] = 0.0
    cv.t[:] = 0.0


def petal_outline(bx, by, ang, length, width, tip=0.5, n=28, notch=0.0, base_w=0.25):
    """A petal outline: from its base (bx, by) out along ang; widest a little past the middle."""
    ca, sa = math.cos(ang), math.sin(ang)
    pts_l, pts_r = [], []
    for i in range(n + 1):
        u = i / n
        prof = (math.sin(math.pi * min(1.0, u * 0.95 + 0.05)) ** tip) * (1 - (1 - base_w) * (1 - u) ** 6)
        if notch and u > 0.92:
            prof *= 1 - notch * (u - 0.92) / 0.08
        hw = 0.5 * width * prof
        x, y = bx + ca * length * u, by + sa * length * u
        pts_l.append((x - sa * hw, y + ca * hw))
        pts_r.append((x + sa * hw, y - ca * hw))
    return pts_l + pts_r[::-1]


def petal_shader(bx, by, ang, length, width, col_base, col_tip, cup=0.6, vein_k=26.0, gloss=0.15,
                 glow=0.55, depth=1.0, tint=None, ao=0.0):
    """Shade function for a petal: translucent, cupped across its width (normal tilts toward its
    edges), fine longitudinal veins, subsurface glow on the side facing the light, soft gloss.
    Returns the 5-tuple shade (lit, alpha, albedo, normal, gloss)."""
    ca, sa = math.cos(ang), math.sin(ang)

    def shade(X, Y):
        dx, dy = X - bx, Y - by
        u = np.clip((dx * ca + dy * sa) / length, 0, 1)            # along, base 0 -> tip 1
        v = (-dx * sa + dy * ca) / (0.5 * width + 1e-3)            # across, -1..1
        v = np.clip(v, -1.2, 1.2)
        # cupped: across the petal the surface tilts up toward both edges; along it curls up at the tip
        nx_l, ny_l = v * cup, -0.35 + 0.7 * u                         # local (across, along) tilt
        nx = -sa * nx_l + ca * (ny_l * 0.4)
        ny = ca * nx_l + sa * (ny_l * 0.4)
        nrm = np.dstack([nx, ny, np.ones_like(u)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        lam = np.clip(nrm @ art.L, 0, 1)
        hv = art.half_vector()
        sp = np.clip(nrm @ hv, 0, 1) ** 18 * gloss
        veins = (0.5 + 0.5 * np.cos(v * vein_k * (0.6 + 0.4 * u))) ** 8   # fine veins fanning out
        alb = mix(np.asarray(col_base), np.asarray(col_tip), u ** 1.4)
        alb = alb * (1 - 0.12 * veins)[..., None]
        if tint is not None:
            alb = mix(alb, np.asarray(tint), np.clip((np.abs(v) - 0.75) * 2, 0, 1) * 0.5)
        # light shining through: the petal glows warm on the side facing the light
        thru = np.clip(0.4 + 0.6 * ((dx * art.L[0] + dy * art.L[1]) / (length + 1e-3)), 0, 1) * glow
        lit = alb * (0.22 + 0.8 * lam)[..., None] + (alb * 1.25) * (thru * (1 - 0.6 * np.abs(v) ** 2))[..., None] * 0.45
        lit = lit + sp[..., None]
        lit = lit * (1 - ao * (1 - u) ** 1.5)[..., None]     # occluded where the petals before it overlap
        lit = lit * depth
        a = np.clip(0.94 - 0.15 * u ** 3, 0, 1)
        return np.clip(lit, 0, 1), a, alb, nrm, gloss

    return shade


def leaf_outline(bx, by, ang, length, width, serr=0.0, n=60, rng=None):
    """An ovate leaf blade from its petiole base, pointed tip, optional serration."""
    ca, sa = math.cos(ang), math.sin(ang)
    pts_l, pts_r = [], []
    for i in range(n + 1):
        u = i / n
        prof = math.sin(math.pi * u) ** 0.8 * (1 - 0.35 * u) * (1 + 0.25 * (1 - u) ** 3)
        if serr:
            prof *= 1 - serr * (0.5 + 0.5 * math.cos(u * n * math.pi))
        hw = 0.5 * width * prof
        x, y = bx + ca * length * u, by + sa * length * u
        pts_l.append((x - sa * hw, y + ca * hw))
        pts_r.append((x + sa * hw, y - ca * hw))
    return pts_l + pts_r[::-1]


def blur(a, r):
    """Gaussian blur of a 0..1 float array (PIL), radius in canvas px."""
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0


def memo(t):
    """Wrap a time function so a repeated call on the same pixel grid is computed once (Canvas.paint
    asks twice per fill). The wrapper is the crystal's identity: pass the same object every time."""
    last = {}

    def f(X, Y):
        key = (X.shape, float(X[0, 0]), float(Y[0, 0]))
        if key not in last:
            last.clear()
            last[key] = t(X, Y)
        return last[key]

    return f


def petal_shadow(cv, pts, t, dist=5.0, soft=4.0, alpha=0.4):
    """The soft shadow a petal casts on what lies under it, away from the light. t: the petal's
    OWN time function (pass the same object as its poly), so shadow and petal are one organ: the
    shadow creeps out with the petal and costs no extra layer in the canvas's under-stack."""
    lxy = math.hypot(art.L[0], art.L[1]) + 1e-6
    ox, oy = -art.L[0] / lxy * dist * SS, -art.L[1] / lxy * dist * SS
    sh = [(x + ox, y + oy) for x, y in pts]
    pad = int(3 * soft * SS) + 2                    # room for the blur, or its edge is cut square
    xs, ys = [p[0] for p in sh], [p[1] for p in sh]
    x0, y0 = max(0, int(min(xs)) - pad), max(0, int(min(ys)) - pad)
    x1, y1 = min(cv.w, int(max(xs)) + pad), min(cv.h, int(max(ys)) + pad)
    if x1 <= x0 or y1 <= y0:
        return
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in sh], fill=255)
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(soft * SS)), np.float32) / 255.0
    zero = np.zeros(3, np.float32)
    up = np.array([0.0, 0.0, 1.0], np.float32)
    cv.paint(x0, y0, x1, y1, m, lambda X, Y: (zero, alpha, zero, up, 0.0), t=t)


def bud(cv, rng, cx, cy, rb, t0, span, greens, depth=1.0, rings=((1.0, 13), (0.72, 8), (0.46, 5)),
        skirt=None, peek=None, shift=0.0):
    """A closed bud seen from above: imbricate green bracts (sepals / phyllaries) in rings, their
    tips converging on the apex, the outer ring overlapping the inner. ONE organ (one time
    function): it swells from the apex outward, t0 -> t0 + span at radius rb. The open petals,
    painted later, cover it, so the reveal reads bud -> flower and the centre is never a void.
    skirt = (Rs, col, t_of_r): the head's deep, shadowed under-whorls out to Rs, part of the same
    organ, arriving at t_of_r(r) (just ahead of the opening petals): what shows between petals
    while they unfurl, instead of the ground. peek = (col, t): the furled petal colour showing
    at the apex once the bud is ripe (its own small organ, painted over the bract tips)."""
    g_dark, g_light, _ = greens
    r_br = 1.05 * rb * max(f for f, _ in rings)   # the bracts' outer reach

    def tfun(X, Y):
        r = np.hypot(X - cx, Y - cy)
        t = t0 + span * np.clip(r / rb, 0, None) ** 1.2
        if skirt is not None:                    # past the bracts: the under-whorls' own (later) time
            t = np.where(r > r_br, np.maximum(skirt[2](r), t0 + span), t)
        return t.astype(np.float32)

    tf = memo(tfun)
    if skirt is not None:
        Rs, col, _ = skirt
        col = np.asarray(col, np.float32)
        ring = [(cx + Rs * math.cos(q), cy + Rs * math.sin(q)) for q in np.linspace(0, 2 * math.pi, 120, endpoint=False)]
        ph = rng.uniform(0, 2 * math.pi)
        nst = int(rng.integers(34, 56))

        def sk(X, Y):
            dx, dy = X - cx, Y - cy
            r = np.hypot(dx, dy) / Rs
            ang = np.arctan2(dy, dx)
            streak = 0.5 + 0.5 * np.cos(ang * nst + ph + 9 * r)     # the edges of packed petals below
            nrm = np.dstack([dx / Rs * 0.5, dy / Rs * 0.5, np.ones_like(r)])
            nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
            lam = np.clip(nrm @ art.L, 0, 1)
            alb = col * (0.82 + 0.18 * streak ** 2)[..., None] * (1 - 0.3 * np.clip(r, 0, 1))[..., None]
            lit = alb * (0.16 + 0.45 * lam)[..., None] * depth      # deep shade: read as depth, not a disc
            return np.clip(lit, 0, 1), 1.0, alb, nrm, 0.05

        cv.poly(ring, sk, t=tf, feather=2 * SS, shift=1.0)   # petal-coloured: takes part in a burst
    for frac, nb in sorted(rings):               # inner ring first: the outer bracts wrap over it
        rr = rb * frac
        a0 = rng.uniform(0, 2 * math.pi)
        for j in range(nb):
            a = a0 + 2 * math.pi * j / nb + rng.normal(0, 0.05)
            bx, by = cx + rr * math.cos(a), cy + rr * math.sin(a)
            Lb = rr * rng.uniform(0.9, 1.02) if frac < 0.6 else rr * rng.uniform(0.55, 0.7)
            Wb = 2 * math.pi * rr / nb * rng.uniform(1.25, 1.5)
            pts = petal_outline(bx, by, a + math.pi, Lb, Wb, tip=0.9, base_w=0.6)
            jit = rng.uniform(0.9, 1.1)
            sh = petal_shader(bx, by, a + math.pi, Lb, Wb, np.clip(g_dark * jit, 0, 1), np.clip(g_light * jit, 0, 1),
                              cup=0.7, vein_k=16, gloss=0.18, glow=0.25, depth=depth * (0.75 + 0.25 * (1 - frac)), ao=0.35)
            cv.poly(pts, sh, t=tf, shift=shift)
    if peek is not None:
        col, tp = peek
        col = np.asarray(col, np.float32)
        rp = 0.3 * rb
        disc = [(cx + rp * math.cos(q), cy + rp * math.sin(q)) for q in np.linspace(0, 2 * math.pi, 48, endpoint=False)]

        def pk(X, Y):
            dx, dy = (X - cx) / rp, (Y - cy) / rp
            d2 = np.clip(dx * dx + dy * dy, 0, 1)
            swirl = 0.5 + 0.5 * np.cos(np.arctan2(dy, dx) * 5 + 6 * np.sqrt(d2))   # furled petal edges
            nrm = np.dstack([dx * 0.7, dy * 0.7, np.sqrt(1 - 0.5 * d2)])
            nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
            lam = np.clip(nrm @ art.L, 0, 1)
            alb = col * (0.7 + 0.3 * swirl)[..., None]
            return np.clip(alb * (0.25 + 0.75 * lam)[..., None] * depth, 0, 1), 0.9 * np.clip(1.4 - d2, 0, 1), alb, nrm, 0.1

        tpk = memo(lambda X, Y: (tp + 0.05 * np.clip(np.hypot(X - cx, Y - cy) / rp, 0, 2)).astype(np.float32))
        cv.poly(disc, pk, t=tpk, feather=SS, shift=1.0)
    return tf


def strip_coords(cv, px, py, half):
    """Pixel coordinates along a polyline strip (px, py: centreline samples, half: half-width at
    each). Returns (x0, y0, x1, y1, X, Y, s, v, dist, tang) - s along 0..1, v across -1..1, the
    distance to the centreline and the local tangent angle - or None when off the canvas."""
    m = len(px)
    s_ = np.linspace(0, 1, m)
    hm = float(np.max(half))
    x0, y0 = max(0, int(px.min() - hm - 3)), max(0, int(py.min() - hm - 3))
    x1, y1 = min(cv.w, int(px.max() + hm + 4)), min(cv.h, int(py.max() + hm + 4))
    if x1 <= x0 or y1 <= y0:
        return None
    X, Y = cv.grid(x0, y0, x1, y1)
    ax, ay = px[:-1], py[:-1]
    bxs, bys = px[1:] - ax, py[1:] - ay
    l2 = bxs * bxs + bys * bys + 1e-6
    best = np.full(X.shape, np.inf, np.float32)
    sb = np.zeros(X.shape, np.float32)
    sd = np.zeros(X.shape, np.float32)
    for i in range(m - 1):
        qx, qy = X - ax[i], Y - ay[i]
        tt = np.clip((qx * bxs[i] + qy * bys[i]) / l2[i], 0, 1)
        dx, dy = qx - tt * bxs[i], qy - tt * bys[i]
        d2 = dx * dx + dy * dy
        closer = d2 < best
        best = np.where(closer, d2, best)
        sb = np.where(closer, (i + tt) / (m - 1), sb)
        sd = np.where(closer, (dx * -bys[i] + dy * bxs[i]) / np.sqrt(l2[i]), sd)
    hw = np.interp(sb, s_, half)
    v = np.clip(sd / np.maximum(hw, 0.5), -1, 1)
    dist = np.sqrt(best)
    tang = np.interp(sb, s_[:-1], np.unwrap(np.arctan2(bys, bxs)))   # unwrapped: no seam at +-pi
    mask = np.clip(hw - dist + 0.5, 0, 1)
    return x0, y0, x1, y1, X, Y, sb, v, mask, tang
