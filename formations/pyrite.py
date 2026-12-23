"""Pyrite look-dev: pale-brass metallic cubes with striated faces (striations turn 90 degrees from
face to face), intergrown on dark grey shale, photographed under one studio softbox.

Growth: nucleation and growth with impingement (JMAK: Kolmogorov 1937, Johnson & Mehl 1939,
Avrami 1939): cubes nucleate at random times and still-free places, grow at one speed as their
own cube outline, and stop where they meet; the reveal follows their arrival times.

Shading: a metal is its reflection. Each face reflects a dark studio with one softbox at the key
light L (plus a wide dim fill); a slight perspective (camera at finite distance) gives every face
a gradient. Striations are grooves: they tilt the normal across the stripe, so they flash in bands
wherever the face's reflection nears the softbox, and stay faint elsewhere."""

import math

import numpy as np

from art import SS, Canvas, L, W, H, hexc, mix, noise
from cubes import grow_cubes, seams, up, visible

# Bursts = real pyrite tarnish only (YIQ hue turn of the brass, ~-20 deg):
TURNS = [0, 28, 135]   # pale brass -> copper-bronze tarnish -> peacock (blue-violet iridescent) tarnish
LAST_GBUFFER = None

BRASS, BRONZE = np.array([0.80, 0.70, 0.43], np.float32), np.array([0.76, 0.56, 0.30], np.float32)
WHITE = np.array([1.0, 0.98, 0.92], np.float32)


def shale(cv):
    """Dark grey shale, matte, with a sparse dust of pyrite grains."""
    n = noise(cv.rng, cv.w, cv.h, 160 * SS)
    f = noise(cv.rng, cv.w, cv.h, 6 * SS, 3)
    alb = mix(hexc("191715"), hexc("45413c"), np.clip(0.25 + 0.8 * (n - 0.35) + 0.4 * (f - 0.5), 0, 1))
    grit = cv.rng.random((cv.h, cv.w)) > 0.998
    alb = np.where(grit[..., None], hexc("a8893f"), alb)
    gy, gx = np.gradient(f * 3.0)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ L, 0, 1)
    cv.rgb[:] = np.clip(alb * (0.45 + 0.7 * lam)[..., None], 0, 1)
    cv.alb[:], cv.nrm[:], cv.gl[:] = alb, nrm, 0.1
    cv.a[:] = 1.0
    cv.t[:] = (0.06 * n).astype(np.float32)


def studio(r, c):
    """What a mirror sees in direction r (c = r . L): a wall-sized softbox on the light's side
    (cube faces seen corner-on reflect near the horizon, so the wall is what they see), a dim
    overhead, a dark floor and the far side dark; plus the hot lamp itself. A cube therefore shows
    a bright, a mid and a dark face, with streaks where a face's reflection crosses the lamp."""
    lh = np.array([L[0], L[1]]) / (np.hypot(L[0], L[1]) + 1e-6)
    rh = np.hypot(r[..., 0], r[..., 1]) + 1e-6
    ch = (r[..., 0] * lh[0] + r[..., 1] * lh[1]) / rh          # azimuth toward the light: -1 .. 1
    wall = ((1 + ch) / 2) ** 2 * np.exp(-((r[..., 2] - 0.1) ** 2) / 0.6)
    over = np.clip(r[..., 2], 0, 1)
    return 0.16 + 0.25 * over + 1.3 * wall + 1.0 * np.exp(-(1 - c) / 0.06)


def face_shader(nr, e_w, along_u, half, rng, owned, alb):
    """One metallic face (see module doc). e_w: the in-face axis the grooves tilt the normal along."""
    period = rng.uniform(1.8, 2.8) * SS                 # canvas px per striation
    freq = half / period * math.pi                       # radians per unit of the face coordinate
    ph1, ph2, ph3 = rng.uniform(0, 6.28, 3)
    und = rng.normal(0, 0.035, 2)                        # the face is not quite flat
    cam = 1.8 * W * SS                                   # camera distance (canvas px)

    def make(uv):
        def f(X, Y):
            u, v = uv(X, Y)
            w = v if along_u else u
            o = u if along_u else v
            # irregular grooves: two incommensurate frequencies, strength varying along the face
            g = np.sin(w * freq + 1.3 * np.sin(w * 2.1 + ph1)) + 0.5 * np.sin(w * freq * 0.37 + ph2)
            amp = 0.09 * (0.55 + 0.45 * np.sin(o * 1.7 + w * 0.9 + ph3))
            n = nr[None, None, :] + (amp * g)[..., None] * e_w + (und[0] * u + und[1] * v)[..., None] * e_w
            n = n / np.linalg.norm(n, axis=-1, keepdims=True)
            vx, vy = (W * SS / 2 - X) / cam, (H * SS / 2 - Y) / cam
            vv = np.dstack([vx, vy, np.ones_like(vx)])
            vv /= np.linalg.norm(vv, axis=-1, keepdims=True)
            nv = np.clip((n * vv).sum(-1), 0, 1)
            r = 2 * nv[..., None] * n - vv
            c = np.clip(r @ L, -1, 1)
            env = studio(r, c)
            fres = (1 - nv) ** 5
            lam = np.clip(n @ L, 0, 1)
            stripe = 0.94 + 0.06 * g / 1.5                # groove shadows read even off-highlight
            col = alb * (env * stripe + 0.12 * lam)[..., None] + (0.55 * np.exp(-(1 - c) / 0.006) + 0.25 * fres)[..., None] * WHITE
            ix = np.clip(X.astype(np.int32), 0, owned.shape[1] - 1)
            iy = np.clip(Y.astype(np.int32), 0, owned.shape[0] - 1)
            return np.clip(col, 0, 1), owned[iy, ix], np.broadcast_to(alb, col.shape), n, 0.9
        return f

    return make


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    shale(cv)
    cv.base()
    grains, owner, tn = grow_cubes(rng, rate=rng.uniform(260, 380), v=rng.uniform(120, 170), duration=1.0,
                                   tilt=0.4, cover=0.9)
    owner_up, t_up = up(owner), up(np.where(np.isfinite(tn), tn, 1.0))

    def tmap(X, Y):
        return 0.06 + 0.92 * t_up[np.clip(Y.astype(np.int32), 0, cv.h - 1), np.clip(X.astype(np.int32), 0, cv.w - 1)]

    for i, (x, y, _t, rot, half) in enumerate(grains):
        if half < 3:
            continue
        owned = (owner_up == i).astype(np.float32)
        tm = (lambda X, Y: tmap(X, Y))                  # one time function per crystal
        alb = mix(BRASS, BRONZE, rng.uniform(0, 0.3)) * rng.uniform(0.92, 1.05)
        for q, nr, k, uv in visible(rot, x * SS, y * SS, half * SS):
            along_u = k % 2 == 0                         # striations turn from face to face
            e_w = rot[:, (k + 2) % 3] if along_u else rot[:, (k + 1) % 3]
            cv.poly(q, face_shader(nr, e_w, along_u, half * SS, rng, owned, alb)(uv), t=tm)
    seams(cv, owner_up, 0.6)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.35, 0.75)
    return cv.finish()
