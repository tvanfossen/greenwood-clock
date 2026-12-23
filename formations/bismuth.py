"""Bismuth look-dev: clusters of stair-stepped hopper crystals, seen obliquely, metallic, with an
oxide film whose thickness (so its interference colour) drifts across each crystal and steps from
terrace to terrace.

Growth:
- Clusters nucleate on the cooling melt surface (JMAK nucleation: geology.poisson_nuclei and
  first_free) at random times and still-bare places.
- Within a cluster, new hoppers nucleate on the edges of earlier ones (secondary nucleation along
  the parent's cube axes), so a cluster shares one lattice orientation (small misfit only) and
  builds out in stair-stepped stacks.
- Each hopper is a stepped funnel (Bollada, Jimack & Mullis 2023: edges and corners outgrow the
  face centres): square terraces stepping down into a pit, inside a square box. It reveals as its
  own outline growing from its centre at its nucleation time.
Light: the per-render key light L (diffuse, specular, terrace lips, contact shadows)."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from art import SS, Canvas, L, half_vector, hexc, hull, mix, noise, silhouette
from geology import first_free, poisson_nuclei

N_FILM = 2.2
# Bursts recolour the oxide only; a hue turn of a thin-film palette stays a thin-film palette:
TURNS = [0, 70, 150]   # gold/magenta/blue film -> thicker blue/green film -> thinner gold/pink film
LAST_GBUFFER = None
CH = ((600, 40), (550, 40), (450, 30))


def film_lut():
    """Interference colour of a bismuth-oxide film by thickness (nm), three Gaussian channels."""
    d = np.arange(0, 700, dtype=np.float32)
    lam = np.arange(380, 721, 5, dtype=np.float32)
    rgb = []
    for mu, sg in CH:
        w = np.exp(-0.5 * ((lam - mu) / sg) ** 2)
        i = 0.5 + 0.5 * np.cos(4 * math.pi * N_FILM * d[:, None] / lam[None, :])
        rgb.append((i * w).sum(1) / w.sum())
    c = np.stack(rgb, 1)
    m = c.mean(1, keepdims=True)
    return np.clip(m + (c - m) * 1.3, 0, 1)


LUT = film_lut()
METAL = hexc("e6dfe4")


def rot_cluster(rng):
    """A cluster's lattice: tipped toward the viewer 25-50 degrees, spun about the view."""
    ax, az = rng.uniform(0.45, 0.85), rng.uniform(0, 2 * math.pi)
    ay = rng.uniform(-0.25, 0.25)
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rz @ rx @ ry


def misfit(rng, rot, amount=0.035):
    a, b, c = rng.uniform(-amount, amount, 3)
    rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return rot @ rx @ ry @ rz


def darken(cv, pts, strength, feather):
    """Contact shadow: darken under an outline (colour only; burst weight and times untouched)."""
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


def hopper_polys(rot, K, hstep, depth):
    """A hopper of half-size 1 in its own frame (z up out of the rim): [(3D pts, normal, kind, k)].
    kind: 'top' terrace, 'wall' riser facing the pit, 'side' outer box wall, 'pit'."""
    out = []
    sq = ((1, 1), (-1, 1), (-1, -1), (1, -1))
    for k in range(K):
        so, si = 1 - k / K, 1 - (k + 1) / K
        z0, z1 = -k * hstep, -(k + 1) * hstep
        for j in range(4):
            a, b = sq[j], sq[(j + 1) % 4]
            mid = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0])
            out.append(([(so * a[0], so * a[1], z0), (so * b[0], so * b[1], z0),
                         (si * b[0], si * b[1], z0), (si * a[0], si * a[1], z0)], np.array([0, 0, 1.0]), "top", k))
            if si > 0:
                out.append(([(si * a[0], si * a[1], z0), (si * b[0], si * b[1], z0),
                             (si * b[0], si * b[1], z1), (si * a[0], si * a[1], z1)], -mid / np.linalg.norm(mid), "wall", k))
    for j in range(4):
        a, b = sq[j], sq[(j + 1) % 4]
        mid = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0])
        out.append(([(a[0], a[1], 0), (b[0], b[1], 0), (b[0], b[1], -depth), (a[0], a[1], -depth)],
                    mid / np.linalg.norm(mid), "side", K))
    res = []
    for pts, n, kind, k in out:
        P = np.array(pts, np.float64) @ rot.T
        nr = rot @ n
        if nr[2] <= 0.02:
            continue
        res.append((P, nr, kind, k))
    inner = sorted([r for r in res if r[2] != "side"], key=lambda r: r[0][:, 2].mean())
    return inner + [r for r in res if r[2] == "side"]   # far interior first; outer walls in front last


def hopper(cv, cx, cy, S, rot, K, d0, grad, tm, rng):
    """Paint one hopper (canvas px, half-size S) with its film colour, light and terrace lips."""
    hv = half_vector()
    depth = rng.uniform(0.55, 0.8)
    hstep = depth * 0.9 / K
    sx, sy = -L[0] * S * 0.35, -L[1] * S * 0.35
    box = np.array([[a, b, c] for a in (-1, 1) for b in (-1, 1) for c in (0, -depth)]) @ rot.T
    corners = [(cx + S * p[0] + sx, cy + S * p[1] + sy) for p in box]
    darken(cv, [tuple(p) for p in hull(np.array(corners))], 0.55, max(2, int(S * 0.18)))
    gx, gy = grad
    for P, nr, kind, k in hopper_polys(rot, K, hstep, depth):
        pts = [(cx + S * p[0], cy + S * p[1]) for p in P]
        lam = max(0.0, float(nr @ L))
        sp = max(0.0, float(nr @ hv))
        dk = d0 + 7.0 * k + (12.0 if kind == "wall" else 0.0) + (-15.0 if kind == "side" else 0.0)
        e0, e1 = np.array(pts[0]), np.array(pts[1])        # the terrace's outer edge: its lip
        ed = e1 - e0
        el = max(1e-6, float(np.hypot(*ed)))
        en = np.array([-ed[1], ed[0]]) / el
        lip_on = kind in ("top", "side")
        band = kind == "side"

        def shade(X, Y, lam=lam, sp=sp, dk=dk, e0=e0, en=en, lip_on=lip_on, band=band, nr=nr):
            d = dk + gx * (X - cx) / S + gy * (Y - cy) / S
            film = LUT[np.clip(d, 0, 699).astype(np.int32)]
            alb = film * METAL
            col = alb * (0.16 + 0.8 * lam ** 1.2) + (0.75 * sp ** 50 + 0.12 * sp ** 6) * mix(METAL, film, 0.4)
            if lip_on:   # the bright rounded lip along each terrace's outer edge
                dist = np.abs((X - e0[0]) * en[0] + (Y - e0[1]) * en[1])
                lip = np.clip(1 - dist / (1.3 * SS), 0, 1) * (0.25 + 0.6 * lam)
                col = col + lip[..., None] * mix(METAL, film, 0.5)
            if band:     # the box's flanks show the stacked growth layers as fine horizontal steps
                dist = (X - e0[0]) * en[0] + (Y - e0[1]) * en[1]
                col = col * (0.85 + 0.15 * np.sin(dist / (hstep * S * 0.8 + 1e-6) * math.pi * 2))[..., None]
            return np.clip(col, 0, 1), 1.0, alb, nr, 0.85

        cv.poly(pts, shade, t=tm)


def clusters(rng):
    """Cluster seeds (JMAK) and their members by secondary nucleation on parents' edges:
    [(x, y, size, rot, t)] in display px, t in model time."""
    seeds = []
    for x, y, t in poisson_nuclei(rng, rng.uniform(14, 22), 1.0, 1024 * 1.1, 600 * 1.1):
        if first_free(seeds, 300.0, x - 51, y - 30, t):
            seeds.append((x - 51, y - 30, t))
    out = []
    for x, y, t in seeds:
        R = rot_cluster(rng)
        S0 = rng.uniform(55, 95) * (1.0 - 0.45 * t)
        members = [(np.array([0.0, 0.0, 0.0]), S0, t, 0)]
        q = [0]
        n_max = int(rng.integers(4, 10))
        while q and len(members) < n_max:
            pi = q.pop(0)
            pp, ps, pt, gen = members[pi]
            for _ in range(int(rng.integers(1, 3))):
                if len(members) >= n_max:
                    break
                s = ps * rng.uniform(0.5, 0.85)
                ax = int(rng.integers(2))
                sign = rng.choice([-1, 1])
                off = np.zeros(3)
                off[ax] = sign * (ps + s * rng.uniform(0.75, 1.0))   # grows on against the parent's edge
                off[1 - ax] = rng.uniform(-0.5, 0.5) * ps
                off[2] = rng.uniform(-0.45, 0.25) * ps                  # stair-stepped stacks
                members.append((pp + off, s, pt + rng.uniform(0.08, 0.16), gen + 1))
                q.append(len(members) - 1)
        for p, s, tm, gen in members:
            sp = R @ p
            out.append((x + sp[0], y + sp[1], s, misfit(rng, R), tm, sp[2], t))
    return out


def render(seed=11):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    # the solidified melt between the clusters: dull grey bismuth with a faint dull oxide
    n = noise(rng, cv.w, cv.h, 90 * SS)
    f = noise(rng, cv.w, cv.h, 6 * SS, 3)
    alb = mix(hexc("2a272c"), hexc("5b5560"), np.clip(0.3 + 0.8 * (n - 0.4) + 0.3 * (f - 0.5), 0, 1))
    tint = LUT[np.clip(40 + 60 * noise(rng, cv.w, cv.h, 220 * SS, 2), 0, 699).astype(np.int32)]
    alb = mix(alb, alb * tint * 1.6, 0.1)
    gy, gx = np.gradient(f * 4.0)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = np.clip(alb * (0.45 + 0.7 * lam)[..., None], 0, 1)
    cv.alb[:], cv.nrm[:], cv.gl[:] = alb, nrm, 0.3
    cv.a[:] = 1.0
    cv.t[:] = 0.02
    cv.base()
    crystals = clusters(rng)
    t_max = max(c[4] for c in crystals) + 0.25
    v = 0.25   # a hopper's edge reaches its full size in ~0.25 model time (scaled by size)
    # later clusters on top; within a cluster, far members first
    for x, y, s, rot, t, z, _tc in sorted(crystals, key=lambda c: (c[6], c[5])):   # by cluster, far first
        if s < 10:
            continue
        cx, cy, S = x * SS, y * SS, s * SS
        K = int(np.clip(round(s / rng.uniform(7, 10)), 4, 11))
        box = np.array([[a, b, c] for a in (-1, 1) for b in (-1, 1) for c in (0, -0.8)]) @ rot.T
        pts = [(cx + S * p[0], cy + S * p[1]) for p in box]
        t0 = 0.05 + 0.9 * t / t_max
        span = 0.9 * v * (s / 95.0) / t_max
        tm = silhouette(pts, cx, cy, t0, max(0.04, span))
        hopper(cv, cx, cy, S, rot, K, rng.uniform(70, 170), rng.uniform(-45, 45, 2), tm, rng)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.3, 0.65)
    return cv.finish()
