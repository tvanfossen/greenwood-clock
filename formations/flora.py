"""Shared kit for lily / rose / monkeyflower: a lamina painter (petal, tepal, leaf, bud) with a
per-pixel height field -> normal -> translucent shading (diffuse + wrapped subsurface glow on the
lit side + a soft specular), and a dark night-garden backdrop. All surface data goes to the
G-buffer (albedo, normal, gloss) for live relighting."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import art
from art import SS, hexc, mix, noise, organ


def shade_surface(z, alb, gloss, sss, thin, ao=None, amb=0.12, sss_col=None):
    """Lit colour of a height field z (canvas px) with albedo alb (h, w, 3).
    thin (0..1): how much light passes through (edges, thin tissue) -> subsurface glow."""
    gy, gx = np.gradient(z)
    n = np.dstack([-gx, -gy, np.ones_like(z)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    L = art.L
    nl = n @ L
    diff = np.clip(nl, 0, 1)
    wrap = np.clip((nl + 0.55) / 1.55, 0, 1)            # light scattered through the petal
    hv = art.half_vector()
    sp = np.clip(n @ hv, 0, 1) ** (6 + 50 * gloss) * (0.08 + 0.5 * gloss)
    sat = np.clip(alb ** 1.35 * 1.15, 0, 1) if sss_col is None else sss_col   # light through the tissue
    a = 1.0 if ao is None else ao[..., None]
    rgb = alb * a * (amb + (1 - amb) * diff[..., None]) + sss * (thin * wrap)[..., None] * sat * (0.4 + 0.6 * a)
    rgb = rgb + sp[..., None] * a
    return np.clip(rgb, 0, 1), n


def lamina(cv, bx, by, ang, length, hw_fn, z_fn, col_fn, t, gloss=0.12, sss=0.45, thin_fn=None,
           ao_fn=None, alpha_fn=None, opacity=0.97, soft=1.3, shift=1.0, alpha_xy=None, bend=0.0,
           amb=0.12, sss_tint=None):
    """A flat organ along a straight (projected) midrib from (bx, by) at angle ang, length px.
    hw_fn(u) half-width px (u 0 base .. 1 tip); z_fn(U, V, S) height px (V -1..1 across,
    S px across); col_fn(U, V, S) albedo. Returns the outline (for timing if t is None)."""
    raw_hw = hw_fn
    hw_fn = lambda u: np.nan_to_num(np.maximum(raw_hw(u), 0))
    ca, sa = math.cos(ang), math.sin(ang)
    us = np.linspace(0, 1, 120)
    hw = hw_fn(us)
    off = bend * length * us ** 2      # the midrib curves sideways by bend * length at the tip
    left = [(bx + u * length * ca - (h + o) * sa, by + u * length * sa + (h + o) * ca) for u, h, o in zip(us, hw, off)]
    right = [(bx + u * length * ca + (h - o) * sa, by + u * length * sa - (h - o) * ca) for u, h, o in zip(us, hw, off)]
    pts = left + right[::-1]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = max(0, int(min(xs)) - 3), max(0, int(min(ys)) - 3)
    x1, y1 = min(cv.w, int(max(xs)) + 4), min(cv.h, int(max(ys)) + 4)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return pts
    X, Y = cv.grid(x0, y0, x1, y1)
    dx, dy = X - bx, Y - by
    U = (dx * ca + dy * sa) / length
    S = -dx * sa + dy * ca - bend * length * np.clip(U, 0, 1) ** 2
    HW = np.maximum(hw_fn(np.clip(U, 0, 1)), 1e-3)
    V = np.clip(S / HW, -1.05, 1.05)
    mask = np.clip((HW - np.abs(S)) / soft + 0.5, 0, 1)
    mask *= np.clip(U * length / soft + 0.5, 0, 1) * np.clip((1 - U) * length / soft + 0.5, 0, 1)
    if mask.max() <= 0:
        return pts
    Uc = np.clip(U, 0, 1)
    z = np.nan_to_num(z_fn(Uc, V, S))
    alb = np.clip(np.nan_to_num(col_fn(Uc, V, S)), 0, 1)
    thin = thin_fn(Uc, V) if thin_fn else 0.35 + 0.65 * np.abs(V) ** 2
    ao = ao_fn(Uc, V) if ao_fn else None
    sc = None if sss_tint is None else np.clip(mix(alb, sss_tint[0], sss_tint[1]), 0, 1)
    rgb, n = shade_surface(z, alb, gloss, sss, thin, ao, amb, sc)
    alpha = opacity * (np.clip(np.nan_to_num(alpha_fn(Uc, V, S)), 0, 1) if alpha_fn else 1.0)
    if alpha_xy is not None:   # an extra opacity sampled in canvas coords (e.g. a pigment field)
        alpha = alpha * np.clip(np.nan_to_num(alpha_xy(X, Y)), 0, 1)
    tt = t if t is not None else organ_time(bx, by, ang, length, hw_fn, 0.0, 1.0)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, alpha, alb, n, gloss), t=tt, shift=shift)
    return pts


def organ_time(bx, by, ang, length, hw_fn, t0, span):
    """The organ grows out from its base along its midrib (art.organ), flanks a little behind."""
    wmax = float(np.max(np.nan_to_num(np.maximum(hw_fn(np.linspace(0, 1, 24)), 0)))) + 1.0
    return organ(bx, by, bx + length * math.cos(ang), by + length * math.sin(ang), t0, span, 0.7 * wmax)   # rounded front


def lamina_timed(cv, bx, by, ang, length, hw_fn, t0, span, shadow=None, **kw):
    """Same as lamina, timed to grow out from its base (art.organ). Returns the time fn."""
    tf = organ_time(bx, by, ang, length, hw_fn, t0, span)
    if shadow:   # a soft drop shadow, away from the light, part of the same organ
        drop_shadow(cv, bx, by, ang, length, hw_fn, tf, shadow, kw.get("bend", 0.0))
    lamina(cv, bx, by, ang, length, hw_fn, t=tf, **kw)
    return tf


def drop_shadow(cv, bx, by, ang, length, hw_fn, tf, shadow, bend=0.0):
    """shadow = (height px, strength): offset along -L (x, y), blurred by the height."""
    hgt, k = shadow
    lx, ly = art.L[0], art.L[1]
    ox, oy = -lx / max(art.L[2], 0.3) * hgt, -ly / max(art.L[2], 0.3) * hgt
    lamina(cv, bx + ox, by + oy, ang, length, lambda u: hw_fn(u) * 1.04, lambda U, V, S: 0 * U,
           lambda U, V, S: np.zeros(U.shape + (3,)), t=tf, gloss=0.0, sss=0.0, opacity=k,
           soft=max(1.5, 0.6 * hgt), shift=0.0, bend=bend,
           alpha_fn=lambda U, V, S: 1 - np.clip(U, 0, 1) ** 4)   # fades at the tip: no dark spot in a notch


def veins(U, V, n, sharp=10.0, converge=0.65):
    """Parallel veins running base -> tip, converging toward the base: 0..1 (1 on a vein)."""
    w = V * (1.0 - converge * (1 - U) ** 2) * n * 0.5
    return np.abs(np.cos(math.pi * w)) ** sharp


def backdrop(cv, rng, dark, mid, leafy):
    """Night garden: a dark velvet ground, soft out-of-focus foliage, lit gently from art.L."""
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    lxy = max(1e-3, math.hypot(art.L[0], art.L[1]))
    side = ((X / w - 0.5) * art.L[0] + (Y / h - 0.5) * art.L[1]) / lxy
    n = noise(rng, w, h, 300 * SS, 4)
    col = mix(dark, mid, np.clip(0.25 + 0.5 * n + 0.25 * side, 0, 1))
    sw, sh = w // 8, h // 8
    img = Image.new("L", (sw, sh), 0)
    d = ImageDraw.Draw(img)
    for _ in range(70):   # blurred leaves far behind
        x, y = rng.uniform(0, sw), rng.uniform(0, sh)
        ln, wd, a = rng.uniform(20, 55), rng.uniform(5, 14), rng.uniform(0, math.pi)
        ca, sa = math.cos(a), math.sin(a)
        poly = []
        for k in range(16):
            u = k / 15
            s = wd * math.sin(math.pi * u)
            poly.append((x + u * ln * ca - s * sa, y + u * ln * sa + s * ca))
        for k in range(15, -1, -1):
            u = k / 15
            s = wd * math.sin(math.pi * u)
            poly.append((x + u * ln * ca + s * sa, y + u * ln * sa - s * ca))
        d.polygon(poly, fill=int(rng.uniform(60, 200)))
    img = img.filter(ImageFilter.GaussianBlur(3.5)).resize((w, h), Image.BICUBIC)
    f = np.asarray(img, np.float32) / 255.0
    col = mix(col, leafy * (0.7 + 0.5 * np.clip(side + 0.5, 0, 1))[..., None], f * 0.55)
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.a[:] = 1.0
    cv.alb[:] = cv.rgb
    cv.gl[:] = 0.0
    cv.m[:] = 0.0
    cv.t[:] = 0.0
    cv.base()


def leaf(cv, rng, x, y, ang, length, width, t0, span, green, kind="lance", gloss=0.3, serrate=0.0, bend=0.0,
         shadow=True):
    """A leaf: lanceolate (parallel veins, monocot) or ovate (pinnate veins, toothed)."""
    arch = rng.uniform(0.05, 0.18) * length
    keel = rng.uniform(0.1, 0.3) * width
    if kind == "lance":
        prof = lambda u: width * np.sin(math.pi * np.clip(u, 0, 1) ** 0.8) ** 0.9 * (1 - 0.2 * u)
    else:
        prof = lambda u: width * np.sin(math.pi * np.clip(u, 0, 1) ** 0.62) ** 0.8 * \
            (1 + serrate * 0.08 * np.abs(np.sin(u * 38)) ** 2)
    pale = mix(green, hexc("d8e8a0"), 0.35)
    tint = rng.uniform(-0.08, 0.08)

    def z(U, V, S):
        return arch * np.sin(math.pi * U) + keel * np.abs(V) ** 1.2   # folded along the midrib

    def col(U, V, S):
        if kind == "lance":
            vn = veins(U, V, 9, 6, 0.3)
        else:   # pinnate: secondary veins leave the midrib at ~50 deg toward the tip
            vn = np.abs(np.cos(math.pi * (U * 9 - np.abs(V) * 1.3))) ** 18 * (np.abs(V) < 0.92)
        mid = np.exp(-(V / 0.05) ** 2)
        c = mix(green * (1 + tint), green * 1.25, 0.3 * (1 - np.abs(V)))
        c = mix(c, pale, np.clip(0.55 * mid + 0.18 * vn, 0, 1))
        return c * (0.85 + 0.25 * U[..., None] ** 0.5)

    return lamina_timed(cv, x, y, ang, length, prof, t0, span, shadow=(6 * SS, 0.4) if shadow else None, bend=bend,
                        z_fn=z, col_fn=col, gloss=gloss, shift=0.0,
                        sss=0.25, thin_fn=lambda U, V: 0.2 + 0.4 * np.abs(V) ** 3)


def fill_points(rng, w, h, cell):
    """Jittered grid over the frame (with a margin past the edges), shuffled."""
    pts = []
    for gy in np.arange(-0.5 * cell, h + cell, cell):
        for gx in np.arange(-0.5 * cell, w + cell, cell):
            pts.append((gx + rng.uniform(-0.45, 0.45) * cell, gy + rng.uniform(-0.45, 0.45) * cell))
    rng.shuffle(pts)
    return pts


def bezier(p0, p1, p2, p3, n=28):
    """Cubic Bezier through control points -> (n, 2) array."""
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(p, np.float64) for p in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def tube(cv, P, r0, r1, zs, col_fn, t, gloss=0.2, sss=0.4, opacity=1.0, soft=1.0, flat=False, shift=1.0,
         amb=0.15):
    """A curved cylinder along polyline P (n, 2): radius r0 -> r1, centre height zs(s) (s 0..1),
    albedo col_fn(s, dn) (dn = distance / radius). flat=True paints a flat dark disc band (shadows)."""
    P = np.asarray(P, np.float64)
    rm = max(r0, r1) + 3 * soft
    x0, y0 = max(0, int(P[:, 0].min() - rm)), max(0, int(P[:, 1].min() - rm))
    x1, y1 = min(cv.w, int(P[:, 0].max() + rm) + 1), min(cv.h, int(P[:, 1].max() + rm) + 1)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    best = np.full(X.shape, np.inf, np.float32)
    sp = np.zeros(X.shape, np.float32)
    nseg = len(P) - 1
    for i in range(nseg):   # each segment only touches the pixels near it
        ax, ay = P[i]
        ex, ey = P[i + 1, 0] - ax, P[i + 1, 1] - ay
        sx0 = max(0, int(min(ax, ax + ex) - rm) - x0)
        sy0 = max(0, int(min(ay, ay + ey) - rm) - y0)
        sx1, sy1 = int(max(ax, ax + ex) + rm) + 1 - x0, int(max(ay, ay + ey) + rm) + 1 - y0
        if sx1 <= sx0 or sy1 <= sy0:
            continue
        Xs, Ys = X[sy0:sy1, sx0:sx1], Y[sy0:sy1, sx0:sx1]
        ll = ex * ex + ey * ey
        tt = np.clip(((Xs - ax) * ex + (Ys - ay) * ey) / max(ll, 1e-9), 0, 1)
        d2 = (Xs - ax - tt * ex) ** 2 + (Ys - ay - tt * ey) ** 2
        bs, ss = best[sy0:sy1, sx0:sx1], sp[sy0:sy1, sx0:sx1]
        closer = d2 < bs
        bs[closer] = d2[closer]
        ss[closer] = ((i + tt) / nseg)[closer]
    d = np.sqrt(best)
    r = r0 + (r1 - r0) * sp
    mask = np.clip((r - d) / soft + 0.5, 0, 1)
    if mask.max() <= 0:
        return
    dn = np.clip(d / np.maximum(r, 1e-3), 0, 1)
    if flat:
        cv.paint(x0, y0, x1, y1, mask * (1 - dn) ** 1.5, lambda Xa, Ya: (np.zeros(3), opacity, np.zeros(3), (0.0, 0.0, 1.0), 0.0),
                 t=t, shift=0.0)
        return
    z = zs(sp) + r * np.sqrt(1 - dn ** 2)
    alb = np.clip(col_fn(sp, dn), 0, 1)
    rgb, n = shade_surface(z, alb, gloss, sss, 0.3 + 0.5 * dn, None, amb)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, opacity, alb, n, gloss), t=t, shift=shift)


def shadow_offset(hgt):
    """Where a point hgt px above the ground casts its shadow (dx, dy)."""
    return (-art.L[0] / max(art.L[2], 0.3) * hgt, -art.L[1] / max(art.L[2], 0.3) * hgt)


def radial(cx, cy, r, t0, span):
    """Reveal time for an organ seen end-on that swells or opens from its centre (a bud from
    above, a floret opening, a disc): t0 at the centre, t0 + span at radius r, later beyond."""
    def tf(X, Y):
        return (t0 + span * np.clip(np.hypot(X - cx, Y - cy) / r, 0, 1.6)).astype(np.float32)
    return tf


def closed_bud(cv, rng, cx, cy, rb, green, t0, span, n=5, twist=0.35, peek=None, open_=0.0, flush=None,
               tips=0.0, bracts=None, shift=0.0):
    """A closed flower bud seen from above: a dome wrapped by n sepals (calyx lobes) that meet at
    the apex, each a convex, slightly twisted sector with a pale woolly margin and darker overlap
    seams. open_ (0..1): how far the sepals have parted at the apex, showing the petal colour
    peek inside. tips: sepal tips flaring past the dome (x rb); bracts = (count, length x rb) for
    an epicalyx (hibiscus). The bud swells from its centre (one organ, one time function); the
    open flower painted later covers it, so the reveal reads bud -> flower. Returns the time fn."""
    tf = radial(cx, cy, rb * (1 + max(tips, bracts[1] if bracts else 0.0)), t0, span)
    th0 = rng.uniform(0, 2 * math.pi)
    pale = mix(green, hexc("c8d8a8"), 0.55)
    dark = green * 0.45
    # the shadow it throws (under the bracts and sepal tips), then they, then the dome
    hgt = 0.7 * rb
    lz = max(float(art.L[2]), 0.3)
    sx, sy = cx - float(art.L[0]) / lz * hgt, cy - float(art.L[1]) / lz * hgt
    R = rb * 1.6
    x0, y0 = max(0, int(min(cx, sx) - R)), max(0, int(min(cy, sy) - R))
    x1, y1 = min(cv.w, int(max(cx, sx) + R) + 1), min(cv.h, int(max(cy, sy) + R) + 1)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return tf
    X, Y = cv.grid(x0, y0, x1, y1)
    ms = np.clip(1.15 - np.hypot(X - sx, Y - sy) / (1.1 * rb), 0, 1) ** 1.6 * 0.55
    cv.paint(x0, y0, x1, y1, ms, lambda Xa, Ya: (np.zeros(3), 1.0, np.zeros(3), (0.0, 0.0, 1.0), 0.0), t=tf, shift=0.0)
    if bracts:   # the epicalyx: thin linear bracts, under the calyx
        cnt, bl = bracts
        for k in range(cnt):
            a = th0 + (k + rng.uniform(-0.2, 0.2)) * 2 * math.pi / cnt
            ln = rb * (0.7 + bl) * rng.uniform(0.85, 1.1)
            wd = rb * 0.07
            lamina(cv, cx, cy, a, ln, lambda u, wd=wd: wd * (1 - 0.8 * np.clip(u, 0, 1) ** 2),
                   lambda U, V, S, wd=wd: wd * 0.6 * np.sqrt(np.clip(1 - V * V, 0, 1)) + 0.1 * rb * (1 - U),
                   lambda U, V, S: green * (0.8 + 0.3 * U)[..., None],
                   t=tf, gloss=0.2, sss=0.25, shift=shift)
    if tips > 0:   # the sepal tips, drawn out and flaring a little past the dome
        for k in range(n):
            a = th0 + (k + 0.5) * 2 * math.pi / n + rng.normal(0, 0.08)
            ln = rb * (0.35 + tips) * rng.uniform(0.8, 1.15)
            wd = rb * 0.3
            lamina(cv, cx + 0.65 * rb * math.cos(a), cy + 0.65 * rb * math.sin(a), a + rng.normal(0, 0.15), ln,
                   lambda u, wd=wd: wd * np.clip(np.sin(math.pi * np.clip(u, 0, 1) ** 0.5), 0, 1) ** 0.6 * (1 - np.clip(u, 0, 1)) ** 0.5,
                   lambda U, V, S, wd=wd: wd * 0.5 * np.sqrt(np.clip(1 - V * V, 0, 1)) + 0.2 * rb * (1 - U),
                   lambda U, V, S: mix(green, pale, np.clip(np.abs(V) ** 4 * 0.6 + 0.2 * U, 0, 1)),
                   t=tf, gloss=0.18, sss=0.3, shift=shift)
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy) / rb
    rc = np.clip(r, 0, 1)
    mask = np.clip((1 - r) * rb / 1.5 + 0.5, 0, 1)
    if mask.max() <= 0:
        return tf
    ang = np.arctan2(dy, dx) - th0 + twist * (1 - rc) ** 1.5 * math.pi   # the lobes spiral into the apex
    w = np.mod(ang * n / (2 * math.pi), 1.0)
    e = np.minimum(w, 1 - w)                                           # 0 on a seam, 0.5 mid-sepal
    dome = np.sqrt(np.clip(1 - rc ** 2, 0, 1))
    z = rb * (0.9 * dome ** 0.8 + 0.09 * np.sin(math.pi * w) * dome) - 0.04 * rb * np.exp(-(e / 0.03) ** 2)
    c = mix(green * 0.95, green * 1.2, np.clip(np.sin(math.pi * w) * 0.6, 0, 1))
    if flush is not None:   # sun-reddened sepal backs
        c = mix(c, flush, (0.25 + 0.3 * (1 - rc)) * np.clip(np.sin(math.pi * w), 0, 1) * 0.6)
    c = mix(c, pale, np.clip(np.exp(-(e / 0.07) ** 2) * 0.5, 0, 1))
    c = mix(c, dark, np.clip(np.exp(-(e / 0.012) ** 2) * 0.35, 0, 1))
    shift_map = np.zeros_like(r)
    if peek is not None and open_ > 0:   # the petals, where the sepals have parted
        gap = np.clip((open_ * 0.4 * (1.2 - rc) - e) / 0.02, 0, 1) * np.clip((0.9 - rc) / 0.2, 0, 1)
        gap = np.maximum(gap, np.clip((open_ * 0.45 - rc) / 0.05, 0, 1))
        c = mix(c, peek * (0.7 + 0.3 * dome[..., None]), gap)
        z = z - 0.05 * rb * gap
        shift_map = gap
    ao = 0.6 + 0.4 * np.clip(e / 0.08, 0, 1)
    rgb, nrm = shade_surface(z, np.clip(c, 0, 1), 0.22, 0.3, 0.25 + 0.4 * rc, ao, 0.16)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, 0.995, np.clip(c, 0, 1), nrm, 0.22), t=tf, shift=shift)
    if peek is not None and open_ > 0:   # the visible petal colour takes part in a burst
        cv.m[y0:y1, x0:x1] = np.maximum(cv.m[y0:y1, x0:x1], mask * shift_map)
    return tf
