"""Amethyst geode look-dev: a sawn geode filling the frame. Host rock with its hollow from the
first frame; a chalcedony lining deposits over the hollow from the wall inward; then a druse of
amethyst points (hexagonal quartz prisms with rhombohedral terminations) nucleates on the lining
and grows, each point standing on the bowl's surface: tip-on at the back of the cavity, leaning
in and seen side-on toward the rim, all pointing toward the cavity's centre.
Growth (geology.py): nucleation and growth with impingement (JMAK; Kolmogorov 1937, Johnson &
Mehl 1939, Avrami 1939): nuclei form at a constant rate where the lining is still bare, but only
once the silica-bearing fluid's front (entering through the wall) has reached them, and each
grows until it meets its neighbours: when each point appears and how big it gets.
Lit by the render's random light (art.L): every facet from its own 3-D normal."""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise, silhouette
from fieldkit import cells
from geology import first_free, poisson_nuclei

# amethyst (YIQ hue ~100) -> citrine (heated amethyst, ~-15) -> prasiolite (green quartz, ~-85)
TURNS = [0, -115, 175]
LAST_GBUFFER = None

PALE, MID, DEEP = hexc("e4d9f0"), hexc("8650c4"), hexc("3c1166")
Q_WALL, Q_ROCK = 0.86, 0.975   # inner edge of the cut lining band, outer edge of the geode


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / max(1e-9, float(np.linalg.norm(v)))


def frame_q(cv, cx, cy, rx, ry, n):
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    dx, dy = (X - cx) / rx, (Y - cy) / ry
    return X, Y, dx, dy, np.sqrt(dx * dx + dy * dy) + 0.035 * (n - 0.5)


def bowl_normal(dx, dy, q):
    """The hollow's surface normal: facing the viewer at the back, turned inward toward the rim."""
    phi = 1.25 * np.clip(q / Q_WALL, 0, 1.2) ** 1.6
    r = np.maximum(np.hypot(dx, dy), 1e-3)
    return np.dstack([-dx / r * np.sin(phi), -dy / r * np.sin(phi), np.cos(phi)])


def bump(field, k):
    gy, gx = np.gradient(field)
    return np.dstack([-gx * k, -gy * k, np.zeros_like(gx)])


def host_rock(cv, geo, n):
    """The background: rough brown-grey host rock, the bare hollow in it shaded as a bowl."""
    X, Y, dx, dy, q = geo
    rng = cv.rng
    f = noise(rng, cv.w, cv.h, 9 * SS, 3)
    g = noise(rng, cv.w, cv.h, 3 * SS, 2)
    hollow = q < Q_ROCK
    nb = np.where(hollow[..., None], bowl_normal(dx, dy, q), np.array([0.0, 0.0, 1.0]))
    nrm = nb + bump((0.6 * f + 0.4 * g) * 6 * SS, 1.0)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    alb = mix(hexc("2f2923"), hexc("7d6f60"), np.clip(0.2 + 0.8 * f + 0.25 * (n - 0.5), 0, 1))
    alb = np.where(hollow[..., None], alb * np.array([0.82, 0.8, 0.84]), alb)
    occ = np.where(hollow, 0.55 + 0.45 * np.clip(q / Q_ROCK, 0, 1) ** 1.5, 1.0)   # deep, not black
    lam = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = np.clip(alb * ((0.34 + 0.8 * lam) * occ)[..., None], 0, 1)
    cv.a[:] = 1.0
    cv.alb[:], cv.nrm[:] = alb, nrm
    cv.gl[:] = 0.06
    cv.t[:] = 0.0
    cv.m[:] = 0.0


def lining(cv, geo, n):
    """Chalcedony: banded where the saw cut it (the rim), a waxy botryoidal blue-grey skin over the
    hollow, deposited from the wall inward (reveal 0.02 at the wall -> 0.15 at the centre). Not
    part of a burst (shift 0). Returns the cut band's colours and times for the front overlay."""
    X, Y, dx, dy, q = geo
    rng = cv.rng
    fine = noise(rng, cv.w, cv.h, 10 * SS, 3)
    lump = noise(rng, cv.w, cv.h, 16 * SS, 2)
    band = (q > Q_WALL)
    b = q + 0.01 * (fine - 0.5)
    wave = 0.5 + 0.5 * np.sin(b * 330.0 + 3 * n)
    cut = mix(hexc("5d6074"), hexc("a9abbb"), wave ** 1.5)
    cut = mix(cut, hexc("4a3f36"), np.clip((q - (Q_ROCK - 0.016)) / 0.008, 0, 1))      # the outer crust
    cut = mix(cut, hexc("d6d2de"), np.exp(-((q - Q_WALL - 0.008) / 0.004) ** 2) * 0.6)   # a quartz seam
    skin = mix(hexc("3e3b4c"), hexc("7d7892"), np.clip(0.3 + 0.7 * lump, 0, 1))
    alb = np.where(band[..., None], cut, skin)
    nrm = np.where(band[..., None], np.array([0.0, 0.0, 1.0]), bowl_normal(dx, dy, q))
    nrm = nrm + bump(lump * 10 * SS, np.where(band, 0.15, 1.0))
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L, 0, 1)
    sp = np.clip(nrm @ half_vector(), 0, 1)
    occ = np.where(band, 1.0, 0.5 + 0.5 * np.clip(q / Q_WALL, 0, 1) ** 1.5)
    rgb = np.clip(alb * ((0.32 + 0.78 * lam) * occ)[..., None] + (0.12 * sp ** 25)[..., None], 0, 1)
    mask = np.clip((Q_ROCK - q) / 0.006, 0, 1).astype(np.float32)
    t = (0.02 + 0.13 * np.clip((Q_ROCK - q) / Q_ROCK, 0, 1)).astype(np.float32)
    gl = np.where(band, 0.45, 0.3).astype(np.float32)
    cv.paint(0, 0, cv.w, cv.h, mask, lambda X_, Y_: (rgb, 1.0, alb, nrm, gl), t=lambda X_, Y_: t, shift=0.0)
    return rgb, alb, nrm, gl, t


def point(cv, x, y, r, c, body, depth, t0, span, rng, tex):
    """One amethyst point standing on the lining at (x, y) with c-axis c (3-vector, z toward the
    viewer): a hexagonal prism (buried mostly, long near the rim) under a six-faced termination.
    Only faces turned toward the viewer are painted (a convex solid: they never overlap)."""
    c = _unit(c)
    u = _unit(np.cross(c, [0.0, 0.0, 1.0]) if abs(c[2]) < 0.98 else np.cross(c, [1.0, 0.0, 0.0]))
    v = np.cross(c, u)
    rot = rng.uniform(0, math.pi / 3)
    p0 = np.array([x, y, 0.0])
    ring = [p0 + r * (math.cos(rot + k * math.pi / 3) * u + math.sin(rot + k * math.pi / 3) * v) for k in range(6)]
    top = [p + body * c for p in ring]
    h = 1.1 * r                                     # rhombohedral termination (faces 38 deg off c)
    apex = p0 + (body + h) * c
    faces = [([ring[k], ring[(k + 1) % 6], top[(k + 1) % 6], top[k]], "prism") for k in range(6)]
    faces += [([top[k], top[(k + 1) % 6], apex], "tip") for k in range(6)]
    grow = silhouette([(p[0], p[1]) for p in ring + top + [apex]], x, y, t0, span)   # out of its base
    hv = half_vector()
    tip_xy = apex[:2]
    for pts, kind in faces:
        fc = np.mean(pts, 0)
        nf = _unit(np.cross(pts[1] - pts[0], pts[2] - pts[0]))
        axis_pt = p0 + c * float((fc - p0) @ c)
        if nf @ (fc - axis_pt) < 0:
            nf = -nf
        if nf[2] <= 0.03:
            continue
        lam = max(0.0, float(nf @ L))
        sp = max(0.0, float(nf @ hv))
        cxy = c[:2]
        clen = float(np.linalg.norm(cxy)) * (body + h)

        def shade(X, Y, kind=kind, lam=lam, sp=sp, nf=nf, cxy=cxy, clen=clen):
            if kind == "tip":   # the colour gathers toward the tip (amethyst's zoning)
                s = 1.0 - 0.45 * np.clip(np.hypot(X - tip_xy[0], Y - tip_xy[1]) / (1.3 * r), 0, 1)
                stria = 1.0
                occ = 1.0
            else:
                along = ((X - x) * cxy[0] + (Y - y) * cxy[1]) / max(clen, 1.0)
                s = 0.2 + 0.4 * np.clip(along, 0, 1)
                stria = 0.95 + 0.05 * np.sin(((X - x) * cxy[0] + (Y - y) * cxy[1]) / (1.1 * SS))
                occ = 0.5 + 0.5 * np.clip(along / 0.35, 0, 1)   # shadowed where it rises from the druse
            alb = mix(PALE, mix(MID, DEEP, s ** 1.4), np.clip(0.2 + 0.85 * s, 0, 1)) * depth
            grain = tex[np.clip(Y.astype(np.int32), 0, tex.shape[0] - 1), np.clip(X.astype(np.int32), 0, tex.shape[1] - 1)]
            col = alb * np.asarray((0.2 + 0.9 * lam) * stria * occ * (0.9 + 0.2 * grain))[..., None]
            glow = np.exp(-(np.hypot(X - tip_xy[0], Y - tip_xy[1]) / (0.9 * r)) ** 2)   # light gathered in the tip
            col = col + MID * (0.22 * (1 - lam) * depth) * np.asarray(s)[..., None]   # light through the quartz
            col = col + (MID * 0.6 + PALE * 0.4) * (0.18 * lam * depth * glow)[..., None]
            col = col + (0.85 * sp ** 70 + 0.07 * sp ** 8) * (0.45 + 0.55 * depth)
            return np.clip(col, 0, 1), 0.97, np.clip(alb, 0, 1), nf, 0.85

        cv.poly([(p[0], p[1]) for p in pts], shade, t=grow)


def carpet(cv, geo, T, front, rng):
    """The druse under the big points: a carpet of tiny tip-on points (a jittered cell each, six
    facets by angle sector), dark crevices between them; it crystallises with the fluid front."""
    X, Y, dx, dy, q = geo
    size = 9 * SS
    ox, oy, d1, d2 = cells(rng, X, Y, size)
    hsh = np.sin(ox * 12.9898 + oy * 78.233) * 43758.5453
    hsh = hsh - np.floor(hsh)
    rot = hsh * (math.pi / 3)
    ang = np.arctan2(Y - oy, X - ox) - rot
    mid = (np.floor(ang / (math.pi / 3)) + 0.5) * (math.pi / 3) + rot
    nb = bowl_normal(dx, dy, q)
    nf = np.dstack([np.cos(mid) * 0.6, np.sin(mid) * 0.6, np.full_like(mid, 0.8)]) + 0.8 * nb
    nf /= np.linalg.norm(nf, axis=2, keepdims=True)
    s = np.clip(1 - d1 / (0.6 * size), 0, 1)                        # toward each little tip
    gap = np.clip((d2 - d1) / (1.5 * SS), 0, 1)                      # crevices between them
    depth = 0.55 + 0.45 * np.clip(q / Q_WALL, 0, 1) ** 0.8
    alb = mix(mix(PALE, MID, 0.55), mix(MID, DEEP, 0.5), s) * (depth * (0.75 + 0.5 * hsh))[..., None]
    lam = np.clip(nf @ L, 0, 1)
    sp = np.clip(nf @ half_vector(), 0, 1)
    col = alb * ((0.18 + 0.85 * lam) * (0.3 + 0.7 * gap))[..., None] + (0.6 * sp ** 60 * gap * depth)[..., None]
    mask = np.clip((Q_WALL - 0.005 - q) / 0.01, 0, 1).astype(np.float32)
    t = np.clip(T(front(np.clip(q, 0, Q_WALL)) + 0.06 * hsh), 0, 0.99).astype(np.float32)
    cv.paint(0, 0, cv.w, cv.h, mask, lambda X_, Y_: (np.clip(col, 0, 1), 1.0, np.clip(alb, 0, 1), nf, 0.7),
             t=lambda X_, Y_: t)


def druse(cv, cx, cy, rx, ry, rng, geo):
    """JMAK: nuclei on the lining once the fluid front (from the wall inward) has passed, each
    growing until it meets its neighbours; painted from the back of the bowl to the rim."""
    v = 170 * SS
    qof = lambda x, y: math.hypot((x - cx) / rx, (y - cy) / ry)
    front = lambda q: 0.4 * (Q_WALL - q) / Q_WALL
    nuc = []
    for x, y, t in poisson_nuclei(rng, rng.uniform(900, 1100), 0.8, cv.w, cv.h):
        q = qof(x, y)
        if q < Q_WALL - 0.02 and t >= front(q) and first_free(nuc, v, x, y, t):
            nuc.append((x, y, t))
    P = np.array(nuc)
    d = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    meet = (d + v * (P[None, :, 2] - P[:, None, 2])) / 2   # where i's front meets j's
    np.fill_diagonal(meet, np.inf)
    radius = np.minimum(meet.min(1), v * (1.0 - P[:, 2]))
    end = float(np.max(P[:, 2] + 1.3 * radius / v))
    T = lambda tm: 0.15 + 0.84 * tm / end           # model time -> reveal time
    tex = noise(rng, cv.w, cv.h, 5 * SS, 2)
    carpet(cv, geo, T, front, rng)
    order = sorted(range(len(nuc)), key=lambda i: (radius[i] >= 9 * SS, qof(*P[i, :2])))
    for i in order:
        x, y, tn = nuc[i]
        r = max(5 * SS, 1.7 * radius[i])
        q = qof(x, y)
        gx, gy = (x - cx) / rx ** 2, (y - cy) / ry ** 2
        e = _unit([gx, gy]) if math.hypot(gx, gy) > 0 else np.array([1.0, 0.0])
        phi = 1.25 * (q / Q_WALL) ** 1.6
        c = np.array([-e[0] * math.sin(phi), -e[1] * math.sin(phi), math.cos(phi)])
        c[:2] += rng.normal(0, 0.18, 2)
        c[2] = max(c[2], 0.15)
        body = r * (rng.uniform(0.3, 0.7) + 2.2 * (q / Q_WALL) ** 3)
        depth = 0.6 + 0.4 * float(np.clip(q / Q_WALL, 0, 1)) ** 0.8
        t0 = T(tn)
        span = max(0.02, min(T(tn + 1.3 * radius[i] / v) - t0, 0.995 - t0))
        point(cv, x, y, r, c, body, depth, t0, span, rng, tex)
    return T, front


def render(seed=7):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    cx, cy = 512 * SS, 300 * SS
    rx, ry = rng.uniform(555, 600) * SS, rng.uniform(335, 360) * SS
    n = noise(rng, cv.w, cv.h, 90 * SS)
    geo = frame_q(cv, cx, cy, rx, ry, n)
    host_rock(cv, geo, n)
    cv.base()
    band_rgb, band_alb, band_nrm, band_gl, band_t = lining(cv, geo, n)
    T, front = druse(cv, cx, cy, rx, ry, rng, geo)
    # the cut lining band in front of the rim points' bases (they grow out from behind it)
    q = geo[4]
    ring = np.clip((q - (Q_WALL + 0.002)) / 0.01, 0, 1).astype(np.float32) * (q < Q_ROCK)
    k = ring[..., None]
    cv.rgb[:] = cv.rgb * (1 - k) + band_rgb * k
    cv.alb[:] = cv.alb * (1 - k) + band_alb * k
    cv.nrm[:] = cv.nrm * (1 - k) + band_nrm * k
    cv.gl[:] = cv.gl * (1 - ring) + band_gl * ring
    cv.m[:] = cv.m * (1 - ring)
    cv.t[:] = np.where(ring > 0.5, band_t, cv.t)
    cv.tc[:] = np.where(ring > 0.5, band_t, cv.tc)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.25, 0.72)
    return cv.finish()
