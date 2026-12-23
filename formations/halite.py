"""Halite look-dev: clear-to-pink salt hopper cubes on a dark brine with a salt crust.

Growth:
- Nucleation and growth with impingement (JMAK: Kolmogorov 1937, Johnson & Mehl 1939, Avrami
  1939): cubes nucleate at random times and still-free places on the brine and grow at one speed
  as their own outline; each stops where it meets an earlier neighbour (contact along the line
  between them, each extending by its outline's reach in that direction).
- Hopper growth (Bollada, Jimack & Mullis 2023): edges and corners outgrow the face centres, so
  every face is a stepped funnel of square terraces down to a pit.
The reveal follows each cube's own growth: its outline scaled from its nucleus."""

import math

import numpy as np

from art import SS, Canvas, H, L, W, half_vector, hexc, mix, noise, silhouette
from cubes import outline, visible
from geology import first_free, poisson_nuclei

# Bursts (YIQ hue turn; the rose tint sits at ~28 deg) land on real halite colours:
TURNS = [0, 115, -50]   # pale rose halite -> blue/violet halite (Wieliczka, Searles Lake) -> orange-amber halite (Searles Lake)
LAST_GBUFFER = None

CLEAR, PINK, ROSE = hexc("d6d1d3"), hexc("dcaab5"), hexc("9c5868")


def brine(cv):
    """Dark wet mud under shallow brine: plain, gently rippled, with a few broad soft salt-crust
    hazes where it dried back (low contrast, no fine rims). Wet = glossy, crust = matte."""
    n = noise(cv.rng, cv.w, cv.h, 220 * SS)
    c = noise(cv.rng, cv.w, cv.h, 160 * SS, 3)
    f = noise(cv.rng, cv.w, cv.h, 4 * SS, 2)
    crust = np.clip((c - 0.58) / 0.22, 0, 1) ** 1.5 * 0.45
    ripple = noise(cv.rng, cv.w, cv.h, 70 * SS, 2)
    gy, gx = np.gradient(ripple * 6.0 + f * 0.6 * crust)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    mud = mix(hexc("16191b"), hexc("2c3133"), n) * (0.94 + 0.12 * f)[..., None]
    alb = mix(mud, hexc("7d7a76") * (0.9 + 0.2 * f)[..., None], crust)
    lam = np.clip(nrm @ L, 0, 1)
    sp = np.clip(nrm @ half_vector(), 0, 1) ** 50 * (1 - crust)
    cv.rgb[:] = np.clip(alb * (0.45 + 0.7 * lam)[..., None] + 0.22 * sp[..., None] * hexc("cfdde2"), 0, 1)
    cv.alb[:], cv.nrm[:], cv.gl[:] = alb, nrm, 0.6 * (1 - crust) + 0.08 * crust
    cv.a[:] = 1.0
    cv.t[:] = (0.05 * n).astype(np.float32)


def rot_top(rng):
    """A cube floating face-up, tipped a little toward a random side and spun."""
    tilt, az, spin = rng.uniform(0.15, 0.5), rng.uniform(0, 2 * math.pi), rng.uniform(0, math.pi / 2)

    def rz(a):
        return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])

    rx = np.array([[1, 0, 0], [0, math.cos(tilt), -math.sin(tilt)], [0, math.sin(tilt), math.cos(tilt)]])
    return rz(az) @ rx @ rz(spin - az)


def reach(rot, d):
    """How far the cube's outline (half-edge 1) extends from its centre in screen direction d."""
    p = np.array(outline(rot, 0.0, 0.0, 1.0))
    return float((p @ d).max())


def grow(rng, rate, v, duration):
    """JMAK nuclei and each cube's final half-edge: limited by contact with earlier neighbours
    (they meet where their outlines touch along the line between them) and by the end time."""
    acc = []

    def free(x, y, t):
        ok = first_free(acc, v * 0.8, x, y, t)
        if ok:
            acc.append((x, y, t))
        return ok

    nuclei = poisson_nuclei(rng, rate, duration, 1024, 600, free=free)
    rots = [rot_top(rng) for _ in nuclei]
    t_end = duration * 1.25
    halves = []
    for i, (x, y, t) in enumerate(nuclei):
        h = v * (t_end - t)
        for j, (xj, yj, tj) in enumerate(nuclei):
            if j == i:
                continue
            dvec = np.array([xj - x, yj - y])
            dist = float(np.hypot(*dvec))
            if dist < 1e-6:
                continue
            u = dvec / dist
            ki, kj = reach(rots[i], u), reach(rots[j], -u)
            t_meet = (dist / v + ki * t + kj * tj) / (ki + kj)   # both outlines grow until they touch
            if t_meet > t:
                h = min(h, v * (t_meet - t))
        halves.append(h)
    return nuclei, rots, halves, t_end


def face_shader(nr, eu, ev, half, terr, tint, gloss_k, tm):
    """A hopper face: square terraces stepping down to a pit, each step's wall facing the centre;
    clear salt deepening to rose toward the pit, glassy, with a bright lip at each step."""

    def f(X, Y, uv):
        u, v = uv(X, Y)
        au, av = np.abs(u), np.abs(v)
        d = np.clip(np.maximum(au, av), 0, 1)
        k = np.floor(d * terr)
        fr = d * terr - k
        su = (au >= av)[..., None]
        inward = np.where(su, -np.sign(u)[..., None] * eu, -np.sign(v)[..., None] * ev)
        wall = (fr < 0.3) & (k >= 1)
        pit = k < 1
        n = np.where(wall[..., None], 0.25 * inward + nr, nr + 0.1 * inward)   # shallow steps: soft terraces
        n = np.where(pit[..., None], nr, n)
        n = n / np.linalg.norm(n, axis=-1, keepdims=True)
        lam = np.clip(n @ L, 0, 1)
        # a camera at finite distance: the highlight sits in one spot of a face, not over all of it
        vx, vy = (W * SS / 2 - X) / (1.0 * W * SS), (H * SS / 2 - Y) / (1.0 * W * SS)
        hp = np.dstack([vx + L[0], vy + L[1], 1 + L[2] + np.zeros_like(vx)])
        hp /= np.linalg.norm(hp, axis=-1, keepdims=True)
        sp = np.clip((n * hp).sum(-1), 0, 1) ** 90
        depth = 1 - d
        alb = mix(CLEAR, mix(PINK, ROSE, depth ** 1.5), np.clip(tint * (0.45 + 0.75 * depth), 0, 1))
        alb = np.where(pit[..., None], alb * 0.78, alb)
        lip = np.exp(-(((fr - 0.33) / 0.05) ** 2)) * (k >= 1) * (0.1 + 0.6 * lam)   # internal reflection at the step
        col = alb * (0.3 + 0.55 * lam)[..., None] + 0.12 * PINK * (1 - lam)[..., None]   # soft, translucent
        col = col + gloss_k * sp[..., None] + 0.05 * lip[..., None]
        return np.clip(col, 0, 1), np.where(pit, 0.85, 0.74) + 0.14 * d, alb, n, gloss_k * np.ones_like(d)

    return f


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    brine(cv)
    cv.base()
    nuclei, rots, halves, t_end = grow(rng, rate=rng.uniform(45, 80), v=rng.uniform(110, 160), duration=1.0)
    order = sorted(range(len(nuclei)), key=lambda i: nuclei[i][2])   # earlier cubes first
    for i in order:
        x, y, t = nuclei[i]
        half, rot = halves[i], rots[i]
        if half < 5:
            continue
        cx, cy, hp = x * SS, y * SS, half * SS
        span = half / (rng.uniform(110, 160)) / t_end
        tm = silhouette(outline(rot, cx, cy, hp), cx, cy, 0.06 + 0.9 * t / t_end, max(0.05, 0.9 * span))
        terr = int(rng.integers(4, 8))
        tint, gk = rng.uniform(0.45, 1.0), rng.uniform(0.3, 0.5)
        for q, nr, k, uv in visible(rot, cx, cy, hp):
            eu, ev = rot[:, (k + 1) % 3], rot[:, (k + 2) % 3]
            sh = face_shader(nr, eu, ev, hp, terr, tint, gk, tm)
            cv.poly(q, lambda X, Y, sh=sh, uv=uv: sh(X, Y, uv), t=tm)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.3, 0.75)
    return cv.finish()
