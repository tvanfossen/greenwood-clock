"""Basalt look-dev: columnar jointing (the Giant's Causeway) seen obliquely from above: wet dark
columns, mostly hexagonal, stepped at varied heights, over the cooled crust they cracked from.

Growth (Goehring, Mahadevan & Morris 2009, PNAS 106, 387): a cooling front sweeps through the
flow and cracks it; the column spacing is set by the front's speed (faster cooling, thinner
columns: spacing ~ diffusivity / front speed), and the crack pattern matures as the front
advances, from random polygons toward hexagons meeting at ~120 degree junctions. Here: crack
nuclei at random, a spacing drawn from a random front speed, Lloyd relaxation for the maturing
(its step count random), and the reveal sweeping with the front: each crack, then each column."""

import math

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise, silhouette

# the columns carry a rusty weathering patina (Devil's Postpile, the Causeway's iron-stained tops):
# a burst turns that patina, so it shows on the columns only
TURNS = [0, 20, -60]   # rust-weathered basalt -> red oxidised basalt -> green chloritised (greenstone)
LAST_GBUFFER = None

ELEV = 0.8   # screen px per unit column height (the oblique view)
RUST = hexc("5e4430")   # iron-oxide weathering on the column tops (check render 1: 7a5434 at up to 0.8 read as camo)


def clip_poly(poly, a, b, c):
    """Keep the part of poly where a*x + b*y <= c."""
    out = []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            out.append(p)
        if (fp < 0) != (fq < 0):
            k = fp / (fp - fq)
            out.append((p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])))
    return out


def cells(sites, box):
    """Voronoi cell of every site (half-plane clipping against its nearest neighbours)."""
    x0, y0, x1, y1 = box
    out = []
    for i, (x, y) in enumerate(sites):
        d = np.hypot(sites[:, 0] - x, sites[:, 1] - y)
        poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for j in np.argsort(d)[1:16]:
            xj, yj = sites[j]
            poly = clip_poly(poly, xj - x, yj - y, (xj * xj + yj * yj - x * x - y * y) / 2)
            if not poly:
                break
        out.append(poly)
    return out


def centroid(poly):
    p = np.array(poly)
    x, y = p[:, 0], p[:, 1]
    xs, ys = np.roll(x, -1), np.roll(y, -1)
    cr = x * ys - xs * y
    a = cr.sum() / 2
    if abs(a) < 1e-6:
        return p.mean(axis=0)
    return np.array([((x + xs) * cr).sum() / (6 * a), ((y + ys) * cr).sum() / (6 * a)])


def jointing(rng):
    """The crack pattern: spacing from the front speed, random nuclei, maturing toward hexagons."""
    front_speed = rng.uniform(0.6, 1.6)            # relative cooling-front speed
    spacing = 62.0 / front_speed                    # display px: faster front, thinner columns
    box = (-80.0, -160.0, 1104.0, 680.0)            # the ground under the view (columns rise into it)
    n = int((box[2] - box[0]) * (box[3] - box[1]) / (0.87 * spacing * spacing))
    sites = np.column_stack([rng.uniform(box[0], box[2], n), rng.uniform(box[1], box[3], n)])
    maturity = int(rng.integers(3, 14))             # how far the pattern has matured
    for _ in range(maturity):
        polys = cells(sites, box)
        sites = np.array([centroid(p) if len(p) >= 3 else s for p, s in zip(polys, sites)])
    return sites, cells(sites, box), spacing, maturity


def crust(cv, sweep):
    """The cooled flow top the columns crack out of: dull, rough, dry; shows first."""
    n = noise(cv.rng, cv.w, cv.h, 90 * SS)
    f = noise(cv.rng, cv.w, cv.h, 5 * SS, 3)
    gy, gx = np.gradient(f * 5.0)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    alb = mix(hexc("2a2622"), hexc("5a524a"), np.clip(0.3 + 0.8 * (n - 0.4), 0, 1))
    lam = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = alb * (0.35 + 0.7 * lam)[..., None]
    cv.alb[:], cv.nrm[:], cv.gl[:] = alb, nrm, 0.08
    cv.a[:] = 1.0
    cv.t[:] = (0.04 * n).astype(np.float32)
    cv.m[:] = 0.0


def front_time(sweep, x, y):
    """When the cooling front passes ground point (x, y) (display px): 0.08 .. 0.85."""
    ux, uy = sweep
    s = ((x - 512) * ux + (y - 300) * uy) / 620.0
    return 0.08 + 0.77 * np.clip(0.5 + 0.5 * s, 0, 1)


def cracks(cv, rng, polys, sweep):
    """The joints: each crack nucleates at one end just ahead of the front and runs along its
    edge to the junctions (meeting the others at ~120 degrees)."""
    seen = set()
    hv = half_vector()
    for poly in polys:
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            key = tuple(sorted((tuple(np.round(a, 1)), tuple(np.round(b, 1)))))
            if key in seen:
                continue
            seen.add(key)
            if rng.random() < 0.5:
                a, b = b, a
            ex, ey = b[0] - a[0], b[1] - a[1]
            ln = np.hypot(ex, ey) or 1.0
            w = rng.uniform(1.0, 1.8)
            px, py = -ey / ln * w, ex / ln * w
            quad = [((a[0] + px) * SS, (a[1] + py) * SS), ((b[0] + px) * SS, (b[1] + py) * SS),
                    ((b[0] - px) * SS, (b[1] - py) * SS), ((a[0] - px) * SS, (a[1] - py) * SS)]
            t0 = float(front_time(sweep, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) + 0.1   # after its columns: cracks never lead
            ax, ay = a[0] * SS, a[1] * SS
            tm = lambda X, Y, ax=ax, ay=ay, ln=ln, t0=t0: t0 + 0.04 * np.clip(np.hypot(X - ax, Y - ay) / (ln * SS), 0, 1)
            cv.poly(quad, lambda X, Y: (hexc("1a1714"), 0.9, hexc("1a1714"), np.array([0.0, 0.0, 1.0]), 0.0), t=tm, shift=0.0)


def top_shader(cx, cy, r, dish, puddle, tone, streak, blot, rust):
    """A column top: wet basalt, slightly dished; in some, a film of water (a sky-coloured
    mirror, irregular), lit from L."""
    hv = half_vector()

    def f(X, Y):
        dx, dy = (X - cx) / r, (Y - cy) / r
        n = np.dstack([dish * dx, dish * dy, np.ones_like(dx)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        lam = np.clip(n @ L, 0, 1)
        rr = np.hypot(dx, dy)
        b = blot(X, Y)
        wet = np.clip((puddle - rr + 0.5 * (b - 0.5)) / 0.08, 0, 1) * (puddle > 0)
        alb = tone * (0.85 + 0.35 * b)[..., None]
        alb = mix(alb, RUST * (0.8 + 0.4 * b)[..., None], np.clip((b - 0.6 + rust) * 2.5, 0, 1) * rust * 1.3)   # weathering patina
        alb = mix(alb, hexc("1b2228"), wet * 0.5)
        gloss = 0.4 + 0.55 * wet
        sp = np.clip(n @ hv, 0, 1) ** (25 + 120 * wet)
        sky = np.clip(0.15 + 0.6 * lam, 0, 1)[..., None] * hexc("9fb4c2") * (0.35 * wet)[..., None]
        rim = np.exp(-(((rr - 0.92) / 0.06) ** 2)) * np.clip(-(dx * L[0] + dy * L[1]) / (np.hypot(L[0], L[1]) + 1e-6), 0, 1)
        col = alb * (0.3 + 0.75 * lam)[..., None] + sky + (0.25 + 0.8 * wet)[..., None] * sp[..., None] * hexc("dfe9ef")
        col = col + 0.12 * rim[..., None]
        return np.clip(col, 0, 1), 1.0, alb, n, gloss

    return f


def side_shader(nx, ny, tone, streak):
    """A column's side facing the viewer: vertical, wet streaks, lit by how it faces L."""
    n3 = np.array([nx * 0.85, ny * 0.35, 0.4])
    n3 /= np.linalg.norm(n3)
    lam = max(0.0, float(n3 @ L))
    sp = max(0.0, float(n3 @ half_vector())) ** 25

    def f(X, Y):
        s = streak(X, Y)
        alb = tone * (0.7 + 0.35 * s)[..., None]
        col = alb * (0.22 + 0.8 * lam) + (0.35 * sp * (0.5 + s))[..., None] * hexc("cfdbe2")
        return np.clip(col, 0, 1), 1.0, alb, n3, 0.55

    return f


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    a = rng.uniform(0, 2 * math.pi)
    sweep = (math.cos(a), math.sin(a))
    crust(cv, sweep)
    cv.base()
    sites, polys, spacing, maturity = jointing(rng)
    cracks(cv, rng, polys, sweep)
    hfield = noise(rng, 64, 40, 16, 3)               # the causeway's stepped terraces
    vstreak = noise(rng, cv.w // 8, cv.h, 40 * SS, 2)
    bl = noise(rng, cv.w // 4, cv.h // 4, 12, 3)
    blot = lambda X, Y: bl[np.clip((Y / 4).astype(np.int32), 0, cv.h // 4 - 1), np.clip((X / 4).astype(np.int32), 0, cv.w // 4 - 1)]
    streak = lambda X, Y: vstreak[np.clip(Y.astype(np.int32), 0, cv.h - 1), np.clip((X / 8).astype(np.int32), 0, cv.w // 8 - 1)]
    cols = []
    for (x, y), poly in zip(sites, polys):
        if len(poly) < 3:
            continue
        gx, gy = int(np.clip(x / 16, 0, 63)), int(np.clip(y / 15, 0, 39))
        h = 20 + 230 * hfield[gy, gx] ** 1.4 + rng.uniform(-18, 18)
        cols.append((y, x, poly, h))
    cols.sort(key=lambda c: c[0])                    # far (top of the screen) first
    gap = 0.07 * spacing
    for y, x, poly, h in cols:
        lift = h * ELEV
        top = [((px + (x - px) * gap / spacing * 2) * SS, (py + (y - py) * gap / spacing * 2 - lift) * SS) for px, py in poly]
        cx, cy = x * SS, (y - lift) * SS
        t0 = float(front_time(sweep, x, y))
        g = silhouette(top, cx, cy, 0.0, 1.0)   # 0 at the centre, 1 on the top face's outline

        def tm(X, Y, g=g, t0=t0):
            """One column, one time: the top grows out from its centre as the front passes, then
            its walls appear under it, never before it."""
            gv = g(X, Y)
            return t0 + 0.06 * np.minimum(gv, 1.0) + 0.04 * np.clip(gv - 1.0, 0.0, 1.0)

        tone = mix(mix(hexc("2b2e31"), hexc("54504a"), rng.random()), hexc("6b5a3a"), 0.25 * rng.random() ** 3)
        tone = tone * rng.uniform(0.85, 1.15)
        rust = rng.uniform(0.1, 0.4)                  # how weathered this column's top is
        tone = mix(tone, RUST * 0.7, 0.2 * rust)       # the walls carry a little of it too
        for i in range(len(top)):                     # sides facing the viewer
            p, q = top[i], top[(i + 1) % len(top)]
            ex, ey = q[0] - p[0], q[1] - p[1]
            ln = math.hypot(ex, ey) or 1.0
            nx, ny = ey / ln, -ex / ln
            if (p[0] + q[0]) / 2 * nx + (p[1] + q[1]) / 2 * ny - (cx * nx + cy * ny) < 0:
                nx, ny = -nx, -ny
            if ny <= 0.05:
                continue
            quad = [p, q, (q[0], q[1] + lift * SS), (p[0], p[1] + lift * SS)]
            cv.poly(quad, side_shader(nx, ny, tone * 0.8, streak), t=tm)
        r = 0.5 * spacing * SS
        dish = rng.uniform(-0.25, 0.1)
        puddle = rng.uniform(0.35, 0.8) if rng.random() < 0.12 else 0.0
        cv.poly(top, top_shader(cx, cy, r, dish, puddle, tone, streak, blot, rust), t=tm)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.25, 0.8)
    return cv.finish()
