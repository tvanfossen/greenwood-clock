"""Septarian look-dev: a sliced, polished septarian nodule: a grey-brown concretion cracked by
shrinkage into radial and polygonal septa, the cracks filled with honey-yellow calcite crystals
inside brown aragonite rims.

Growth: shrinkage cracking (Goehring et al. 2009; propagation after Iben & O'Brien 2006): the
first cracks open at the drier centre and run to the rim; each later crack opens at a point of a
still-whole cell and runs both ways until it meets an earlier crack, so the slice divides into
closed polygonal cells with T junctions and nothing crosses. The septa open widest at the centre.
The reveal follows the cracks in the order they open; the calcite fill comes with them."""

import math

import numpy as np

import cracknet
from art import SS, Canvas, L, half_vector, hexc, mix, noise

TURNS = [0, -12, 15]   # honey calcite -> lemon-yellow calcite (Utah septaria) -> orange-red amber calcite
LAST_GBUFFER = None


def nodule_q(cv, rng, cx, cy, rx, ry):
    """Normalised radius of the nodule (1 at its edge), lumpy."""
    ys, xs = np.mgrid[0:cv.h, 0:cv.w].astype(np.float32)
    dx, dy = (xs - cx) / rx, (ys - cy) / ry
    ang = np.arctan2(dy, dx)
    k = 1 + 0.05 * np.sin(3 * ang + rng.uniform(0, 6)) + 0.03 * np.sin(5 * ang + rng.uniform(0, 6))
    return np.hypot(dx, dy) / k, dx, dy


def body(cv, rng, cx, cy, rx, ry):
    """Velvet-dark surround, the concretion's weathered crust and its polished grey-brown face."""
    q, dx, dy = nodule_q(cv, rng, cx, cy, rx, ry)
    n = noise(rng, cv.w, cv.h, 70 * SS)
    f = noise(rng, cv.w, cv.h, 5 * SS, 3)
    inside = q < 1.0
    crust = (q > 0.95) & inside
    face = mix(hexc("332c26"), hexc("5c5044"), np.clip(0.25 + 0.9 * (n - 0.4), 0, 1)) * (0.9 + 0.18 * f)[..., None]
    face = face * np.clip(1.15 - 0.35 * q, 0.6, 1.1)[..., None]            # darker toward the rim
    crust_c = mix(hexc("3a2a1c"), hexc("6a4a2c"), f)
    velvet = mix(hexc("070607"), hexc("161214"), n)
    alb = np.where(inside[..., None], np.where(crust[..., None], crust_c, face), velvet)
    r = np.maximum(np.hypot(dx, dy), 1e-3)
    dome = np.where(inside, 0.12 * q, 0.0) + np.where(crust, 0.4 * (q - 0.95) / 0.05, 0.0)
    nrm = np.dstack([dx / r * dome, dy / r * dome, np.ones_like(q)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L, 0, 1)
    sp = np.clip(nrm @ half_vector(), 0, 1) ** 70 * (inside & ~crust)
    cv.rgb[:] = alb * (0.3 + 0.75 * lam)[..., None] + 0.25 * sp[..., None]
    cv.alb[:], cv.nrm[:] = alb, nrm
    cv.gl[:] = np.where(inside & ~crust, 0.4, 0.05)
    cv.a[:] = 1.0
    cv.t[:] = 0.03 * n
    cv.m[:] = 0.0
    return q


def _clip(poly, nx, ny, d):
    """Keep the part of a convex polygon where nx*x + ny*y <= d."""
    out = []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        fp, fq = nx * p[0] + ny * p[1] - d, nx * q[0] + ny * q[1] - d
        if fp <= 0:
            out.append(p)
        if fp * fq < 0:
            u = fp / (fp - fq)
            out.append((p[0] + u * (q[0] - p[0]), p[1] + u * (q[1] - p[1])))
    return out


def _area_centroid(poly):
    a = cx = cy = 0.0
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % len(poly)]
        c = x0 * y1 - x1 * y0
        a, cx, cy = a + c, cx + (x0 + x1) * c, cy + (y0 + y1) * c
    a *= 0.5
    return abs(a), cx / (6 * a), cy / (6 * a)


def _long_axis(poly, mx, my):
    """Angle of the cell's long axis (principal axis of its vertices about the centroid)."""
    P = np.array(poly) - (mx, my)
    w, v = np.linalg.eigh(P.T @ P)
    return math.atan2(v[1, 1], v[0, 1])


def septa(rng, cx, cy, rx, ry):
    """Sequential shrinkage cracking (Goehring et al. 2009): the slice starts whole; each new
    crack splits the largest still-whole cell across its long axis (the direction the shrinkage
    stress is greatest), running from wall to wall of that cell, so it ends on the rim or ON an
    earlier crack: T junctions, never a crossing. Returns the cracks (chords, in display px, in
    the order they opened) and the nodule radius function."""
    cxd, cyd, rxd, ryd = cx / SS, cy / SS, rx / SS, ry / SS
    qd = lambda x, y: math.hypot((x - cxd) / rxd, (y - cyd) / ryd)
    rim = [(cxd + 0.97 * rxd * math.cos(a), cyd + 0.97 * ryd * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)]
    cells = [rim]
    chords = []
    n_cells = int(rng.integers(34, 52))
    while len(cells) < n_cells:
        # drier centre cracks first: the largest cell, weighted toward the centre
        score = [(_area_centroid(c)[0] * (1.3 - 0.5 * qd(*_area_centroid(c)[1:]))) for c in cells]
        k = int(np.argmax(score))
        cell = cells.pop(k)
        area, mx, my = _area_centroid(cell)
        best = None
        for _try in range(12):
            th = _long_axis(cell, mx, my) + rng.normal(0, 0.28)   # crack runs across the long axis
            nx, ny = math.cos(th), math.sin(th)
            d = nx * (mx + rng.normal(0, 0.12) * math.sqrt(area) * nx) + ny * (my + rng.normal(0, 0.12) * math.sqrt(area) * ny)
            a1, a2 = _clip(cell, nx, ny, d), _clip(cell, -nx, -ny, -d)
            if len(a1) >= 3 and len(a2) >= 3 and min(_area_centroid(a1)[0], _area_centroid(a2)[0]) > 0.3 * area:
                best = (a1, a2, nx, ny, d)
                break
        if best is None:
            cells.append(cell)
            n_cells -= 1
            continue
        a1, a2, nx, ny, d = best
        on = [p for p in a1 if abs(nx * p[0] + ny * p[1] - d) < 1e-6]   # the chord's two ends
        if len(on) >= 2:
            chords.append((on[0], on[-1]))
        cells += [a1, a2]
    return chords, qd


def warp_field(rng, amp, scale):
    """One smooth displacement for the whole slice: every crack bends by the same field, so a T
    junction stays on the crack it meets."""
    ph = rng.uniform(0, 2 * math.pi, 6)
    fr = rng.uniform(0.7, 1.3, 6) / scale

    def f(x, y):
        dx = amp * (math.sin(fr[0] * y + ph[0]) + 0.5 * math.sin(fr[1] * (x + y) + ph[1]) + 0.3 * math.sin(2.7 * fr[2] * x + ph[2]))
        dy = amp * (math.sin(fr[3] * x + ph[3]) + 0.5 * math.sin(fr[4] * (x - y) + ph[4]) + 0.3 * math.sin(2.7 * fr[5] * y + ph[5]))
        return x + dx, y + dy
    return f


def worley(rng, w, h, cell):
    """Blocky crystals: each pixel's nearest jittered seed (id and offset), seeds on a grid."""
    gw, gh = w // cell + 2, h // cell + 2
    jx, jy = rng.uniform(0, cell, (gh, gw)), rng.uniform(0, cell, (gh, gw))
    ys, xs = np.mgrid[0:h, 0:w]
    gx, gy = xs // cell, ys // cell
    best = np.full((h, w), 1e18)
    ident = np.zeros((h, w), np.int64)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            cxg, cyg = np.clip(gx + ox, 0, gw - 1), np.clip(gy + oy, 0, gh - 1)
            px, py = cxg * cell + jx[cyg, cxg], cyg * cell + jy[cyg, cxg]
            d = (xs - px) ** 2 + (ys - py) ** 2
            m = d < best
            best, ident = np.where(m, d, best), np.where(m, cyg * gw + cxg, ident)
    return ident


def calcite(X, Y, alb_c, fine, tilt):
    """Honey calcite: blocky crystals, each a flat facet tilted its own way, glinting from L;
    the block edges catch as fine lines."""
    gy, gx = np.gradient(fine * 6.0)
    n = np.dstack([tilt[0] - gx, tilt[1] - gy, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    lam = np.clip(n @ L, 0, 1)
    sp = np.clip(n @ half_vector(), 0, 1) ** 50
    col = alb_c * (0.3 + 0.85 * lam)[..., None] + 0.5 * sp[..., None] * hexc("fff0c8")
    return np.clip(col, 0, 1), n


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    cx, cy = (512 + rng.uniform(-40, 40)) * SS, (300 + rng.uniform(-25, 25)) * SS
    rx, ry = rng.uniform(520, 580) * SS, rng.uniform(310, 345) * SS
    q = body(cv, rng, cx, cy, rx, ry)
    inside = np.clip((0.95 - q) / 0.02, 0, 1)   # septa end at the crust
    cv.base()
    chords, qd = septa(rng, cx, cy, rx, ry)
    bend = warp_field(rng, rng.uniform(10, 15), rng.uniform(60, 100))
    jag = warp_field(rng, 2.2, 9.0)   # fine jaggedness, same field for every crack
    segs = []   # (x0, y0, x1, y1, t, 0) every ~3 px along each crack, opening from its middle
    n = max(1, len(chords))
    for k, ((x0, y0), (x1, y1)) in enumerate(chords):
        t0 = 0.04 + 0.62 * k / n + rng.uniform(0, 0.04)
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0) / 3))
        pts = [jag(*bend(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)) for i in range(steps + 1)]
        for i in range(steps):
            u = abs((i + 0.5) / steps - 0.5) * 2
            segs.append((*pts[i], *pts[i + 1], t0 + 0.14 * u, 0))
    segs.sort(key=lambda g: -g[4])   # earliest drawn last: at a T junction the earlier crack keeps its time
    if segs:
        width = lambda s: min(25.0, 5.0 + 24.0 * max(0.0, 1 - qd((s[0] + s[2]) / 2, (s[1] + s[3]) / 2) / 0.97) ** 1.5)
        tval = lambda s: min(0.97, s[4])
        shape = (cv.h, cv.w)
        rim_m, rim_t = cracknet.raster(shape, segs, width, tval, SS)
        rim_m = rim_m * inside
        cal_m, _ = cracknet.raster(shape, segs, lambda s: width(s) - 3.0, tval, SS)   # brown aragonite: 1.5 px each wall
        cal_m = cal_m * inside
        mid_m, _ = cracknet.raster(shape, segs, lambda s: width(s) * 0.35, tval, SS)
        mid_m = mid_m * inside
        seam_m, _ = cracknet.raster(shape, [s for s in segs if width(s) > 14], lambda s: max(1.0, width(s) * 0.08), tval, SS)
        tt = np.where(rim_t > 0, rim_t, 0.97)
        tfun = lambda X, Y: tt   # the septa: one network, one time map
        f = noise(rng, cv.w, cv.h, 4 * SS, 2)
        ident = worley(rng, cv.w, cv.h, 9 * SS)   # blocky calcite crystals, one flat facet each
        hsh = (ident * 2654435761 % 4294967296) / 4294967296.0
        blocky = hsh
        tilt = (0.9 * (hsh - 0.5), 0.9 * (((ident * 40503) % 65536) / 65536.0 - 0.5))
        flat = np.array([0.0, 0.0, 1.0])
        lam = max(0.0, float(flat @ L))
        rim_alb = mix(hexc("3a2210"), hexc("6e4420"), f)
        cv.paint(0, 0, cv.w, cv.h, rim_m, lambda X, Y: (rim_alb * (0.35 + 0.7 * lam), 1.0, rim_alb, flat, 0.4), t=tfun)
        alb_c = mix(hexc("d9a24a"), hexc("f4d08a"), f) * (0.85 + 0.25 * blocky)[..., None]   # pale at the walls
        col_c, n_c = calcite(None, None, alb_c, blocky * 0.6 + f * 0.4, tilt)
        cv.paint(0, 0, cv.w, cv.h, cal_m, lambda X, Y: (col_c, 1.0, alb_c, n_c, 0.75), t=tfun)
        alb_m = mix(hexc("b8731c"), hexc("e0a548"), f) * (0.85 + 0.25 * blocky)[..., None]   # deeper amber where they meet
        col_m, n_m = calcite(None, None, alb_m, blocky * 0.7 + f * 0.3, tilt)
        cv.paint(0, 0, cv.w, cv.h, mid_m, lambda X, Y: (col_m, 0.92, alb_m, n_m, 0.8), t=tfun)
        seam = hexc("4a2c12")
        cv.paint(0, 0, cv.w, cv.h, seam_m, lambda X, Y: (seam * (0.4 + 0.6 * lam), 0.85, seam, flat, 0.5), t=tfun)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.2, 0.8)
    return cv.finish()
