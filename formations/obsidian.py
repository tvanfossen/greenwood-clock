"""Snowflake obsidian: grey-white cristobalite spherulites in glossy black volcanic glass.

Growth: spherulites nucleate in the glass at a constant rate wherever it is still glass (JMAK:
Kolmogorov 1937, Johnson & Mehl 1939, Avrami 1939; geology.first_free) and grow radially at
one speed. Gránásy et al. (2005): growth-front nucleation keeps spawning new fibre directions,
so a spherulite is radially fibrous and its fibres multiply outward, giving the feathery
"snowflake" edge. Each stops at its own size (devitrification ran out) or where it meets a
neighbour. Reveal time = arrival time of the growth front (centre first, edge last).
Light: per-render key light L: the glass is a near-mirror (a glossy sheen toward the light, a
gentle flow ripple in its surface), the spherulites matte-silky, lit from L.
"""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise
from geology import first_free

# the spherulites only (the glass stays): cream-grey cristobalite (YIQ hue ~-15) -> rose-rust
# (iron-stained, as in "flower" obsidian, +45: ~30) -> cool blue-grey cristobalite (+175: ~160)
TURNS = [0, 45, 175]
LAST_GBUFFER = None

GLASS, GLASS_L = hexc("0b0c0f"), hexc("23252b")
FLAKE_D, FLAKE_L = hexc("8f7d68"), hexc("e8dccb")   # warm grey to cream: enough tint for a burst
V = 1.0


def glass(cv):
    """Charcoal-black glass, polished: faint flow banding, a gentle ripple in the surface, and one
    broad soft sheen toward the light (no hard reflection band)."""
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    n = noise(rng, w, h, 320 * SS)
    ang = rng.uniform(0, math.pi)
    u = (X * math.cos(ang) + Y * math.sin(ang)) / (55 * SS) + 5 * n
    flow = np.sin(u)
    hgt = 1.2 * SS * flow
    gy, gx = np.gradient(hgt)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    hv = half_vector()
    ripple = np.clip(nrm @ hv, 0, 1) ** 200
    lxy = max(1e-3, math.hypot(L[0], L[1]))
    side = ((X / w - 0.5) * L[0] + (Y / h - 0.5) * L[1]) / lxy   # -0.5 .. 0.5, toward the light
    sheen = np.clip(0.5 + side, 0, 1) ** 2 * (0.6 + 0.4 * n)
    alb = mix(GLASS, GLASS_L, np.clip(0.18 + 0.14 * flow + 0.3 * (n - 0.5), 0, 1))
    refl = (0.05 * sheen + 0.18 * ripple)[..., None] * np.array([0.8, 0.86, 0.95])
    cv.rgb[:] = np.clip(alb * (0.8 + 0.4 * sheen)[..., None] + refl, 0, 1)
    cv.a[:] = 1.0
    cv.alb[:] = alb
    cv.nrm[:] = nrm
    cv.gl[:] = 0.95
    cv.m[:] = 0.0
    cv.t[:] = 0.0
    return 0.5 + 0.5 * flow   # the flow bands (crystallisation favours some)


def fibres(rng, n=512):
    """Fibres around the circle: smooth noise in angle whose detail grows outward (growth-front
    nucleation adds fibres as the radius grows), and the flake's petal outline: a few low-order
    lobes with random phases. Returns (fibre(theta, rho) -> 0..1, outline(theta) -> 0..1)."""
    tabs = [rng.random(n) for _ in range(3)]
    lobes = [(k, rng.uniform(0.3, 1.0) / k ** 0.6, rng.uniform(0, 2 * math.pi)) for k in (3, 4, 5, 7)]

    def sample(tab, th, k):
        k = max(1, min(len(tab), int(round(k))))   # whole periods round the circle: it wraps
        u = (th / (2 * math.pi)) % 1.0 * k
        i0 = np.floor(u).astype(np.int32) % k
        i1 = (i0 + 1) % k
        f = u - np.floor(u)
        f = f * f * (3 - 2 * f)
        return tab[i0] * (1 - f) + tab[i1] * f

    def fibre(th, rho):
        out = 0.6 * sample(tabs[0], th, 18)
        out += 0.4 * sample(tabs[1], th, 40) * np.clip(rho * 1.5, 0, 1)
        return out

    norm = sum(a for _, a, _ in lobes)

    def outline(th):
        v = sum(a * np.cos(k * th + ph) for k, a, ph in lobes) / norm
        return 0.5 + 0.5 * v

    return fibre, outline


def needles(rng, n=4096):
    """Fine radiating needles: a smooth random value per angle at a high angular frequency, plus
    a coarser one for bundles. Returns g(theta, k) -> 0..1."""
    tab = rng.random(n)

    def g(th, k):
        k = max(1, min(n, int(round(k))))          # whole periods round the circle: it wraps
        u = (th / (2 * math.pi)) % 1.0 * k
        i0 = np.floor(u).astype(np.int32) % k
        f = u - np.floor(u)
        f = f * f * (3 - 2 * f)
        return tab[i0] * (1 - f) + tab[(i0 + 1) % k] * f

    return g


def flake(cv, x, y, t0, R, T, rng):
    """One cristobalite spherulite: a soft, lumpy, rounded patch, densest and whitest in the
    middle, thinning to a fuzzy edge where the glass shows through; its fibres radiate from the
    centre as a soft texture (low contrast, no bright rays). Its reveal: the front keeps the
    spherule's own outline as it grows."""
    g = needles(rng)
    _, lobe = fibres(rng)
    r_out = R * 1.3
    x0, y0 = max(0, int(x - r_out)), max(0, int(y - r_out))
    x1, y1 = min(cv.w, int(x + r_out)), min(cv.h, int(y + r_out))
    if x1 <= x0 or y1 <= y0:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    dx, dy = X - x, Y - y
    d = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    circ = 2 * math.pi * R
    fine = g(th, max(24, circ / (3.0 * SS)))              # fibres
    bundle = g(th + 1.7, max(8, circ / (14 * SS)))        # bundles of fibres
    blot = g(th + 5.3, max(5, circ / (30 * SS)))          # lumps of the outline
    reach = R * (0.78 + 0.18 * lobe(th) + 0.14 * blot) * (0.96 + 0.08 * bundle)
    rho = d / np.maximum(reach, 1e-3)
    fuzz = 0.18 + 0.12 * (1 - fine)                       # the edge feathers out fibre by fibre
    dens = np.clip((1.0 - rho) / fuzz, 0, 1) ** 1.2 * np.clip(1.05 - 0.35 * rho ** 2, 0, 1)
    tex = 0.86 + 0.08 * fine + 0.06 * bundle              # soft radial texture
    ring = 1.0 - 0.06 * np.exp(-((rho - 0.55) / 0.08) ** 2)   # a faint growth zone
    mask = (dens > 0.01).astype(np.float32)
    tilt = 0.25 * np.clip(rho, 0, 1)                      # a low dome: the patch is slightly raised
    nrm = np.dstack([np.cos(th) * tilt, np.sin(th) * tilt, np.ones_like(th)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    k = np.clip(nrm @ L, 0, 1)
    silk = np.clip(nrm @ half_vector(), 0, 1) ** 12 * (0.5 + 0.5 * bundle)
    core = np.clip(1 - rho, 0, 1)
    alb = mix(FLAKE_D, FLAKE_L, np.clip(0.35 + 0.6 * core ** 0.6, 0, 1)) * (tex * ring)[..., None]

    def shade(Xs, Ys):
        rgb = np.clip(alb * (0.45 + 0.55 * k)[..., None] + 0.12 * silk[..., None], 0, 1)
        return rgb, dens * 0.92, alb, nrm, 0.25

    t_px = (0.05 + 0.93 * (t0 + np.clip(rho, 0, 1.2) * R / V) / T).astype(np.float32)

    def tfun(Xs, Ys):
        return t_px[(Ys - y0 - 0.5).astype(np.int32), (Xs - x0 - 0.5).astype(np.int32)]

    cv.paint(x0, y0, x1, y1, mask, shade, t=tfun, shift=1.0)
    cm = cv.m[y0:y1, x0:x1]
    cm[:] = np.maximum(cm, np.clip(dens * 2, 0, 1))   # the whole spherule takes part in a burst


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    band = glass(cv)
    cv.base()
    w, h = cv.w, cv.h
    # JMAK nucleation; each flake's size is where its devitrification stopped, or half the way
    # to a neighbour that started earlier (they meet)
    span = 0.45 * max(w, h) / V
    nuclei = []
    for t in np.sort(rng.uniform(0, span, rng.poisson(rng.uniform(380, 480)))):
        x, y = rng.uniform(-0.02, 1.02) * w, rng.uniform(-0.02, 1.02) * h
        favoured = band[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))] ** 1.5
        if rng.random() < favoured and first_free(nuclei, V, x, y, t):
            nuclei.append((x, y, float(t)))
    sizes = rng.lognormal(math.log(30 * SS), 0.5, len(nuclei))
    R = sizes.copy()
    for i, (x, y, t) in enumerate(nuclei):
        for j, (a, b, s) in enumerate(nuclei):
            if i != j:
                d = math.hypot(x - a, y - b)
                # fronts meet where t_i + r_i = t_j + r_j along the line between them
                R[i] = min(R[i], max(5 * SS, 1.15 * (d + (s - t)) / 2 * V))   # they merge a little
    T = max(t + r / V for (_, _, t), r in zip(nuclei, R))
    for (x, y, t), r in sorted(zip(nuclei, R), key=lambda q: -q[0][2]):
        flake(cv, x, y, t, r, T, rng)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.18, 0.7)
    return cv.finish()
