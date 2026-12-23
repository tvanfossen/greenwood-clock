"""Celestite look-dev: a geode lined with pale sky-blue bladed crystals, the cavity filling the
frame, inside a white quartz/chalcedony rind.

Growth:
- The blades: competitive columnar growth from the rind (van der Drift 1967;
  geology.van_der_drift): blades nucleated along the rind with random tilts grow at one speed;
  those that run into a neighbour stop, so the long survivors point into the cavity.
- The back wall: small tablets nucleating at random times and places on the cavity floor (JMAK
  nucleation, Kolmogorov 1937, Johnson & Mehl 1939, Avrami 1939).
Each crystal reveals as its own outline growing from its base or centre."""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, hull, mix, noise, silhouette
from geology import first_free, poisson_nuclei, van_der_drift

# sky blue (YIQ hue ~174) -> blue-violet (Madagascar celestine, ~130) -> pale lavender (~95)
TURNS = [0, -45, -80]
LAST_GBUFFER = None

PALE, SKY, DEEP = hexc("cfe4f3"), hexc("8fbce0"), hexc("4a7fb5")
RIND_Q = 0.93
HAZE = hexc("15263b")


def shell(cv, cx, cy, rx, ry):
    """Dark host rock, the banded white rind, and the shadowed cavity floor."""
    rng = cv.rng
    n = noise(rng, cv.w, cv.h, 90 * SS)
    f = noise(rng, cv.w, cv.h, 6 * SS, 3)
    ys, xs = np.mgrid[0:cv.h, 0:cv.w].astype(np.float32)
    dx, dy = (xs - cx) / rx, (ys - cy) / ry
    q = np.sqrt(dx * dx + dy * dy) + 0.03 * (n - 0.5)
    rock = q > 1.0
    rind = (q > RIND_Q) & ~rock
    band = 0.5 + 0.5 * np.sin(q * 340 + 4 * n)
    rind_alb = mix(hexc("5c6672"), hexc("8e98a4"), band) * (0.9 + 0.15 * f)[..., None]   # muted, not a white frame
    rock_alb = mix(hexc("141518"), hexc("3a3836"), np.clip(n * 1.2 - 0.2, 0, 1))
    floor_alb = mix(hexc("17263a"), hexc("3a5a78"), np.clip((q - 0.1) / 0.75, 0, 1)) * (0.9 + 0.15 * f)[..., None]
    alb = np.where(rock[..., None], rock_alb, np.where(rind[..., None], rind_alb, floor_alb))
    r = np.maximum(np.hypot(dx, dy), 1e-3)
    tilt = np.where(rind, 0.5 * (q - (1 + RIND_Q) / 2) / (1 - RIND_Q), 0.0)   # the rind rounds over
    nrm = np.dstack([dx / r * tilt, dy / r * tilt, np.ones_like(q)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = alb * (0.3 + 0.75 * lam)[..., None]
    cv.alb[:], cv.nrm[:] = alb, nrm
    cv.gl[:] = np.where(rind, 0.35, 0.1)
    cv.a[:] = 1.0
    cv.t[:] = 0.0   # the whole hollow is there from the first frame
    cv.m[:] = 0.0


def blade_faces(bx, by, ux, uy, length, width, phi):
    """A tabular blade from its base: the broad face, a narrow side strip, a chisel tip."""
    px, py = -uy, ux
    hw = width / 2
    tip_len = width * 1.1
    body = max(length - tip_len, width * 0.3)
    a0, a1 = np.array([bx, by]), np.array([bx + ux * body, by + uy * body])
    tip = np.array([bx + ux * length, by + uy * length])
    p = np.array([px, py])
    s = 1.0 if phi > 0 else -1.0
    side = 0.16 * width * s
    broad = [a0 + p * hw, a1 + p * hw, a1 - p * hw, a0 - p * hw]
    strip = [a0 + p * hw * s, a1 + p * hw * s, a1 + p * (hw * s + side), a0 + p * (hw * s + side)]
    chisel = [a1 + p * hw, tip + p * hw * 0.08, tip - p * hw * 0.08, a1 - p * hw]
    n_broad = np.array([px * math.sin(phi), py * math.sin(phi), math.cos(phi)])
    n_side = np.array([px * s * 0.9, py * s * 0.9, 0.35])
    n_tip = n_broad * 0.6 + np.array([ux, uy, 0.0]) * 0.8
    return [(broad, n_broad), (strip, n_side), (chisel, n_tip)], np.vstack(broad + strip + chisel)


def crystal_shader(n, bx, by, ux, uy, length, depth):
    """Translucent sky-blue: whiter at the base, deeper toward the tip, fine growth streaks
    along the axis, a soft glow on the lit side, bright edges."""
    n = n / np.linalg.norm(n)
    lam = max(0.0, float(n @ L))
    sp = max(0.0, float(n @ half_vector()))

    def f(X, Y):
        u = np.clip(((X - bx) * ux + (Y - by) * uy) / max(length, 1.0), 0, 1)
        w = (X - bx) * -uy + (Y - by) * ux
        streak = 0.5 + 0.5 * np.sin(w * 0.35 / SS + 2 * np.sin(u * 5))
        alb = mix(PALE, mix(SKY, DEEP, u ** 1.5), np.clip(0.45 + 0.55 * u, 0, 1)) * (0.95 + 0.06 * streak)[..., None]
        glow = SKY * (0.18 * (1 - lam))   # light through the blade on its shadowed faces
        col = alb * (0.3 + 0.76 * lam) + glow + alb * (0.22 * (1 - u) * lam)[..., None] + (0.55 * sp ** 60 + 0.08 * sp ** 6)
        col = col * (0.35 + 0.65 * depth) + HAZE * (0.55 * (1 - depth))   # deep in the cavity: dim and hazy
        return np.clip(col, 0, 1), 0.88, alb, n, 0.7

    return f


def shadow(cv, pts, tm, off):
    """The blade's soft shadow on what lies behind it, cast away from the light; it arrives with
    the blade (same time function) and never takes part in a burst."""
    ln = max(1e-3, math.hypot(L[0], L[1]))
    k = off * min(1.5, ln / max(L[2], 0.3))
    sh = [(px - L[0] / ln * k, py - L[1] / ln * k) for px, py in hull(np.asarray(pts, np.float64))]
    cv.poly(sh, lambda X, Y: (np.zeros(3, np.float32), 0.42), t=tm, feather=5 * SS, shift=0.0)


def back_wall(cv, rng, cx, cy, rx, ry):
    """Blades on the cavity floor (JMAK: nucleating where the floor is still bare, each as big as
    the room before it meets its neighbours), fewer and larger, dim and hazy toward the deep centre,
    foreshortened there (seen more end-on); painted from the deep centre outward."""
    v = 120.0
    nuc = []
    for x, y, t in poisson_nuclei(rng, rng.uniform(380, 440), 0.8, 1024, 600):
        q = math.hypot((x * SS - cx) / rx, (y * SS - cy) / ry)
        if q < RIND_Q - 0.05 and first_free(nuc, v, x, y, t):
            nuc.append((x, y, t))
    P = np.array(nuc)
    d = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    meet = (d + v * (P[None, :, 2] - P[:, None, 2])) / 2
    np.fill_diagonal(meet, np.inf)
    room = np.minimum(meet.min(1), v * (1 - P[:, 2]))
    qs = np.hypot((P[:, 0] * SS - cx) / rx, (P[:, 1] * SS - cy) / ry)
    for i in np.argsort(qs):
        x, y, t = nuc[i]
        q = qs[i]
        depth = float(np.clip(q / (RIND_Q - 0.05), 0.0, 1.0)) ** 0.9
        a = math.atan2(cy - y * SS, cx - x * SS) + rng.normal(0, 0.35)   # leaning in toward the centre
        ux, uy = math.cos(a), math.sin(a)
        length = float(np.clip(4.2 * room[i], 55, 230)) * SS * (0.55 + 0.45 * depth)
        width = length * rng.uniform(0.3, 0.42)
        bx, by = x * SS - ux * length / 2, y * SS - uy * length / 2
        faces, pts = blade_faces(bx, by, ux, uy, length, width, rng.uniform(-1.0, 1.0))
        tm = silhouette(pts, x * SS, y * SS, 0.1 + 0.55 * t, max(0.06, min(0.3, room[i] / v)))
        shadow(cv, pts, tm, (10 + 14 * depth) * SS)
        for poly, n in faces:
            cv.poly(poly, crystal_shader(n, bx, by, ux, uy, length, depth), t=tm)


def blades(cv, rng, cx, cy, rx, ry):
    """Blades from the rind by van der Drift's competition, losers first, survivors on top."""
    nb = int(rng.integers(55, 80))
    phi = np.sort(rng.uniform(0, 2 * math.pi, nb))
    bases = np.column_stack([cx + RIND_Q * rx * np.cos(phi), cy + RIND_Q * ry * np.sin(phi)]) / SS
    nrm = np.column_stack([-np.cos(phi) / rx, -np.sin(phi) / ry])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    width = rng.uniform(46, 62)
    speed = rng.uniform(260, 340)
    hollow = rng.uniform(0.3, 0.45)
    axes, lengths, stops, _tilt = van_der_drift(
        rng, bases, nrm, speed, width, 1.0, tilt_sd=0.4,
        blockers=lambda x, y: math.hypot((x * SS - cx) / rx, (y * SS - cy) / ry) < hollow)
    for i in np.argsort(lengths):
        if lengths[i] < width * 0.25:
            continue
        bx, by = bases[i] * SS
        ux, uy = axes[i]
        length = lengths[i] * SS
        faces, pts = blade_faces(bx, by, ux, uy, length, width * SS * rng.uniform(0.8, 1.15), rng.uniform(-1.1, 1.1))
        tm = silhouette(pts, bx, by, 0.08 + 0.05 * rng.random(), 0.85 * stops[i])   # grows from its base
        shadow(cv, pts, tm, 26 * SS)
        for poly, n in faces:
            cv.poly(poly, crystal_shader(n, bx, by, ux, uy, length, 1.0), t=tm)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    cx, cy, rx, ry = 512 * SS, 300 * SS, rng.uniform(680, 740) * SS, rng.uniform(430, 470) * SS
    shell(cv, cx, cy, rx, ry)
    cv.base()
    back_wall(cv, rng, cx, cy, rx, ry)
    blades(cv, rng, cx, cy, rx, ry)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.25, 0.75)
    return cv.finish()
