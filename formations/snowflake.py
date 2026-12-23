"""Snowflake look-dev: snow crystals of different habits on a dark night sky, each grown by the
Gravner & Griffeath mesoscopic model (Phys. Rev. E 79, 011601, 2009; its 2-D hexagonal-lattice
version). Every cell carries vapour (d), boundary mass (b) and quasi-liquid (c); each step vapour
diffuses, boundary cells freeze part of it, they attach when their mass passes a threshold that
depends on how many attached neighbours they have (anisotropic attachment), and a little melts
back. Parameters (vapour density rho, beta, alpha, theta, kappa, mu, gamma) are drawn per flake
around the paper's habit families, so dendrites, ferns, plates and sectored plates appear and
differ every render. Reveal = each cell's attachment step. Light from art.L (new every render)."""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix, noise

# the flakes only (sky stays): icy blue under night sky (YIQ hue ~170) -> dawn gold
# (alpenglow on snow, +150: ~-40) -> twilight lilac (-60: ~110). Snow takes the colour of its light.
TURNS = [0, 150, -60]
LAST_GBUFFER = None

MAX_STEPS = 7000        # the lattice is sized per flake: radius + a vapour margin

# habit families: (rho, beta, alpha, theta, kappa, mu, gamma) after the paper's examples
HABITS = {
    "stellar dendrite": (0.80, 2.6, 0.006, 0.005, 0.05, 0.015, 0.0001),
    "fern": (0.635, 1.6, 0.4, 0.025, 0.0025, 0.015, 0.0005),
    "sectored plate": (0.40, 1.3, 0.08, 0.025, 0.003, 0.07, 0.00005),
    "plate": (0.38, 1.06, 0.35, 0.112, 0.001, 0.14, 0.0006),
}

NBR = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))


def nsum(a):
    """Sum over the six hexagonal neighbours (axial coordinates; zero outside the lattice)."""
    P = np.pad(a, 1)
    n = a.shape[0]
    out = np.zeros_like(a)
    for dq, dr in NBR:
        out += P[1 + dr:1 + dr + n, 1 + dq:1 + dq + n]
    return out


def grow(rng, habit, radius):
    """Run the model until the flake reaches `radius` cells (or MAX_STEPS). Returns the step each
    cell attached (-1 never) and the final boundary mass."""
    rho, beta, alpha, theta, kappa, mu, gamma = HABITS[habit]
    j = lambda v, k: v * float(np.exp(rng.normal(0, k)))   # this flake's own conditions
    rho, beta, alpha, theta = j(rho, 0.04), j(beta, 0.05), j(alpha, 0.15), j(theta, 0.15)
    kappa, mu, gamma = j(kappa, 0.2), j(mu, 0.15), j(gamma, 0.2)
    sigma = rng.uniform(0.0, 0.004)   # the paper's small noise in the vapour
    N = 2 * radius + 24               # far vapour is a reservoir at rho beyond this margin
    f32 = np.float32
    a = np.zeros((N, N), f32)         # attached (0/1)
    b = np.zeros((N, N), f32)
    c = np.zeros((N, N), f32)
    d = np.full((N, N), rho, f32)
    o = N // 2
    a[o, o] = 1
    d[o, o] = 0
    when = np.full((N, N), -1, np.int32)
    when[o, o] = 0
    qq, rr = np.meshgrid(np.arange(N) - o, np.arange(N) - o)
    dist = np.maximum.reduce([np.abs(qq), np.abs(rr), np.abs(qq + rr)])
    reach = 0
    for step in range(1, MAX_STEPS):
        free = 1 - a
        na = nsum(a)
        bnd = (free > 0) & (na > 0)
        # 1. diffusion; an attached neighbour reflects (counts as the cell's own vapour)
        d = free * (d + nsum(d) + d * na) / 7.0
        d[:2], d[-2:], d[:, :2], d[:, -2:] = rho, rho, rho, rho
        # 2. freezing
        fb = bnd * d
        b += (1 - kappa) * fb
        c += kappa * fb
        d -= fb
        # 3. attachment (anisotropic: by attached-neighbour count)
        dsum = d + nsum(d)
        att = bnd & (((na <= 2) & (b >= beta)) | ((na == 3) & ((b >= 1) | ((b >= alpha) & (dsum < theta)))) | (na >= 4))
        if att.any():
            a[att] = 1
            when[att] = step
            c[att] = 0
            reach = max(reach, int(dist[att].max()))
        # 4. melting at the boundary
        bnd = (a == 0) & (nsum(a) > 0)
        mb, mc = bnd * mu * b, bnd * gamma * c
        d += mb + mc
        b -= mb
        c -= mc
        if sigma:
            d *= 1 + sigma * rng.choice(np.array([-1, 1], f32), d.shape)
        if reach >= radius:
            break
    return when, b


def flake_field(when, scale, rot):
    """Sampler from canvas offsets (dx, dy) to the lattice: attached step (or -1)."""
    N = when.shape[0]
    o = N // 2
    ca, sa = math.cos(rot), math.sin(rot)

    def at(dx, dy):
        x = (dx * ca + dy * sa) / scale
        y = (-dx * sa + dy * ca) / scale
        r = y / (math.sqrt(3) / 2)
        q = x - r / 2
        # round axial -> nearest hex (cube rounding)
        cx, cz = q, r
        cy = -cx - cz
        rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
        ex, ey, ez = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
        fx = (ex > ey) & (ex > ez)
        fz = ~fx & (ez >= ey)
        rx = np.where(fx, -ry - rz, rx)
        rz = np.where(fz, -rx - ry, rz)
        qi, ri = (rx + o).astype(np.int64), (rz + o).astype(np.int64)
        ok = (qi >= 0) & (qi < N) & (ri >= 0) & (ri < N)
        out = np.full(dx.shape, -1, np.int32)
        out[ok] = when[ri[ok], qi[ok]]
        return out

    return at


def paint_flake(cv, rng, cx, cy, radius_px, habit, t0, span, depth):
    """One flake, crisp: the lattice cells' outline barely softened (no rubbery blobs), clear ice
    with a thin bright rim, the six main spines and the sectors' ridges catching the light, faint
    growth lines; dim, so a field of them reads as snow in the dark, not stickers."""
    from PIL import Image, ImageFilter
    cells = int(np.clip(radius_px / SS / 2.2, 26, 66))
    when, _ = grow(rng, habit, cells)
    last = max(1, int(when.max()))
    rot = rng.uniform(0, math.pi / 3)
    at = flake_field(when, radius_px / cells, rot)
    r = int(radius_px * 1.05)
    x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
    x1, y1 = min(cv.w, int(cx + r)), min(cv.h, int(cy + r))
    if x1 <= x0 or y1 <= y0:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    wh = at(X - cx, Y - cy)
    cell = radius_px / cells
    blur = lambda a, k: np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(max(0.5, k * cell))), np.float32) / 255.0
    soft = blur((wh >= 0).astype(np.float32), 0.3)
    on = np.clip((soft - 0.46) / 0.08, 0, 1).astype(np.float32)   # crisp outline, hex steps smoothed
    wh = np.where((wh < 0) & (on > 0), np.asarray(Image.fromarray(np.maximum(wh, 0).astype(np.int32)).filter(
        ImageFilter.MaxFilter(5)), np.int32), wh)
    h1, h2 = blur(on, 0.6), blur(on, 1.6)
    hgt = 0.6 * h1 + 0.4 * h2
    gy, gx = np.gradient(hgt * 2.0 * cell)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ art.L, 0, 1)
    sp = np.clip(nrm @ art.half_vector(), 0, 1) ** 60
    dx, dy = X - cx, Y - cy
    spine = np.zeros_like(on)
    for k in range(3):   # the six main spines lie along the lattice's three axes
        a = rot + k * math.pi / 3
        perp = np.abs(-math.sin(a) * dx + math.cos(a) * dy)
        spine = np.maximum(spine, np.exp(-(perp / (0.8 * cell)) ** 2))
    # soft ridges, fading toward the tips (not ruled lines across the plate)
    fade = np.clip(1.0 - np.hypot(dx, dy) / radius_px, 0, 1) ** 0.7
    spine = 0.5 * spine * on * np.clip(h1 * 1.4 - 0.2, 0, 1) * fade
    rim = np.clip((0.7 - h1) / 0.25, 0, 1) * on                     # the outline catches light
    frac = np.where(wh >= 0, wh / last, 1.0)
    rings = (0.5 + 0.5 * np.cos(frac * 46.0)) ** 10 * 0.3           # faint growth lines in the ice
    alb = mix(hexc("6f9ccc"), hexc("e8f2fc"), np.clip(0.25 + 0.5 * h2 + 0.2 * rings + 0.2 * spine, 0, 1))
    ice = hexc("eef6ff")
    lit = alb * (0.12 + 0.45 * lam)[..., None] + (0.5 * rim + 0.35 * spine + 0.7 * sp)[..., None] * ice
    lit = lit * depth + hexc("0b1a33") * (1 - depth)
    alpha = np.clip(0.2 + 0.5 * rim + 0.3 * spine + 0.4 * sp + 0.06 * rings, 0, 0.9) * (0.55 + 0.45 * depth)
    tmap = np.where(wh >= 0, t0 + span * wh / last, np.inf).astype(np.float32)

    def tfun(Xa, Ya, tmap=tmap):   # this flake's one time function (its cells' attachment steps)
        return tmap

    cv.paint(x0, y0, x1, y1, on, lambda Xa, Ya: (np.clip(lit, 0, 1), alpha, alb, nrm, 0.75), t=tfun)
    cm = cv.m[y0:y1, x0:x1]
    cm[:] = np.maximum(cm, on)   # the whole flake takes part in a burst, not just its faint body


def place(rng, w, h, n):
    """n flakes, all inside the frame, not overlapping: a few big in front, more smaller behind."""
    flakes = []
    for k in range(n):
        big = k < 3
        rad = (rng.uniform(95, 150) if big else rng.uniform(35, 80)) * SS
        for _ in range(6):
            ok = False
            for _ in range(80):
                x, y = rng.uniform(rad + 6 * SS, w - rad - 6 * SS), rng.uniform(rad + 6 * SS, h - rad - 6 * SS)
                if all(math.hypot(x - fx, y - fy) > 0.95 * (rad + fr) for fx, fy, fr, _ in flakes):
                    ok = True
                    break
            if ok:
                flakes.append((x, y, rad, big))
                break
            rad *= 0.85
    return flakes


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    n = noise(rng, w, h, 200 * SS)
    lxy = max(1e-3, math.hypot(art.L[0], art.L[1]))
    side = ((X / w - 0.5) * art.L[0] + (Y / h - 0.5) * art.L[1]) / lxy
    sky = mix(hexc("060b1a"), hexc("15294d"), np.clip(0.25 + 0.4 * n + 0.3 * side, 0, 1))   # night, never #000
    cv.rgb[:] = sky
    cv.a[:] = 1.0
    cv.alb[:] = sky
    cv.gl[:] = 0.0
    cv.m[:] = 0.0
    cv.t[:] = 0.0
    cv.base()
    habits = list(HABITS)
    weights = np.array([0.4, 0.25, 0.2, 0.15])   # mostly stellar dendrites and ferns, some plates
    flakes = [(x, y, rad, habits[int(rng.choice(4, p=weights))], rng.uniform(0.8, 0.95) if big else rng.uniform(0.45, 0.7))
              for x, y, rad, big in place(rng, w, h, int(rng.integers(9, 13)))]
    for x, y, rad, habit, depth in sorted(flakes, key=lambda f: f[4]):
        t0 = rng.uniform(0.0, 0.25)
        paint_flake(cv, rng, x, y, rad, habit, t0, rng.uniform(0.6, 1.0 - t0), depth)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.2, 0.65)
    return cv.finish()
