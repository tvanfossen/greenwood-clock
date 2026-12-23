"""Quartz look-dev: water-clear rock-crystal points (hexagonal prisms with pyramidal terminations)
growing up out of a dark matrix, with internal reflections, faint rainbow inclusions and crisp
lit edges; back points dimmer for depth. Growth: van der Drift's competitive columnar growth
(geology.van_der_drift): columns nucleate together along the matrix's edge with random tilts and
grow at one speed; one whose tip runs into another stops, so the long survivors stand near
upright. Each point grows as its own outline from its base until the time the model stopped it.
Light (art.L, new every render) sets every face, edge and reflection."""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise, silhouette
from geology import van_der_drift

# rock crystal (faint cool cast, YIQ hue ~170) -> citrine (+160: ~-30, yellow) -> rose quartz (-110: ~60, pink)
TURNS = [0, 160, -110]

DEEP, PALE = hexc("070b12"), hexc("d8ecff")


def backdrop(cv):
    """Velvet dark behind, a rough matrix along the bottom; both present from the start."""
    n = noise(cv.rng, cv.w, cv.h, 120 * SS)
    f = noise(cv.rng, cv.w, cv.h, 12 * SS, 3)
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    v = Y / cv.h
    sky = mix(hexc("05070c"), hexc("141b28"), np.clip(0.4 + 0.6 * n - 0.3 * np.abs(X / cv.w - 0.5), 0, 1))
    edge = cv.h * (0.80 + 0.06 * (n - 0.5)) + 18 * SS * np.sin(X / (90 * SS) + 3 * n)
    rock = mix(hexc("16120f"), hexc("4a4038"), np.clip(f * 1.2 - 0.1 + 0.3 * (1 - v), 0, 1))
    inrock = np.clip((Y - edge) / (6 * SS), 0, 1)
    cv.rgb[:] = mix(sky, rock, inrock)
    cv.a[:] = 1.0
    cv.m[:] = 0.0
    cv.t[:] = 0.0   # the backdrop is all there from the first frame
    front = np.clip((Y - edge - 4 * SS) / (5 * SS), 0, 1).astype(np.float32)   # rock in front of the bases
    return edge, (cv.rgb.copy(), cv.t.copy(), front)


def glass(local, lam, spec_k, depth, phase, rainbow, k, rc):
    """Water-clear glass: nearly black through the middle of a face, bright where the face turns
    to the light and along its edges, one soft internal reflection, a faint rainbow inclusion;
    back points sink into a blue haze."""
    along, across = local
    edge = np.clip(np.abs(across - k) * 1.0, 0, 1)            # 0 at the face's middle
    rim = np.clip((np.abs(across) - 0.82) / 0.18, 0, 1)         # the silhouette catches light
    body = 0.02 + 0.85 * lam * (0.15 + 0.85 * edge ** 2) + 0.45 * rim
    base = mix(DEEP, PALE, np.clip(body, 0, 1))
    refl = np.exp(-((along - rc - across * 0.25 * np.cos(phase)) / 0.09) ** 2) * 0.18
    hue = along * 4.0 + across * 2.5 + phase
    rb = np.stack([0.5 + 0.5 * np.sin(hue), 0.5 + 0.5 * np.sin(hue + 2.1), 0.5 + 0.5 * np.sin(hue + 4.2)], -1)
    patch = np.clip(np.sin(along * 2.6 + phase * 1.7) * np.sin(across * 1.9 + phase), 0, 1) ** 2.5 * rainbow
    col = base + refl[..., None] * PALE + patch[..., None] * rb * 0.5 + spec_k
    # far points sink into a soft blue haze: a milky silhouette, not a wireframe
    return np.clip(col * depth ** 1.5 + hexc("2a3c56") * (1 - depth) * 1.1, 0, 1)


def point(cv, bx, by, ux, uy, length, width, depth, t0, span, rng, fade=1.0):
    px, py = -uy, ux
    tip = width * rng.uniform(0.75, 1.05)
    body = length - tip
    phase = rng.uniform(0, 6.28)
    rainbow = rng.uniform(0.3, 1.0) if rng.random() < 0.35 else 0.0
    # face strips across the width (hexagonal prism seen side on): left, centre, right
    strips = ((-0.5, -0.22, -0.85), (-0.22, 0.22, 0.0), (0.22, 0.5, 0.85))
    apex = (bx + ux * length, by + uy * length)

    def local(X, Y):
        along = ((X - bx) * ux + (Y - by) * uy) / length
        across = ((X - bx) * px + (Y - by) * py) / (width / 2)
        return along, across

    outline = [(bx + px * width * a + ux * l, by + py * width * a + uy * l) for a in (-0.5, 0.5) for l in (0, body)]
    tm = silhouette(outline + [apex], bx, by, t0, span)   # grows out of its base until the model stops it
    rc = 0.5 + 0.3 * float(L[0] * ux + L[1] * uy) + 0.12 * math.sin(phase)   # the inner reflection faces the light

    hv = half_vector()
    for a, b, k in strips:
        pa = (bx + px * width * a, by + py * width * a)
        pb = (bx + px * width * b, by + py * width * b)
        qa = (pa[0] + ux * body, pa[1] + uy * body)
        qb = (pb[0] + ux * body, pb[1] + uy * body)
        for pts, nrm in (
            ([pa, pb, qb, qa], np.array([px * k, py * k, 1.0 - 0.45 * abs(k)])),
            ([qa, qb, apex], np.array([px * k * 0.8 + ux * 0.55, py * k * 0.8 + uy * 0.55, 0.7])),
        ):
            nrm = nrm / np.linalg.norm(nrm)
            lam = max(0.0, float(nrm @ L))
            sp = max(0.0, float(nrm @ hv)) ** 30 * 0.8

            def shade(X, Y, lam=lam, sp=sp):
                g = glass(local(X, Y), lam, sp, depth, phase, rainbow, a + b, rc)
                return g, np.clip(0.55 + 0.45 * g.max(-1) + 0.35 * (1 - depth), 0, 1)

            cv.poly(pts, shade, t=tm)
    # crisp edges: the two outer silhouette lines and the face ridges, brightest on the lit side
    ew = 0.9 * SS
    lines = []
    for a in (-0.5, -0.22, 0.22, 0.5):
        p0 = (bx + px * width * a, by + py * width * a)
        p1 = (p0[0] + ux * body, p0[1] + uy * body)
        sn = np.array([px * np.sign(a), py * np.sign(a), 0.5])
        lit_side = max(0.0, float(sn @ L) / np.linalg.norm(sn))   # the edge facing the light shines
        lines += [(p0, p1, 0.2 + 0.65 * lit_side), (p1, apex, 0.35 + 0.6 * lit_side)]
    for (x0, y0), (x1, y1), k in lines:
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / ln * ew, dx / ln * ew
        cv.poly([(x0 - ox, y0 - oy), (x1 - ox, y1 - oy), (x1 + ox, y1 + oy), (x0 + ox, y0 + oy)],
                lambda X, Y, k=k: (np.clip(PALE * 1.1 * depth, 0, 1), k * depth ** 2.5 * fade), t=tm)


# depth layers: (substrate height as a fraction of the frame, size scale, depth brightness)
LAYERS = ((0.40, 0.45, 0.42), (0.58, 0.68, 0.66), (None, 1.0, 1.0))


def ridges(cv, rng, ys):
    """Hazy far ridges of matrix at the back layers' substrate heights (background)."""
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    for k, y0 in enumerate(ys):
        line = y0 + 14 * SS * np.sin(X / (rng.uniform(70, 130) * SS) + rng.uniform(0, 6)) + 10 * SS * noise(rng, cv.w, cv.h, 60 * SS)
        under = np.clip((Y - line) / (4 * SS), 0, 1) * np.clip(1 - (Y - line) / (90 * SS), 0, 1) ** 0.6
        tint = mix(hexc("1a2232"), hexc("2a2620"), 0.35 + 0.3 * k)
        cv.rgb[:] = cv.rgb * (1 - under[..., None] * 0.85) + tint * under[..., None] * 0.85


def cluster(cv, rng, cx, half, base_y, scale, depth):
    """One van der Drift competition on a short stretch of substrate; returns its columns."""
    col_w = rng.uniform(24, 30) * SS * scale
    n = max(4, int(2 * half / col_w * rng.uniform(1.5, 1.9)))
    xs = np.sort(rng.uniform(cx - half, cx + half, n))
    ys = base_y(xs) + rng.uniform(0, 8, n) * SS * scale
    bases = np.stack([xs, ys], 1)
    normals = np.tile([0.0, -1.0], (n, 1))
    axes, length, stop, _ = van_der_drift(rng, bases, normals, 1.0, col_w, 0.6 * cv.h * scale,
                                          tilt_sd=rng.uniform(0.45, 0.65))
    return [(depth, bases[i], axes[i], length[i], stop[i], col_w, scale) for i in range(n) if length[i] > 0.4 * col_w]


def render(seed=1):
    cv = Canvas(seed)
    rng = cv.rng
    edge, (rock_rgb, rock_t, front) = backdrop(cv)
    back_ys = [(f + rng.uniform(-0.04, 0.04)) * cv.h for f, _, _ in LAYERS[:2]]
    ridges(cv, rng, back_ys)
    cv.base()
    cols = []
    for k, (_, scale, depth) in enumerate(LAYERS):
        if k < 2:
            y0 = back_ys[k]
            base_y = lambda xs, y0=y0: y0 + 6 * SS * np.sin(xs / (90 * SS))
        else:
            base_y = lambda xs: np.array([float(edge[min(cv.h - 1, int(cv.h * 0.88)), int(np.clip(x, 0, cv.w - 1))])
                                          for x in xs]) + 10 * SS
        n_cl = int(rng.integers(3, 6))
        for cx in np.sort(rng.uniform(-0.02, 1.02, n_cl)) * cv.w:
            half = rng.uniform(130, 260) * SS * scale
            cols += cluster(cv, rng, cx, half, base_y, scale, depth * rng.uniform(0.9, 1.05))
    t_end = max(c[4] for c in cols)
    for depth, b, u, length, stop, col_w, scale in sorted(cols, key=lambda c: c[0]):
        grown = min(1.0, length / (0.45 * cv.h * scale))   # survivors widen into the losers' room
        wd = col_w * (1.5 + 2.4 * grown) * rng.uniform(0.9, 1.1)
        fade = 0.3 + 0.7 * min(1.0, 3.0 * grown)   # short, buried losers: faint edges, no white scribble
        point(cv, b[0], b[1], u[0], u[1], length + 0.6 * wd, wd, float(np.clip(depth, 0.1, 1.0)),
              0.07, 0.9 * stop / t_end, rng, fade)
    # the matrix in front: front points grow up out of the rock, not over it
    cv.rgb[:] = cv.rgb * (1 - front[..., None]) + rock_rgb * front[..., None]
    cv.m[:] = cv.m * (1 - front)
    cv.t[:] = np.where(front > 0.5, rock_t, cv.t)
    cv.tc[:] = np.where(front > 0.5, np.inf, cv.tc)
    cv.glow(5, 0.35, 0.62)
    return cv.finish()
