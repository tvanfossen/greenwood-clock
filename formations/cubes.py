"""Shared cube geometry for fluorite and pyrite: random rotations, visible faces with face-local
coordinates (u, v in -1..1), corner cuts."""

import math

import numpy as np


def rotation(rng, tilt=None):
    """A random rotation; with tilt, a cube turned to show three faces, spun about the view."""
    if tilt is None:
        u1, u2, u3 = rng.random(), rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
        a, b = math.sqrt(1 - u1), math.sqrt(u1)
        x, y, z, w = a * math.sin(u2), a * math.cos(u2), b * math.sin(u3), b * math.cos(u3)
        return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    ax, ay, az = rng.uniform(-tilt, tilt) + 0.6, rng.uniform(-tilt, tilt) + 0.75, rng.uniform(0, 2 * math.pi)
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rz @ rx @ ry


def faces():
    """The six faces: (corners 4x3, normal, axis index)."""
    out = []
    for k in range(3):
        i, j = (k + 1) % 3, (k + 2) % 3
        for s in (1, -1):
            v = np.zeros((4, 3))
            for c, (a, b) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                v[c, i], v[c, j], v[c, k] = a, b, s
            n = np.zeros(3)
            n[k] = s
            out.append((v, n, k))
    return out


FACES = faces()


def visible(rot, cx, cy, half):
    """Visible faces of a cube at (cx, cy), half-edge `half` (px), as
    (projected corners [(x, y)] x4, rotated normal, axis, uv(X, Y) -> (u, v))."""
    out = []
    for v, n, k in FACES:
        nr = rot @ n
        if nr[2] <= 0.03:
            continue
        p = (rot @ v.T).T
        q = [(cx + half * c[0], cy + half * c[1]) for c in p]
        c0 = np.array(q[0])
        e1 = (np.array(q[1]) - c0) / 2
        e2 = (np.array(q[3]) - c0) / 2
        cen = (np.array(q[0]) + np.array(q[2])) / 2
        inv = np.linalg.inv(np.array([[e1[0], e2[0]], [e1[1], e2[1]]]))

        def uv(X, Y, inv=inv, cen=cen):
            dx, dy = X - cen[0], Y - cen[1]
            return inv[0, 0] * dx + inv[0, 1] * dy, inv[1, 0] * dx + inv[1, 1] * dy

        out.append((q, nr, k, uv))
    return out


def corners_visible(rot, cx, cy, half, cut):
    """Corner cuts (octahedral faces) facing the viewer: (triangle pts, normal)."""
    out = []
    for sx in (1, -1):
        for sy in (1, -1):
            for sz in (1, -1):
                n = rot @ (np.array([sx, sy, sz]) / math.sqrt(3))
                if n[2] <= 0.05:
                    continue
                c = np.array([sx, sy, sz], float)
                tri = []
                for ax in range(3):
                    p = c.copy()
                    p[ax] -= 2 * cut * c[ax]
                    pr = rot @ p
                    tri.append((cx + half * pr[0], cy + half * pr[1]))
                out.append((tri, n))
    return out


def jitter(rng, rot, amount):
    """`rot` turned a little (parallel growth: near-shared orientation)."""
    a, b, c = rng.uniform(-amount, amount, 3)
    rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return rot @ rx @ ry @ rz


def dense_layout(rng, cols, rows, half_range, n_orient=3, tilt=0.35):
    """An intergrown cluster over the whole frame (display px): one cube per grid cell, sized to
    overlap its neighbours, sharing a few orientations so neighbours penetrate in parallel."""
    orients = [rotation(rng, tilt=tilt) for _ in range(n_orient)]
    out = []
    for gx in range(cols):
        for gy in range(rows):
            x = (gx + rng.uniform(0.15, 0.85)) / cols * 1024
            y = (gy + rng.uniform(0.15, 0.85)) / rows * 600
            half = rng.uniform(*half_range)
            out.append((x, y, half, jitter(rng, orients[rng.integers(n_orient)], 0.08)))
    rng.shuffle(out)
    return out, orients


def gaps(cv, rng, n, threshold=0.5):
    """Up to n spots (display px) where little crystal covers the matrix yet (cv.m low)."""
    small = cv.m.reshape(60, cv.h // 60, 64, cv.w // 64).mean(axis=(1, 3))
    ys, xs = np.nonzero(small < threshold)
    if not len(xs):
        return []
    pick = rng.choice(len(xs), size=min(n, len(xs)), replace=False)
    sx, sy = 1024 / 64, 600 / 60
    return [((xs[k] + rng.uniform(0.2, 0.8)) * sx, (ys[k] + rng.uniform(0.2, 0.8)) * sy) for k in pick]


def contact_shadow(cv, x, y, half, strength=0.65):
    """Darken what lies just around and under a cube about to be drawn (canvas px)."""
    r = half * 1.55
    x0, y0 = max(0, int(x - r)), max(0, int(y - r))
    x1, y1 = min(cv.w, int(x + r)), min(cv.h, int(y + r))
    if x1 <= x0 or y1 <= y0:
        return
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = np.hypot(xs - x - 0.12 * half, ys - y - 0.18 * half) / r
    k = np.clip(1 - d, 0, 1) ** 1.2 * strength
    cv.rgb[y0:y1, x0:x1] *= (1 - k[..., None])


def outline(rot, cx, cy, half):
    """The cube's projected outline: convex hull of its 8 corners (canvas px), counter-clockwise."""
    pts = sorted({(round(cx + half * p[0], 3), round(cy + half * p[1], 3))
                  for p in (rot @ np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]).T).T})

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def unit_edges(rot):
    """The cube outline's hull edges at half-edge 1 about its centre: (normal, distance) pairs."""
    pts = np.array(outline(rot, 0.0, 0.0, 1.0))
    edges = []
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n = np.array([b[1] - a[1], -(b[0] - a[0])])
        ln = np.hypot(*n)
        if ln < 1e-9:
            continue
        n /= ln
        d = float(a @ n)
        if d < 0:
            n, d = -n, -d
        edges.append((n, d))
    return edges


def grow_cubes(rng, rate, v, duration, tilt=0.4, cover=0.97):
    """Nucleation and growth with impingement (JMAK; geology.poisson_nuclei, first_free, impinge)
    for cubes: nuclei form at random times and free places, each grows at speed v (display px of
    half-edge per unit time) as its own cube outline (its gauge), and stops where it meets its
    neighbours. Runs at display resolution. Returns grains [(x, y, t, rot, half)], the owner map
    and the normalised arrival map (0..1; inf outside the grown area), both 1024 x 600."""
    from geology import first_free, impinge, poisson_nuclei

    accepted = []

    def free(x, y, t):
        ok = first_free(accepted, v * 0.75, x, y, t)
        if ok:
            accepted.append((x, y, t))
        return ok

    nuclei = poisson_nuclei(rng, rate, duration, 1024, 600, free=free)
    rots = [rotation(rng, tilt=tilt) for _ in nuclei]
    edges = [unit_edges(r) for r in rots]
    ys, xs = np.mgrid[0:600, 0:1024].astype(np.float32)
    X, Y = xs + 0.5, ys + 0.5

    def gauge(i, X, Y):
        x, y, _ = nuclei[i]
        g = np.zeros_like(X)
        for n, d in edges[i]:
            g = np.maximum(g, ((X - x) * n[0] + (Y - y) * n[1]) / d)
        return g

    arrival, owner = impinge(X, Y, nuclei, v, gauge=gauge)
    t_end = float(np.quantile(arrival, cover))
    grown = arrival <= t_end
    owner = np.where(grown, owner, -1)
    tn = np.where(grown, arrival / t_end, np.inf).astype(np.float32)
    grains = []
    for i, (x, y, t) in enumerate(nuclei):
        m = owner == i
        half = float(((arrival[m] - t) * v).max()) if m.any() else 0.0
        grains.append((x, y, t / t_end, rots[i], half))
    return grains, owner, tn


def up(a):
    """A display-resolution map at canvas resolution (nearest)."""
    from art import SS
    return np.repeat(np.repeat(a, SS, axis=0), SS, axis=1)


def seams(cv, owner_up, strength=0.6, width=1.4):
    """Darken grain boundaries (where neighbouring pixels belong to different grains)."""
    from PIL import Image, ImageFilter

    from art import SS
    e = np.zeros(owner_up.shape, np.float32)
    e[:, :-1] += owner_up[:, :-1] != owner_up[:, 1:]
    e[:-1, :] += owner_up[:-1, :] != owner_up[1:, :]
    img = Image.fromarray((np.clip(e, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(width * SS))
    k = np.clip(np.asarray(img, np.float32) / 255.0 * 2.2, 0, 1) * strength
    cv.rgb *= (1 - k[..., None])
