"""Azurite look-dev: deep royal-blue rosettes of glassy blades over a rusty limonite matrix
stained with malachite green.

Growth (geology.py, JMAK: Kolmogorov 1937, Johnson & Mehl 1939, Avrami 1939): rosettes nucleate
at a constant rate where the matrix is still free and grow radially at one speed; a blade stops
where its rosette's front meets a neighbour's (impingement) or at its rosette's supply limit.
Each rosette reveals as its own outline growing from its centre at that speed, so reveal times
are the model's arrival times. Malachite forms last, after the azurite. Light: the per-render key light L (faces, speculars, ridges, the
cluster's shadow falling away from the light)."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from art import SS, Canvas, L, half_vector, hexc, hull, mix, noise
from geology import first_free, impinge

# Bursts recolour only the azurite (YIQ hue turn; azure sits at ~148 deg):
TURNS = [0, -22, 85]   # azure -> deep violet-blue azurite -> malachite pseudomorph after azurite (Tsumeb)
LAST_GBUFFER = None

NAVY, ROYAL, BRIGHT = hexc("040d3a"), hexc("123a9e"), hexc("4d86ec")


def matrix(cv):
    rng = cv.rng
    n = noise(rng, cv.w, cv.h, 120 * SS)
    f = noise(rng, cv.w, cv.h, 14 * SS, 3)
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    col = mix(hexc("1c0c05"), hexc("7d3f18"), np.clip(0.2 + 0.8 * n * (0.6 + 0.6 * f), 0, 1))
    col = mix(col, hexc("c98a3c"), np.clip((f - 0.62) * 3, 0, 1) * 0.5)
    pits = np.clip((0.3 - f) * 4, 0, 1)
    col = col * (1 - 0.5 * pits)[..., None]
    cv.rgb[:] = col
    cv.a[:] = 1.0
    cv.t[:] = (0.12 * (0.5 * X / cv.w + 0.5 * n)).astype(np.float32)


def cast_shadow(cv, pts, strength, feather):
    """Darken what lies under a blade's offset outline (colour only: the burst weight and the
    times are left alone; the kit delays changed pixels to the nearest crystal's time)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = 3 * feather + 2
    x0, y0 = max(0, int(min(xs)) - pad), max(0, int(min(ys)) - pad)
    x1, y1 = min(cv.w, int(max(xs)) + pad), min(cv.h, int(max(ys)) + pad)
    if x1 <= x0 or y1 <= y0:
        return
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
    k = np.asarray(m.filter(ImageFilter.GaussianBlur(feather)), np.float32) / 255.0 * strength
    cv.rgb[y0:y1, x0:x1] *= (1 - k[..., None])


def blade(cv, cx, cy, ang, length, width, tm, depth, phase):
    """A tabular azurite prism lying out from the centre: two long faces split by a ridge, a chisel
    tip. Glassy: thick (dark navy) at the ridge, thinner and more azure toward its edges and tip
    where light passes through; faces slightly rounded and finely striated along the length, so the
    specular from L runs along the blade as a streak. It casts a soft shadow away from the light."""
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy, ux
    hw = width / 2
    b0 = (cx + ux * length * 0.05, cy + uy * length * 0.05)
    b1 = (cx + ux * (length - hw), cy + uy * (length - hw))
    tip = (cx + ux * length, cy + uy * length)
    h = half_vector()
    sx, sy = -L[0] * width * 0.35, -L[1] * width * 0.35   # shadow falls away from the light
    outline_pts = [(b0[0] + px * hw, b0[1] + py * hw), (b1[0] + px * hw, b1[1] + py * hw), tip,
                   (b1[0] - px * hw, b1[1] - py * hw), (b0[0] - px * hw, b0[1] - py * hw)]
    cast_shadow(cv, [(x + sx, y + sy) for x, y in outline_pts], 0.45, max(1, int(width * 0.25)))
    perp = np.array([px, py, 0.0])
    lines = hw / (1.6 * SS) * math.pi

    for side in (1, -1):
        n = np.array([px * side * 0.55 + ux * 0.12, py * side * 0.55 + uy * 0.12, 0.83])
        n /= np.linalg.norm(n)
        nt = np.array([px * side * 0.4 + ux * 0.6, py * side * 0.4 + uy * 0.6, 0.7])
        nt /= np.linalg.norm(nt)
        e0 = (b0[0] + px * hw * side, b0[1] + py * hw * side)
        e1 = (b1[0] + px * hw * side, b1[1] + py * hw * side)
        for pts, nn in (([b0, b1, e1, e0], n), ([b1, e1, tip], nt)):

            def shade(X, Y, nn=nn, side=side):
                u = np.clip(((X - cx) * ux + (Y - cy) * uy) / length, 0, 1)
                a = np.clip(((X - cx) * px + (Y - cy) * py) * side / hw, 0, 1)   # 0 ridge .. 1 edge
                g = np.sin(a * lines + phase + 2.0 * np.sin(u * 7.0 + phase))
                nrm = nn[None, None, :] + ((a - 0.4) * 0.35 * side + 0.05 * g * side)[..., None] * perp
                nrm = nrm / np.linalg.norm(nrm, axis=-1, keepdims=True)
                lam = np.clip(nrm @ L, 0, 1)
                sp = np.clip(nrm @ h, 0, 1)
                thin = np.clip(0.25 + 0.55 * a + 0.35 * u ** 2, 0, 1)            # light passes through thin glass
                alb = mix(NAVY, ROYAL, thin * (0.55 + 0.45 * depth))
                trans = (0.32 * depth * thin ** 2 * (0.3 + 0.7 * float(max(0.0, nn @ L))))[..., None] * BRIGHT
                col = alb * (0.3 + 0.85 * lam)[..., None] + trans
                col = col * (0.97 + 0.03 * g)[..., None]
                col = col + (0.85 * sp ** 60 + 0.12 * sp ** 8)[..., None] * hexc("dde9ff")
                rim = np.clip((a - 0.9) / 0.1, 0, 1) * lam * 0.35                # the lit edge catches light
                col = col + rim[..., None] * hexc("9fc0ff")
                col = col * (0.7 + 0.3 * depth)
                return np.clip(col, 0, 1), 1.0, alb, nrm, 0.75

            cv.poly(pts, shade, t=tm)
    rw = max(0.8, width * 0.03)
    cv.poly([(b0[0] + px * rw, b0[1] + py * rw), (b1[0] + px * rw, b1[1] + py * rw), tip,
             (b1[0] - px * rw, b1[1] - py * rw), (b0[0] - px * rw, b0[1] - py * rw)],
            lambda X, Y: (np.array([0.62, 0.78, 1.0]), 0.22 * depth * (0.4 + 0.6 * float(L[2]))), t=tm)


V = 1.0   # front speed (canvas px per time unit)


def reach(owner, i, cx, cy, ang, limit, step=4):
    """How far a blade from rosette i's centre at angle ang gets before leaving its grain (the
    owner grid is sampled every `step` canvas px), up to limit."""
    h, w = owner.shape
    ux, uy = math.cos(ang), math.sin(ang)
    d = 0.0
    while d < limit:
        x, y = int((cx + ux * (d + step)) / step), int((cy + uy * (d + step)) / step)
        if 0 <= x < w and 0 <= y < h and owner[y, x] != i:
            break
        d += step
    return d


def rosette(cv, owner, i, cx, cy, t_i, rmax, T):
    """A spray of blades cut to rosette i's grain; tipped blades look shorter and brighter."""
    rng = cv.rng
    blades = []
    for _ in range(int(rng.integers(40, 64))):
        tilt = rng.uniform(0.0, 1.0)                   # 0 lying flat .. 1 pointing at the viewer
        ang = rng.uniform(0, 2 * math.pi)
        length = min(rmax * rng.uniform(0.6, 1.0), reach(owner, i, cx, cy, ang, rmax)) * (1 - 0.65 * tilt)
        if length < 6 * SS:
            continue
        blades.append((tilt, ang, length, length * rng.uniform(0.22, 0.34) + rmax * 0.05 * tilt))
    if not blades:
        return
    tips = []
    for _, ang, length, width in blades:
        for da in (-1, 0, 1):
            a = ang + da * math.atan2(width / 2, length)
            tips.append((cx + math.cos(a) * length, cy + math.sin(a) * length))
    R = max(math.hypot(x - cx, y - cy) for x, y in tips)
    # blades all lengthen at the front speed V from the shared centre: a radial front, so the spray
    # grows as blades reaching out (not as an inflating polygon outline)
    def tm(X, Y):
        return np.minimum(0.12 + 0.86 * (t_i + np.hypot(X - cx, Y - cy) / V) / T, 0.99)

    # the cluster's shadowed heart: its own outline shrunk, nudged away from the light
    ox, oy = -L[0] * R * 0.1, -L[1] * R * 0.1
    heart = [(cx + ox + 0.62 * (x - cx), cy + oy + 0.62 * (y - cy)) for x, y in hull(np.asarray(tips, np.float64))]
    cv.poly(heart, lambda X, Y: (mix(hexc("02061c"), hexc("0b1f5c"), np.clip(1 - np.hypot(X - cx, Y - cy) / (0.6 * R), 0, 1)), 1.0),
            t=tm, feather=5 * SS)
    for tilt, ang, length, width in sorted(blades):   # flat ones behind, upright ones on top
        blade(cv, cx, cy, ang, length, width, tm, 0.6 + 0.4 * tilt, rng.uniform(0, 6.28))


def nucleate(rng, w, h):
    """JMAK: candidates at a constant rate over time, kept where no earlier rosette has arrived."""
    span = 0.6 * max(w, h) / V
    out = []
    for t in np.sort(rng.uniform(0, span, rng.poisson(rng.uniform(70, 100)))):
        x, y = rng.uniform(-0.03, 1.03) * w, rng.uniform(-0.03, 1.03) * h
        if first_free(out, V, x, y, t):
            out.append((x, y, float(t)))
    return out


def malachite(cv, rng):
    """Malachite forms after the azurite (azurite alters to malachite as CO2 drops): botryoidal
    green crusts in the matrix between the rosettes, appearing last and spreading out from their
    cores. Banded, bumpy, silky, lit from L. Not part of the burst (only azurite recolours)."""
    stain = noise(rng, cv.w, cv.h, 90 * SS)
    bumps = noise(rng, cv.w, cv.h, 7 * SS, 2)
    core = np.clip((stain - 0.68) / 0.12, 0, 1)   # sparse crusts
    free = 1 - np.clip(cv.m * 3, 0, 1)                  # not on the azurite
    mask = np.clip(core * 3, 0, 1) * free
    if not mask.any():
        return
    hgt = core * (0.55 + 0.45 * bumps)
    gy, gx = np.gradient(hgt * 14.0)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    band = 0.5 + 0.5 * np.sin(hgt * 11.0)
    alb = mix(hexc("06301a"), hexc("1f7a45"), 0.2 + 0.6 * band)
    lam = np.clip(nrm @ L, 0, 1)
    sp = np.clip(nrm @ half_vector(), 0, 1)
    col = np.clip(alb * (0.3 + 0.8 * lam)[..., None] + (0.25 * sp ** 25)[..., None] * hexc("d8f5e2"), 0, 1)
    tmal = (0.8 + 0.18 * (1 - core)).astype(np.float32)
    cv.paint(0, 0, cv.w, cv.h, mask, lambda X, Y: (col, 1.0, alb, nrm, 0.4), t=lambda X, Y: tmal, shift=0.0)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    matrix(cv)
    cv.base()
    nuclei = nucleate(rng, cv.w, cv.h)
    step = 4
    Xs, Ys = cv.grid(0, 0, cv.w // step, cv.h // step)
    _, owner = impinge(Xs * step, Ys * step, nuclei, V)
    rmax = rng.uniform(85, 190, len(nuclei)) * SS       # each rosette's supply runs out somewhere
    T = max(t + r / V for (x, y, t), r in zip(nuclei, rmax))
    order = sorted(range(len(nuclei)), key=lambda i: -nuclei[i][2])   # late, small ones behind
    for i in order:
        x, y, t = nuclei[i]
        rosette(cv, owner, i, x, y, t, rmax[i], T)
    malachite(cv, rng)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.3, 0.65)
    return cv.finish()
