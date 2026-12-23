"""Malachite look-dev: a polished slab of botryoidal malachite grown over a rusty goethite /
limonite host.

Growth (geology.py): eyes nucleate at a constant rate in the still-untransformed slab and grow as
spherulites at one speed until their fronts meet (JMAK; Gránásy et al. 2005: spherulites grow
with an isotropic, steady front), so where the eyes sit, how big each gets and where grains meet
all come out of the run. Each eye's growth layers are rhythmic bands at Liesegang spacing
(Jablczynski: x_(n+1) = x_n (1 + p), p drawn per eye), so bands widen outward from the eye.
The latest-arriving pockets (the last few percent of the slab) stay host rock: the botryoids
never quite close there. Light: the per-render key light L. Malachite's radial fibres give a
chatoyant sheen, brightest where the fibres run across the light's direction (faded out near each
eye, where the fibres are too short to show it); the polish's glare sits toward the light.

Also the shared slab helpers (field_paint, fade_paint, host_rock, seams) used by my other field
formations (rhodochrosite, turquoise, agate, opal, labradorite).
"""

import math

import numpy as np
from PIL import Image

from art import SS, Canvas, L, hexc, mix, noise
from fieldkit import blur
from geology import first_free, impinge

# malachite has no colour varieties: the bursts only step to a yellower grass green and a deeper
# bluish (emerald / azurite-side) green
TURNS = [0, 28, -16]   # malachite green -> yellow-green -> deep bluish green
LAST_GBUFFER = None

# polished malachite: near-black green, bottle green, mid green, soft pale green (no neon)
DEEP, DARK, MID, LIGHT = hexc("041a0e"), hexc("0b3f24"), hexc("1c6e45"), hexc("4f9c76")
V = 1.0          # front speed (canvas px per time unit): times are in px of growth
X0 = 3.0 * SS    # an eye's solid core before the first band (rhodochrosite's import)
CORE = 9.0 * SS  # malachite's own: the eye's fibres start here (no fine rings in the middle)


# ---------------------------------------------------------------- shared slab helpers

def smooth_up(a, w, h):
    """Bicubic upsample of a coarse float field to (w, h)."""
    lo, hi = float(a.min()), float(a.max())
    img = Image.fromarray(((a - lo) / (hi - lo + 1e-9) * 65535).astype(np.uint16))
    big = np.asarray(img.convert("I").resize((w, h), Image.BICUBIC), np.float32) / 65535.0
    return lo + big * (hi - lo)


def hash_band(i):
    """A repeatable 0..1 value per band index."""
    x = np.sin(i * 12.9898 + 78.233) * 43758.5453
    return x - np.floor(x)


def host_rock(rng, cv, X, Y, dark, light, scale=26, relief=1.0):
    """A shaded host-rock backdrop: mottled between two tones, bumpy relief lit from L, a few
    pale specks. Returns (rgb, albedo, normal)."""
    w, h = cv.w, cv.h
    big = noise(rng, w, h, 140 * SS, 3)
    mid = noise(rng, w, h, scale * SS, 3)
    fine = noise(rng, w, h, 5 * SS, 2)
    alb = mix(hexc(dark), hexc(light), np.clip(0.15 + 0.9 * big * (0.55 + 0.7 * mid), 0, 1))
    grit = noise(rng, w, h, 2 * SS, 1)
    alb = alb * (0.8 + 0.28 * fine + 0.14 * (grit - 0.5))[..., None]
    hgt = (0.5 * big + 0.35 * mid + 0.15 * fine) * 18 * SS * relief
    gy, gx = np.gradient(hgt)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L.astype(np.float32), 0, 1)
    rgb = alb * (0.35 + 0.75 * lam)[..., None]
    return np.clip(rgb, 0, 1), alb, nrm


def seams(owner, r):
    """A soft 0..1 line where two grains (owner ids) meet, about r canvas px wide."""
    edge = np.zeros(owner.shape, np.float32)
    edge[:, :-1] += owner[:, :-1] != owner[:, 1:]
    edge[:-1, :] += owner[:-1, :] != owner[1:, :]
    return np.clip(blur(np.clip(edge, 0, 1), r) * (2 * r + 1) * 0.6, 0, 1)


def background(cv, rgb, alb=None, nrm=None, gloss=0.2):
    """Write the backdrop over the whole canvas, present from frame 0, and close it with base()."""
    cv.rgb[:] = np.clip(rgb, 0, 1)
    cv.a[:] = 1.0
    cv.t[:] = 0.0
    cv.alb[:] = rgb if alb is None else alb
    cv.nrm[:] = (0.0, 0.0, 1.0) if nrm is None else nrm
    cv.gl[:] = gloss
    cv.base()


def field_paint(cv, rgb, t, alpha=1.0, alb=None, nrm=None, gloss=0.5, shift=1.0):
    """Paint a whole-canvas subject (one crystal: one time function) from arrays: colour rgb,
    coverage alpha, reveal time t (arrays at canvas size), and its surface data."""
    t = np.asarray(t, np.float32)
    alb = rgb if alb is None else alb
    nrm = (0.0, 0.0, 1.0) if nrm is None else nrm
    mask = np.ones((cv.h, cv.w), np.float32)
    cv.paint(0, 0, cv.w, cv.h, mask, lambda X, Y: (rgb, alpha, alb, nrm, gloss), t=lambda X, Y: t, shift=shift)


def fade_paint(cv, rgb, t, alpha, steps=(0.35, 0.7, 1.0), dt=0.03, alb=None, nrm=None, gloss=0.5,
               composited=False):
    """A subject that fades in where it arrives instead of switching on: painted as a stack of
    layers from faint to full (each its own crystal, dt later than the last), so the player shows
    the faint layer first, then the stronger ones (art.Canvas keeps up to DEPTH under layers).
    alpha is the subject's own coverage; its colour is composited over the backdrop first (or,
    with composited=True, rgb already is the final colour, e.g. backdrop + additive light)."""
    a = np.broadcast_to(np.asarray(alpha, np.float32), (cv.h, cv.w))
    target = rgb if composited else cv.b_rgb * (1 - a[..., None]) + rgb * a[..., None]
    on = (a > 0.02).astype(np.float32)
    alb = rgb if alb is None else alb
    nrm = (0.0, 0.0, 1.0) if nrm is None else nrm
    for k, f in enumerate(steps):
        col = cv.b_rgb + (target - cv.b_rgb) * f
        tk = np.asarray(t + dt * (k - len(steps) + 1), np.float32)
        tk = np.maximum(tk, 0.0)
        # bind per layer: each layer must be its own time function (its own crystal)
        cv.paint(0, 0, cv.w, cv.h, on, lambda X, Y, c=col: (c, 1.0, alb, nrm, gloss),
                 t=lambda X, Y, tk=tk: tk, shift=a * f)


# ---------------------------------------------------------------- malachite

def nucleate(rng, w, h):
    """JMAK nucleation over a margin around the slab: a constant rate in time, kept only where no
    earlier eye's front has already arrived (so later eyes squeeze into the gaps)."""
    span = 1.5 * max(w, h) / V
    n = rng.poisson(rng.uniform(26, 40))
    out = []
    for t in np.sort(rng.uniform(0, span, n)):
        x, y = rng.uniform(-0.2, 1.2) * w, rng.uniform(-0.2, 1.2) * h
        if first_free(out, V, x, y, t):
            out.append((x, y, float(t)))
    return out


def bands(dist, p, seed, warp):
    """Band tone at distance dist from its eye with Liesegang coefficient p: the band index is
    log(d/core)/log(1+p); each band eases into the next; where bands get finer than ~2 screen px
    the tone fades to their average (no ringing near the eye)."""
    d = np.maximum(dist, CORE)
    ph = np.log(d / CORE) / np.log1p(p) + 0.8 * (warp - 0.5)
    band = np.floor(ph)
    f = ph - band

    def tone_of(b):
        v = hash_band(b + 31 * seed)
        v2 = hash_band(np.floor(b / 6.0) + 17 * seed)
        t = np.clip(0.08 + 0.85 * (0.6 * v + 0.4 * v2) ** 1.6, 0, 1)
        return np.where(v < 0.14, 0.02, t)

    ramp = np.clip((f - 0.7) / 0.3, 0, 1)
    ramp = ramp * ramp * (3 - 2 * ramp)
    tone = tone_of(band) * (1 - ramp) + tone_of(band + 1) * ramp
    width = d * p                                   # band width in canvas px
    fine = np.clip((5.0 - width) / 3.0, 0, 1)       # under ~2 screen px: average out
    return tone * (1 - fine) + 0.4 * fine


def tone_colour(tone):
    """Band tone 0..1 -> malachite colour through deep, dark, mid and light green."""
    stops = np.stack([DEEP, DARK, MID, LIGHT])
    x = np.clip(tone, 0, 1) * 3
    i = np.clip(np.floor(x).astype(np.int32), 0, 2)
    f = (x - i)[..., None]
    return stops[i] + (stops[i + 1] - stops[i]) * f


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    # host: rusty brown goethite / limonite with a little black manganese, lit from L
    rock, ralb, rnrm = host_rock(rng, cv, X, Y, "1d130c", "6a4a2c")
    background(cv, rock, ralb, rnrm, 0.15)

    nuclei = nucleate(rng, w, h)
    p = rng.uniform(0.025, 0.05, len(nuclei))
    warp = noise(rng, w, h, 220 * SS)
    wob = noise(rng, w, h, 40 * SS, 3)
    # fronts wobble a little (impurities): distort the plane before the growth model sees it
    Xw = X + 70 * SS * (warp - 0.5) + 7 * SS * (wob - 0.5)
    Yw = Y + 70 * SS * (noise(rng, w, h, 220 * SS) - 0.5) + 7 * SS * (wob - 0.5)
    arrival, owner = impinge(Xw, Yw, nuclei, V)
    nx = np.array([n[0] for n in nuclei], np.float32)
    ny = np.array([n[1] for n in nuclei], np.float32)
    nt = np.array([n[2] for n in nuclei], np.float32)
    dist = (arrival - nt[owner]) * V
    tone = bands(dist, p[owner], seed, wob)
    alb = tone_colour(tone)
    # each eye's centre: a soft, slightly paler fibrous core (no ring pattern)
    core = np.clip(1 - dist / CORE, 0, 1)
    alb = mix(alb, MID * 0.9, core * 0.8)
    alb = alb * (0.92 + 0.12 * noise(rng, w, h, 6 * SS, 2))[..., None]
    # chatoyancy: fibres run radially from each eye; they shine where they lie across the light,
    # faded in over the first ~25 px of each eye (no pinwheel at the centre)
    phi = np.arctan2(Yw - ny[owner], Xw - nx[owner])
    az = math.atan2(L[1], L[0])
    sheen = np.abs(np.sin(phi - az)) ** 4 * (0.55 + 0.45 * L[2])
    sheen = smooth_up(sheen[::4, ::4], w, h) * np.clip((dist - CORE) / (40 * SS), 0, 1)
    col = alb * (0.72 + 0.5 * sheen)[..., None] + 0.05 * sheen[..., None]
    # grain boundaries: a thin dark seam where two eyes' fronts met
    col = mix(col, DEEP, seams(owner, 1) * 0.75)
    # the polish's glare, toward the light
    gx, gy = (0.5 + 0.45 * L[0]) * w, (0.5 + 0.45 * L[1]) * h
    glare = np.exp(-(((X - gx) / (0.45 * w)) ** 2 + ((Y - gy) / (0.4 * h)) ** 2)) * (1 - L[2]) * 0.5
    col = col * (0.9 + 0.1 * L[2]) + 0.08 * glare[..., None]

    # the slab: the last few percent of the area to be reached stays host rock; a darker velvety
    # rim where a botryoid's front stopped short of it
    lo, hi = float(arrival.min()), float(np.percentile(arrival, 94))
    cover = np.clip((hi - arrival) / (3 * SS), 0, 1)
    rim = np.clip(1 - (hi - arrival) / (10 * SS), 0, 1) * cover
    col = mix(col, DEEP, rim * 0.6)
    t = np.clip((arrival - lo) / (hi - lo + 1e-6), 0, 1) * 0.97
    nrm = np.dstack([0.08 * np.cos(phi), 0.08 * np.sin(phi), np.ones_like(phi)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    field_paint(cv, np.clip(col, 0, 1), t, alpha=cover, alb=alb, nrm=nrm, gloss=0.6)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.1, 0.78)
    return cv.finish()
