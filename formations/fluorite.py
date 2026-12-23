"""Fluorite look-dev: glassy cubes zoned purple and green in bands parallel to their faces, lit
from inside, grown as an intergrown cluster on dark rock.

Growth: nucleation and growth with impingement (JMAK: Kolmogorov 1937, Johnson & Mehl 1939,
Avrami 1939): cubes nucleate at random times and still-free places, grow at one speed as their
own cube outline, and stop where they meet; the reveal follows their arrival times."""

import numpy as np

from art import SS, Canvas, L, half_vector, hexc, mix, noise
from cubes import grow_cubes, seams, up, visible

# Bursts (YIQ hue turn; purple ~96 deg, sea-green ~-141 deg) land on real fluorite colours:
TURNS = [0, 45, -100]   # Illinois purple + Rogerley green -> Blanchard blue + green-yellow -> Cave-in-Rock honey-amber + violet

GREEN, TEAL, PURPLE, DEEP = hexc("7fc9a6"), hexc("3f8f7e"), hexc("7a3cc0"), hexc("240845")
PALE = hexc("e8f6f0")


def matrix(cv):
    n = noise(cv.rng, cv.w, cv.h, 120 * SS)
    f = noise(cv.rng, cv.w, cv.h, 8 * SS, 3)
    col = mix(hexc("141218"), hexc("47404d"), np.clip(0.25 + 0.9 * (n - 0.35) + 0.35 * (f - 0.5), 0, 1))
    cv.rgb[:] = col
    cv.a[:] = 1.0
    cv.t[:] = (0.06 * n).astype(np.float32)
    cv.m[:] = 0.0


def face_shader(nr, lu, lv, half, phase, tint, kind, lines, edge_at, owned, tmap):
    """One face: zoning by distance to the face edge, light from L (diffuse, a sheen band across
    the face toward the light, edge light on the lit side, inner glow offset toward the light)."""
    lam = max(0.0, float(nr @ L))
    sp = max(0.0, float(nr @ half_vector()))
    ln = np.hypot(lu, lv) + 1e-6
    du, dv = lu / ln, lv / ln                  # the light's direction across this face
    if kind == 0:     # green heart, purple rim
        core, rim = mix(GREEN, TEAL, tint), mix(PURPLE, DEEP, 0.25 * tint)
    elif kind == 1:   # purple through, lavender heart
        core, rim = mix(hexc("c7a6ee"), PURPLE, 0.4 * tint), mix(PURPLE, DEEP, 0.4)
    else:             # sea-green with a thin violet skin
        core, rim = mix(GREEN, hexc("a8e0c8"), tint), mix(hexc("5aa58e"), PURPLE, 0.6)

    def shade(uv):
        def f(X, Y):
            u, v = uv(X, Y)
            d = np.clip(np.maximum(np.abs(u), np.abs(v)), 0, 1)
            z = d + 0.006 * np.sin(u * 13 + v * 11 + phase)
            zone = np.clip((z - edge_at) / 0.16, 0, 1)
            base = mix(core, rim, zone)
            bands = sum(np.exp(-(((z - b) / 0.009) ** 2)) for b in lines)   # phantom growth lines
            base = mix(base, DEEP, np.clip(bands, 0, 1) * 0.5)
            base = mix(base, DEEP, np.clip((z - 0.7) / 0.3, 0, 1) * 0.35)
            base = mix(base, PALE, np.clip((0.25 - z) / 0.25, 0, 1) * 0.25)   # clear heart
            s = u * du + v * dv                                    # -1 away from the light .. 1 toward
            glow = np.clip(1 - np.hypot(u - 0.3 * du, v - 0.3 * dv), 0, 1) ** 2 * 0.32
            col = base * (0.35 + 0.7 * lam) + base * glow[..., None]
            sheen = np.exp(-(((s - 0.35) * 1.6) ** 2) * 6) * (0.06 + 0.45 * sp ** 10)
            edge = np.clip(1 - (1 - d) * half / (1.3 * SS), 0, 1) * np.clip(0.15 + 0.6 * lam + 0.4 * s, 0, 1)
            col = col + sheen[..., None] + 0.55 * edge[..., None]
            ix = np.clip(X.astype(np.int32), 0, owned.shape[1] - 1)
            iy = np.clip(Y.astype(np.int32), 0, owned.shape[0] - 1)
            return np.clip(col, 0, 1), (0.8 + 0.15 * d) * owned[iy, ix]
        return f

    return shade


def render(seed=1):
    cv = Canvas(seed)
    rng = cv.rng
    matrix(cv)
    cv.base()
    grains, owner, tn = grow_cubes(rng, rate=rng.uniform(140, 220), v=rng.uniform(150, 210), duration=1.0, tilt=0.4,
                                   cover=0.8)   # growth stops before the cluster closes: host rock shows
    owner_up, t_up = up(owner), up(np.where(np.isfinite(tn), tn, 1.0))
    tmap = lambda X, Y: 0.06 + 0.92 * t_up[np.clip(Y.astype(np.int32), 0, cv.h - 1), np.clip(X.astype(np.int32), 0, cv.w - 1)]
    for i, (x, y, _t, rot, half) in enumerate(grains):
        if half < 4:
            continue
        owned = (owner_up == i).astype(np.float32)
        tm = (lambda X, Y: tmap(X, Y))   # one time function per crystal
        kind = int(rng.choice(3, p=[0.55, 0.3, 0.15]))
        lines = sorted(rng.uniform(0.35, 0.97, int(rng.integers(2, 6))))
        edge_at, phase, tint = rng.uniform(0.3, 0.6), rng.uniform(0, 6.28), rng.random()
        for q, nr, k, uv in visible(rot, x * SS, y * SS, half * SS):
            i_ax, j_ax = (k + 1) % 3, (k + 2) % 3
            lu, lv = float(L @ rot[:, i_ax]), float(L @ rot[:, j_ax])
            shader = face_shader(nr, lu, lv, half * SS, phase, tint, kind, lines, edge_at, owned, tmap)(uv)
            cv.poly(q, shader, t=tm)
    seams(cv, owner_up, 0.55)
    cv.glow(5, 0.3, 0.62)
    return cv.finish()
