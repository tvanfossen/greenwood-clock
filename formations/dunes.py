"""Dunes look-dev: a dune field seen from above at golden hour.

Model: Kroy, Sauermann & Herrmann (2002), PRL 88, 054301, the minimal model of aeolian dunes:
- the wind's shear stress over the sand surface h, perturbed by the hill's own shape
  (tau = tau0 [1 + A (K * h_x + B h_x)], K the Hilbert-type kernel, done in Fourier space as
  A (kx^2 / |k| + i B kx) h_hat);
- the sand flux relaxes toward its saturated value over the saturation length,
  dq/dx = (q_s(tau) - q) / l_s (solved exactly in Fourier space: q_hat = q_s_hat / (1 + i kx l_s)),
  with q_s ~ (tau - tau_t)^1.5 and no erosion of bare ground;
- mass conservation dh/dt = -div q, with avalanches where the lee slope exceeds the angle of
  repose (34 deg) and no wind shear in the separation bubble behind the brink, so slip faces form.
How much sand there is decides the dune type: little gives crescent barchans, more gives
transverse ridges. Randomized per seed: sand supply (so the dune type), initial heaps, the light,
the wind (it blows from the sun's side, so the slip faces stand in shadow).
Rendering: the model's windward surface is kept; downwind of every crest the slip face is built
as its own plane at the angle of repose falling from the brink (the repose envelope along the
wind), so brinks are knife edges. Reveal = when the sand at each place accumulated.
"""

import math

import numpy as np
from PIL import Image

from art import SS, Canvas, L, half_vector, hexc, mix, noise

# the burst is the light on the sand (only the sunlit dunes take it; shade and flats stay):
TURNS = [0, -12, 13]   # golden-hour ochre -> high-sun gold (Saharan erg) -> sunset rust (Namib, Sossusvlei)
LAST_GBUFFER = None

GW, GH = 192, 128       # simulation grid (periodic)
CELL = 12.0             # canvas px per cell
STEPS = 600
REPOSE = math.tan(math.radians(34))


def _k():
    kx = np.fft.fftfreq(GW)[None, :] * 2 * np.pi
    ky = np.fft.fftfreq(GH)[:, None] * 2 * np.pi
    k = np.sqrt(kx * kx + ky * ky)
    k[0, 0] = 1.0
    return kx, k


def envelope(h, slope):
    """Along +x (periodic): e(x) = max over x' <= x of h(x') - slope (x - x'). The shadow line a
    brink casts downwind: the separation bubble (model) or the slip face (render)."""
    n = h.shape[1]
    x = np.arange(2 * n, dtype=h.dtype) * slope
    e = np.maximum.accumulate(np.concatenate([h, h], axis=1) + x, axis=1) - x
    return e[:, n:]


def cone(h, slope):
    """Grey dilation of h by a repose cone (L1 diamond, periodic): z = max over p' of
    h(p') - slope |p - p'|. Slip faces at the angle of repose in every direction from the brink."""
    z = h
    for ax in (1, 0):
        zt = np.swapaxes(z, 0, 1) if ax == 0 else z
        fwd = envelope(zt, slope)
        bwd = envelope(zt[:, ::-1], slope)[:, ::-1]
        zt = np.maximum(zt, np.maximum(fwd, bwd))
        z = np.swapaxes(zt, 0, 1) if ax == 0 else zt
    return np.ascontiguousarray(z)


def avalanche(h, iters=6):
    """Relax slopes steeper than the angle of repose (slip faces)."""
    for _ in range(iters):
        for ax, sh in ((1, 1), (1, -1), (0, 1), (0, -1)):
            d = h - np.roll(h, sh, axis=ax)
            m = 0.25 * np.clip(d - REPOSE, 0, None)
            h = h - m + np.roll(m, -sh, axis=ax)
    return h


def evolve(rng):
    """Run the minimal model (wind along +x). Returns the final sand height (cells) and, per cell,
    the model time (0..1) its sand accumulated."""
    yy, xx = np.mgrid[0:GH, 0:GW].astype(np.float64)
    kx, k = _k()
    sand = rng.uniform(0.25, 0.8)                       # mean sand thickness: barchans .. ridges
    h = np.zeros((GH, GW))
    for _ in range(int(rng.integers(14, 28))):          # initial heaps
        cx, cy = rng.uniform(0, GW), rng.uniform(0, GH)
        r = rng.uniform(6, 14)
        d2 = np.minimum(np.abs(xx - cx), GW - np.abs(xx - cx)) ** 2 + np.minimum(np.abs(yy - cy), GH - np.abs(yy - cy)) ** 2
        h += rng.uniform(2.0, 5.0) * np.exp(-d2 / (r * r))
    h += np.clip(noise(rng, GW, GH, 30, 3) - 0.45, 0, None) * 2.0 * sand
    h *= sand * GW * GH / max(h.sum(), 1e-9)
    hist = []
    A, B, l_s, dt = 3.0, 0.1, 2.0, 0.35
    kern = A * (kx * kx / k + 1j * B * kx)
    relax = 1.0 / (1.0 + 1j * kx * l_s)
    k2 = kx * kx + (np.fft.fftfreq(GH)[:, None] * 2 * np.pi) ** 2
    damp = np.exp(-dt * (0.003 * k2 + 0.004 * k2 * k2))   # grain-scale smoothing; keeps the grid scale quiet
    for s in range(STEPS):
        hh = np.fft.fft2(h)
        tau = 1.0 + np.real(np.fft.ifft2(kern * hh))
        tau = np.where(envelope(h, 0.2) > h + 0.02, 0.0, tau)   # separation bubble: no shear
        qs = np.clip(tau - 0.9, 0, None) ** 1.5 * np.clip(h / 0.3, 0, 1)   # bare ground gives no sand
        qh = np.fft.fft2(qs) * relax                    # flux relaxed over the saturation length
        h = np.real(np.fft.ifft2((hh - dt * 1j * kx * qh) * damp))   # dh/dt = -dq/dx
        h = avalanche(np.clip(h, 0, None), 3)           # bare ground does not erode
        if s % 50 == 0:
            hist.append((s / STEPS, h.copy()))
    hist.append((1.0, h.copy()))
    built = np.full(h.shape, 1.0)
    for tt, hh in reversed(hist):    # last time the sand here was under half its final height
        built = np.where((hh < 0.5 * h) & (built == 1.0), tt, built)
    built = np.where(h > 0.15, built, 0.0)
    for _ in range(3):   # soft fronts, no grid steps
        built = (built + np.roll(built, 1, 0) + np.roll(built, -1, 0) + np.roll(built, 1, 1) + np.roll(built, -1, 1)) / 5
    order = np.argsort(built.ravel(), kind="stable")   # the model's order, spread over the growth
    r = np.empty(built.size)
    r[order] = np.linspace(0, 1, built.size)
    return h, r.reshape(built.shape)


def up_periodic(a, f):
    """Bicubic upsample of a periodic field by f (wraps at the edges)."""
    p = 3
    ap = np.pad(a, p, mode="wrap").astype(np.float32)
    big = np.asarray(Image.fromarray(ap, "F").resize((ap.shape[1] * f, ap.shape[0] * f), Image.BICUBIC), np.float32)
    return big[p * f:(p + a.shape[0]) * f, p * f:(p + a.shape[1]) * f]


def sample(a, X, Y):
    """Bilinear periodic lookup of a at float coords (X, Y)."""
    h, w = a.shape
    x0, y0 = np.floor(X).astype(np.int64), np.floor(Y).astype(np.int64)
    fx, fy = (X - x0).astype(np.float32), (Y - y0).astype(np.float32)
    x0, y0 = x0 % w, y0 % h
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    top = a[y0, x0] * (1 - fx) + a[y0, x1] * fx
    bot = a[y1, x0] * (1 - fx) + a[y1, x1] * fx
    return top * (1 - fy) + bot * fy


def surface(h, built, rng):
    """At render resolution in the wind frame (1 px = 1 display px): the windward surface from the
    model, and downwind of each crest the slip face as its own plane at the angle of repose falling
    from the brink (the repose envelope along the wind) to the floor between the dunes."""
    f = int(CELL)
    zs = zscale(h)
    s = np.clip(up_periodic(h, f), 0, None) * zs
    sx = np.gradient(blur(s, 2.0), axis=1)
    rising = blur((sx >= 0).astype(np.float32), 5.0) >= 0.5   # coherent from row to row
    floor = s.copy()   # on a lee: the height of the trough it falls to (scan upwind from each trough)
    n = s.shape[1]
    for _pass in range(2):   # periodic: twice round
        for x in range(n - 1, -1, -1):
            nxt = floor[:, (x + 1) % n]
            floor[:, x] = np.where(rising[:, x], s[:, x], np.minimum(s[:, x], nxt))
    floor = np.minimum(np.concatenate([floor] * 3, 0), np.inf)
    floor = np.minimum(_box(_box(floor, 8, 0), 8, 0)[s.shape[0]:2 * s.shape[0]], s)   # neighbouring rows agree (periodic)
    stoss = np.where(rising, s, floor)                     # past the crest the lee is rebuilt
    z = np.maximum(envelope(stoss, REPOSE), stoss)
    slip = np.clip((z - stoss - 0.3) / 2.5, 0, 1) * np.clip((z - floor) / 2.0, 0, 1)
    slip = np.clip(blur(slip, 1.5), 0, 1)
    zr = z
    for _ in range(3):
        zr = _box(zr, 3, 0)
    z = z + (zr - z) * slip   # the slip plane smooth across the wind (rows); the brink stays a crisp edge
    return z, slip, up_periodic(built, f)


def zscale(h):
    """Model height -> canvas px so the windward slopes stand at ~10-12 degrees."""
    g = np.gradient(h, axis=1)
    p = np.percentile(np.where(g > 0, g, 0), 97) + 1e-6
    return 0.19 * CELL / p


def _box(a, r, ax):
    n = a.shape[ax]
    c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(2)], mode="edge"), axis=ax)
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax)
    lo = np.take(c, np.arange(0, n), axis=ax)
    return (hi - lo) / (2 * r + 1)


def blur(a, r):
    """Near-Gaussian blur of a float field: three box passes each way (r ~ sigma)."""
    a = a.astype(np.float32)
    b = max(1, int(round(r * 0.9)))
    for _ in range(3):
        a = _box(_box(a, b, 0), b, 1)
    return a


def normals(z):
    gy, gx = np.gradient(z)
    n = np.dstack([-gx, -gy, np.ones_like(gx)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def shadow(z, lx, ly, lz, n=150):
    """Cast shadows over a height field (px units) toward the light; returns lit fraction."""
    gh, gw = z.shape
    ln = math.hypot(lx, ly) + 1e-9
    dx, dy, rise = lx / ln, ly / ln, lz / ln
    lit = np.ones(z.shape, np.float32)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    for i in range(1, n, 2):
        sx = np.clip((xx + dx * i).astype(np.int32), 0, gw - 1)
        sy = np.clip((yy + dy * i).astype(np.int32), 0, gh - 1)
        lit = np.where(z[sy, sx] > z + rise * i, 0.0, lit)
    return lit


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    h, built = evolve(rng)
    zw, slipw, tw = surface(h, built, rng)
    # the wind blows from the sun's side (rotated a little), so slip faces turn from the light
    lx, ly = float(L[0]), float(L[1])
    th = math.atan2(-ly, -lx) + rng.uniform(-0.5, 0.5)
    c, s_ = math.cos(th), math.sin(th)
    W2, H2 = cv.w, cv.h
    ys, xs = np.mgrid[0:H2, 0:W2].astype(np.float32)
    ox, oy = rng.uniform(0, zw.shape[1]), rng.uniform(0, zw.shape[0])
    # canvas px (SS) -> wind-frame px (one canvas display px = 1 wind px * SS)
    u = ((xs - W2 / 2) * c + (ys - H2 / 2) * s_) / SS + ox
    v = (-(xs - W2 / 2) * s_ + (ys - H2 / 2) * c) / SS + oy
    z = sample(zw, u, v) * SS
    slip = np.clip(sample(slipw, u, v), 0, 1)
    tb = sample(tw, u, v)
    fine = noise(rng, W2, H2, 4 * SS, 2)
    broad = noise(rng, W2, H2, 160 * SS, 2)
    zmax = float(np.percentile(z, 99.5)) + 1e-6
    sandy = np.clip(z / (0.08 * zmax), 0, 1)              # 0 on the firm interdune flats
    # wind ripples across the wind, everywhere but the slip faces (fainter on the flats)
    warp = 3.5 * noise(rng, W2, H2, 90 * SS, 3) + 0.8 * noise(rng, W2, H2, 18 * SS, 2)
    ph = u / 9.0 + warp + 0.05 * z / SS
    rip = np.sin(2 * math.pi * ph)
    rip = np.sign(rip) * np.abs(rip) ** 0.6               # sharper ripple crests
    near_brink = np.clip(blur((slip > 0.05).astype(np.float32), 6 * SS) * 5, 0, 1)   # ripples die out at the brink
    n = normals(z + SS * 0.16 * rip * (1 - near_brink) * (0.35 + 0.65 * sandy))
    n0 = normals(SS * 0.16 * 0.35 * rip)                  # the flats before the dunes
    # golden hour: the sun from L's azimuth, lowered; warm skylight and sand bounce fill the shade
    low = max(0.38, float(L[2]) * 0.6)
    sun_dir = np.array([lx, ly, low]) / math.sqrt(lx * lx + ly * ly + low * low)
    half = np.asarray(Image.fromarray(z.astype(np.float32), "F").resize((W2 // 2, H2 // 2), Image.BILINEAR), np.float32) / 2
    sh = shadow(half, lx, ly, low)
    sh = np.asarray(Image.fromarray(sh, "F").resize((W2, H2), Image.BILINEAR), np.float32)
    sh = np.clip(blur(sh, 4 * SS), 0, 1)                  # soft penumbra
    sun_t = np.clip(n @ sun_dir, 0, 1) * sh
    # skylight: more for faces open to the sky, less at the foot of a slip face (occlusion)
    occl = np.clip(1 - (blur(z, 30 * SS) - z) / (0.35 * zmax), 0.55, 1)
    fill = np.array([-lx, -ly, 1.4]) / math.sqrt(lx * lx + ly * ly + 1.96)   # the open sky opposite the sun
    # warm bounce off sunlit sand into the shade, strongest low on the slip faces
    bounce = np.clip(blur(sun_t, 25 * SS), 0, 1) * (1 - np.clip((z - blur(z, 30 * SS) + 0.3 * zmax) / (0.6 * zmax), 0, 1))
    tone = np.clip(0.5 + 0.7 * (broad - 0.5), 0, 1)
    sand_c = mix(hexc("c68a56"), hexc("dca870"), tone) * (0.96 + 0.07 * fine)[..., None]   # ochre sand; check render 1 was too pumpkin
    alb = sand_c * (0.82 + 0.18 * sandy)[..., None]       # flats: same sand, firmer and darker
    # shade ramp stays warm: a dusty skylight (sand-laden air) and orange bounce, a faint mauve at the deepest
    sun_c, sky_c, warm, haze = hexc("ffd4a6"), hexc("b8a096"), hexc("e0915a"), hexc("6e5a6a")

    def shade(n, alb, sh, occl, bounce):
        sun_t = np.clip(n @ sun_dir, 0, 1) * sh
        sky_t = (0.45 + 0.55 * np.clip(n @ fill, 0, 1)) * occl   # skylight, mostly from opposite the sun
        light = sun_c * 0.82 * sun_t[..., None] + sky_c * 0.55 * sky_t[..., None] + warm * 0.4 * bounce[..., None]
        cool = 1 - np.clip(sun_t / 0.35, 0, 1)
        col = alb * light + haze * (0.06 * cool * sky_t)[..., None]   # only a breath of cool in the deepest shade
        return col + (np.clip(n @ half_vector(), 0, 1) ** 40 * 0.06 * sh)[..., None] * sun_c
    col = shade(n, alb, sh, occl, bounce)
    # ---- background: the flat sand before the dunes build up
    g0 = alb
    one = np.ones_like(z)
    cv.rgb[:] = np.clip(shade(n0, g0, one, one, 0.0 * one), 0, 1)
    cv.a[:] = 1.0
    cv.m[:] = 0.0
    cv.alb[:] = g0
    cv.nrm[:] = n0
    cv.gl[:] = 0.05
    cv.t[:] = 0.04 * ys / H2
    cv.base()
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.alb[:] = alb
    cv.nrm[:] = n
    cv.gl[:] = 0.06
    cv.m[:] = sandy * (0.3 + 0.7 * np.clip(sun_t / 0.6, 0, 1))   # the light shifts: sunlit sand takes it most
    # the sand arrives with the wind: a front sweeping downwind, held back where the model settled
    # its sand late, and the crests last
    along = (xs - W2 / 2) * c + (ys - H2 / 2) * s_
    along = (along - along.min()) / (along.max() - along.min())
    key = (0.6 * along + 0.25 * blur(tb, 20 * SS) + 0.15 * z / zmax).ravel()
    r = np.empty(key.size, np.float32)
    r[np.argsort(key, kind="stable")] = np.linspace(0, 1, key.size, dtype=np.float32)
    t = 0.06 + 0.9 * r.reshape(z.shape)
    cv.tc[:] = t
    cv.t[:] = t
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.15, 0.85)
    return cv.finish()
