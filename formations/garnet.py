"""Garnet look-dev: almandine porphyroblasts in mica schist.

Growth: JMAK nucleation and growth (Kolmogorov 1937; Johnson & Mehl 1939; Avrami 1939; geology.py):
nuclei appear at a constant rate where the rock is still untransformed, each garnet grows at a
constant radial speed from its own nucleation time, and stops where it impinges on a neighbour (or
exhausts its supply), so early nuclei become the big crystals. Every seed re-runs the model.
Habit: rhombic dodecahedron {110}, icositetrahedron (trapezohedron) {211}, or the two combined,
each built as a true convex polyhedron, randomly oriented and lit face by face from the render's
random light (art.L): lit faces glow wine-red, faces turned away go near black, sharp speculars.
The schist's foliation wraps around each crystal (potential flow around an obstacle), its mica
flakes glitter where their tilt meets the light's half-vector, and each garnet casts a soft
contact shadow away from the light.
"""

import itertools
import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise, silhouette
from geology import first_free, poisson_nuclei

# almandine (wine red, YIQ hue ~20) -> spessartine (-35: ~-15, orange) -> tsavorite (-150: ~-130, green)
TURNS = [0, -35, -150]
LAST_GBUFFER = None

DARK = hexc("0c0003")
WINE = hexc("4a0410")
RED = hexc("8e0c1f")
GLOW = hexc("d22a3c")


# ------------------------------------------------------------------ polyhedra

def _normals_110():
    out = []
    for k in range(3):
        i, j = (k + 1) % 3, (k + 2) % 3
        for si, sj in itertools.product((1, -1), (1, -1)):
            n = np.zeros(3)
            n[i], n[j] = si, sj
            out.append(n / np.linalg.norm(n))
    return out


def _normals_211():
    out = set()
    for perm in set(itertools.permutations((2, 1, 1))):
        for signs in itertools.product((1, -1), repeat=3):
            out.add(tuple(p * s for p, s in zip(perm, signs)))
    return [np.array(n, float) / math.sqrt(6) for n in sorted(out)]


def polyhedron(planes):
    """Convex polyhedron from (normal, distance) half-spaces: faces as (normal, ordered vertices),
    scaled to circumradius 1."""
    ns = np.array([p[0] for p in planes])
    ds = np.array([p[1] for p in planes])
    verts = []
    for a, b, c in itertools.combinations(range(len(planes)), 3):
        m = ns[[a, b, c]]
        if abs(np.linalg.det(m)) < 1e-6:
            continue
        v = np.linalg.solve(m, ds[[a, b, c]])
        if np.all(ns @ v <= ds + 1e-6) and not any(np.allclose(v, w, atol=1e-6) for w in verts):
            verts.append(v)
    verts = np.array(verts)
    faces = []
    for n, d in zip(ns, ds):
        on = verts[np.abs(verts @ n - d) < 1e-5]
        if len(on) < 3:
            continue
        c = on.mean(0)
        u = on[0] - c
        u /= np.linalg.norm(u)
        w = np.cross(n, u)
        order = np.argsort([math.atan2((p - c) @ w, (p - c) @ u) for p in on])
        faces.append((n, on[order]))
    r = np.max(np.linalg.norm(verts, axis=1))
    return [(n, v / r) for n, v in faces], verts / r


N110, N211 = _normals_110(), _normals_211()
FORMS = {
    "dodecahedron": polyhedron([(n, 1.0) for n in N110]),
    "trapezohedron": polyhedron([(n, 1.0) for n in N211]),
    "combined": polyhedron([(n, 1.0) for n in N110] + [(n, 1.045) for n in N211]),
}


def rotation(rng):
    u1, u2, u3 = rng.random(), rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
    a, b = math.sqrt(1 - u1), math.sqrt(u1)
    x, y, z, w = a * math.sin(u2), a * math.cos(u2), b * math.sin(u3), b * math.cos(u3)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


# ------------------------------------------------------------------ growth model

def grow(rng, w, h):
    """JMAK nucleation and growth in model time 0..1: garnets (x, y, r, t_nucleate, t_stop)."""
    v = 0.2 * h                           # radial speed (canvas px per unit model time)
    rate = rng.uniform(16, 28) / 0.65     # nuclei per unit time over the frame
    nuclei = []
    for x, y, t in poisson_nuclei(rng, rate, 0.65, w, h):
        if first_free(nuclei, v * 1.25, x, y, t):
            nuclei.append((x, y, t))
    n = len(nuclei)
    xs = np.array([p[0] for p in nuclei])
    ys = np.array([p[1] for p in nuclei])
    t0 = np.array([p[2] for p in nuclei])
    cap = v * rng.uniform(0.45, 0.85, n)  # supply exhausted (diffusion-limited catchment)
    r = np.zeros(n)
    stop = np.full(n, 1.0)
    alive = np.ones(n, bool)
    d = np.hypot(xs[:, None] - xs[None], ys[:, None] - ys[None])
    np.fill_diagonal(d, np.inf)
    for t in np.linspace(0, 1, 400):
        now = alive & (t >= t0)
        r[now] = v * (t - t0[now])
        touch = (r[:, None] + r[None] >= 0.9 * d) & (r[:, None] > 0) & (r[None] > 0)
        hit = (touch.any(1) | (r >= cap)) & alive
        stop[hit] = t
        alive &= ~hit
    r = np.where(alive, v * (1 - t0), r)
    return [(xs[i], ys[i], r[i], t0[i], stop[i]) for i in range(n) if r[i] > 6 * SS]


def model_time(t):
    """Model time 0..1 to reveal time: the schist is laid in 0..0.1, garnets after."""
    return 0.1 + 0.88 * t


# ------------------------------------------------------------------ schist

def schist(cv, garnets):
    """Lay the schist with straight foliation (the background) and return the same schist with
    its foliation flowed around the grown garnets, laid as the crystals push it aside."""
    X, Y = cv.grid(0, 0, cv.w, cv.h)
    rng = cv.rng
    ang = rng.uniform(-0.5, 0.5)                    # foliation direction
    fx, fy = math.cos(ang), math.sin(ang)
    nx, ny = -fy, fx                                 # across the foliation
    n = noise(rng, cv.w, cv.h, 200 * SS)
    n2 = noise(rng, cv.w, cv.h, 60 * SS)
    f = noise(rng, cv.w, cv.h, 7 * SS, 3)
    lam_px = rng.uniform(22, 34) * SS
    a1, a2 = rng.uniform(0, 6.3, 2)
    k = rng.random((cv.h, cv.w)) > 0.975
    k = k | np.roll(k, 1, 0) | np.roll(k, 1, 1)   # mica flakes a few pixels across
    tx, ty = rng.normal(0, 0.3, (cv.h // 2 + 1, cv.w // 2 + 1)), rng.normal(0, 0.3, (cv.h // 2 + 1, cv.w // 2 + 1))
    tx = np.repeat(np.repeat(tx, 2, 0), 2, 1)[:cv.h, :cv.w]
    ty = np.repeat(np.repeat(ty, 2, 0), 2, 1)[:cv.h, :cv.w]
    hv = half_vector()
    nz = 1.0 / np.sqrt(1 + tx * tx + ty * ty)
    flash = np.clip(tx * nz * hv[0] + ty * nz * hv[1] + nz * hv[2], 0, 1) ** 70
    muscovite, biotite, quartz = hexc("9b968a"), hexc("4a3a2c"), hexc("75706a")

    def paint(psi):
        phase = 2 * math.pi * psi / lam_px + 7.0 * n + 2.5 * n2
        band = 0.5 + 0.5 * (0.5 * np.sin(phase) + 0.3 * np.sin(2.3 * phase + a1 + 3 * n2)
                            + 0.2 * np.sin(5.1 * phase + a2 + 6 * n))   # irregular layers and lenses
        crenu = np.sin(2 * math.pi * psi / (5.0 * SS) + 9 * n2 + 4 * np.sin((X * fx + Y * fy) / (20 * SS)))
        slope = np.cos(phase) * 0.1                 # low uneven ridges, shaded from the light
        lit = np.clip(0.62 + 0.4 * (slope * (L[0] * nx + L[1] * ny)) + 0.25 * (L[2] - 0.7), 0.2, 1.1)
        col = mix(biotite, muscovite, np.clip(0.28 + 0.42 * band + 0.4 * (f - 0.5) + 0.03 * crenu, 0, 1))
        col = mix(col, hexc("6b4a30"), np.clip((n - 0.55) * 3.0, 0, 1) * 0.5)   # iron staining
        col = mix(col, quartz, np.clip((n2 - 0.6) * 2.5, 0, 1) * 0.45)
        alb = col.copy()                             # unlit colour, for the surface data
        col = col * lit[..., None]
        # mica: a satin sheen along the foliation where it faces the light, and flakes that flash
        sheen = np.clip(0.5 + 0.5 * np.cos(phase), 0, 1) * max(0.0, float(hv[2])) ** 6
        col = col + (0.14 * sheen * (0.5 + f))[..., None] * np.array([0.95, 0.93, 0.88])
        col = col + (k * flash * 1.3)[..., None] * np.array([1.0, 0.97, 0.9])
        nv = np.dstack([slope * nx, slope * ny, np.ones_like(slope)])
        nv /= np.linalg.norm(nv, axis=2, keepdims=True)
        gl = 0.25 + 0.35 * np.clip(0.5 + 0.5 * np.cos(phase), 0, 1) + 0.4 * k
        return np.clip(col, 0, 1).astype(np.float32), (np.clip(alb, 0, 1).astype(np.float32), nv.astype(np.float32),
                                                       gl.astype(np.float32))

    straight = (X * nx + Y * ny).astype(np.float32)
    psi = straight.copy()
    when = np.full(X.shape, np.inf, np.float32)     # when the bending reaches each pixel
    for x, y, r, t_n, t_s in garnets:                # flow around each porphyroblast
        R = 1.03 * r
        wi = (X - x) * nx + (Y - y) * ny
        dist = np.hypot(X - x, Y - y)
        d2 = np.maximum(dist * dist, R * R)
        zone = np.clip(1 - (dist - 1.3 * R) / (0.7 * R), 0, 1)   # no bending past 2R
        psi -= (zone * R * R * wi / d2).astype(np.float32)
        t0 = model_time(t_n)
        grown = t0 + (model_time(t_s) - t0) * np.clip(dist / R, 0, 1)   # pushed aside as the edge arrives
        when = np.where(zone > 0, np.minimum(when, grown), when)
    cv.rgb[:], (cv.alb[:], cv.nrm[:], cv.gl[:]) = paint(straight)
    cv.a[:] = 1.0
    cv.m[:] = 0.0
    along = X * fx + Y * fy
    cv.t[:] = 0.0   # the schist is all there from the first frame
    return paint(psi), when


# ------------------------------------------------------------------ one garnet

def contact_shadow(cv, x, y, r):
    """Soft shadow on the schist, cast away from the light."""
    k = 0.55 * r * math.hypot(L[0], L[1]) / max(L[2], 0.35)
    ln = math.hypot(L[0], L[1]) + 1e-6
    sx, sy = x - L[0] / ln * k, y - L[1] / ln * k
    R = 1.1 * r
    x0, y0, x1, y1 = max(0, int(sx - R)), max(0, int(sy - R)), min(cv.w, int(sx + R)), min(cv.h, int(sy + R))
    if x1 <= x0 or y1 <= y0:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    d = np.hypot(X - sx, Y - sy) / R
    a = np.clip(1 - d, 0, 1) ** 1.8 * 0.5
    cv.rgb[y0:y1, x0:x1] *= (1 - a[..., None])


#: growth stages: a garnet is painted whole at each of these sizes (fractions of its final
#: radius), each stage its own crystal in the reveal stack, so a growing garnet is always a
#: complete faceted crystal (never a crop of its final faces, which read as a flat disc)
STAGES = (0.22, 0.45, 0.72, 1.0)


def garnet(cv, x, y, r, rot, form, t0, span, base_rgb, base_alb, tint):
    faces, verts = FORMS[form]
    pv = (rot @ verts.T).T * r
    full = silhouette([(x + p[0], y + p[1]) for p in pv], x, y, t0, span)
    contact_shadow(cv, x, y, r)
    prev = 0.0
    for sk in STAGES:
        # this stage shows from when the front passes the previous stage's size; inside that,
        # all at once (it covers the previous stage), beyond it as the front sweeps outward
        t_lo = t0 + span * prev
        tm = (lambda X, Y, t_lo=t_lo: np.maximum(full(X, Y), t_lo).astype(np.float32))
        body(cv, x, y, r * sk, rot, faces, tm, tint)
        prev = sk
    embed(cv, x, y, r, tm, t0, span, full, base_rgb, base_alb)


def body(cv, x, y, r, rot, faces, tm, tint):
    """The garnet's visible faces and lit edges at radius r, all on time function tm."""
    hv = half_vector()
    lxy = np.array([L[0], L[1]])
    lxy = lxy / (np.linalg.norm(lxy) + 1e-6)
    for n, fv in faces:
        nr = rot @ n
        if nr[2] <= 0.01:
            continue
        q = [(x + p[0], y + p[1]) for p in (rot @ fv.T).T * r]
        lam = max(0.0, float(nr @ L))
        sp = max(0.0, float(nr @ hv))
        qa = np.array(q)
        cxf, cyf = qa[:, 0].mean(), qa[:, 1].mean()
        span_f = max(1.0, float(np.max(np.abs((qa - [cxf, cyf]) @ lxy))))

        def shade(X, Y, lam=lam, sp=sp, cxf=cxf, cyf=cyf, span_f=span_f):
            # position across the face, from its lit side (0) to its far side (1)
            g = np.clip(0.5 - ((X - cxf) * lxy[0] + (Y - cyf) * lxy[1]) / (2 * span_f), 0, 1)
            # light entering the stone pools on the far side; the body glows behind its centre
            bx, by = x - L[0] * 0.3 * r, y - L[1] * 0.3 * r
            inner = np.exp(-((X - bx) ** 2 + (Y - by) ** 2) / (0.5 * r) ** 2)
            col = mix(DARK, WINE, 0.02 + 0.98 * lam ** 2.2)
            col = col + RED * (0.3 * g * lam ** 1.5 + 0.22 * inner * lam)[..., None]
            col = mix(col, GLOW, np.clip(0.3 * inner * lam ** 3, 0, 1))
            # the light source reflected as a soft streak near the face's lit side
            streak = np.exp(-((g - 0.22) / 0.1) ** 2) * sp ** 40
            col = col + (0.85 * streak + 0.06 * sp ** 8)[..., None] * np.array([1.0, 0.93, 0.92])
            return (np.clip(col * tint, 0, 1), 1.0, np.clip(RED * 1.4 * tint, 0, 1), nr, 0.85)

        cv.poly(q, shade, t=tm)
        # crisp edges: catch the light on the lit side
        ew = 0.6 * SS
        k = 0.06 + 0.4 * lam ** 4 + 0.35 * sp ** 40
        for a, b in zip(q, q[1:] + q[:1]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy) or 1.0
            ox, oy = -dy / ln * ew, dx / ln * ew
            cv.poly([(a[0] - ox, a[1] - oy), (b[0] - ox, b[1] - oy), (b[0] + ox, b[1] + oy), (a[0] + ox, a[1] + oy)],
                    lambda X, Y, k=k, nr=nr: (np.array([1.0, 0.78, 0.76]), k, np.array([1.0, 0.78, 0.76]), nr, 0.9),
                    t=tm)


def embed(cv, x, y, r, tm, t0, span, full, base_rgb, base_alb):
    """Partly embedded: the schist laps over the full-grown crystal's rim in places."""
    R = 1.08 * r
    x0, y0, x1, y1 = max(0, int(x - R)), max(0, int(y - R)), min(cv.w, int(x + R)), min(cv.h, int(y + R))
    if x1 > x0 + 4 and y1 > y0 + 4:
        X, Y = cv.grid(x0, y0, x1, y1)
        g = (full(X, Y) - t0) / span
        nzm = noise(cv.rng, x1 - x0, y1 - y0, max(4, int(0.5 * r)), 2)
        mask = np.clip((g - 0.86) / 0.06, 0, 1) * np.clip((nzm - 0.5) / 0.08, 0, 1) * (g < 1.0)
        sub = base_rgb[y0:y1, x0:x1] * 0.88
        sub_alb = base_alb[y0:y1, x0:x1] * 0.88
        cv.paint(x0, y0, x1, y1, mask.astype(np.float32),
                 lambda X, Y: (sub, 1.0, sub_alb, np.array([0.0, 0.0, 1.0]), 0.3), t=tm, shift=0.0)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    garnets = grow(rng, cv.w, cv.h)
    flowed, when = schist(cv, garnets)
    cv.base()
    cv.rgb[:] = flowed[0]   # the foliation bends around each garnet as it grows
    cv.alb[:], cv.nrm[:], cv.gl[:] = flowed[1]
    cv.tc[:] = when
    cv.t[:] = np.where(np.isfinite(when), when, cv.t)
    base_rgb = cv.rgb.copy()
    base_alb = cv.alb.copy()
    forms = list(FORMS)
    for x, y, r, t_n, t_s in sorted(garnets, key=lambda g: g[1]):
        form = forms[int(rng.choice(3, p=[0.45, 0.2, 0.35]))]
        t0 = model_time(t_n)
        tint = np.array([1.0, rng.uniform(0.8, 1.25), rng.uniform(0.85, 1.15)])
        garnet(cv, x, y, r, rotation(rng), form, t0, max(0.02, model_time(t_s) - t0), base_rgb, base_alb, tint)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.3, 0.7)
    return cv.finish()
