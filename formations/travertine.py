"""Travertine look-dev: hot-spring terraces (Pamukkale, Mammoth Hot Springs).

Model: Goldenfeld, Chan & Veysey (2006), PRL 96, 254501. Carbonate precipitates from a thin
sheet of spring water at a rate that rises with the flow speed (faster flow over a lip degasses
CO2 faster), and falls as the water's calcite is used up downstream. That free-boundary
instability grows rimstone dams where the flow speeds up over a lip, and still pools form behind
them, at every scale down the slope. Here the landscape evolves on a grid each render: water is
routed down the current surface (pools fill to their lips, priority flood), its flux and speed set
the deposition, and the surface rises. Randomized per seed: the slope's roughness, the springs
along the top, the precipitation and exhaustion constants, the light. Reveal = deposition time.
"""

import heapq
import math

import numpy as np
from PIL import Image, ImageFilter

from art import SS, Canvas, L, half_vector, hexc, mix, noise

# only the pool water (and the warm mats) take a burst; the white travertine stays white
TURNS = [0, 16, -16]   # milky turquoise (Pamukkale) -> jade green (Huanglong, Plitvice) -> deep blue (Band-e Amir)
LAST_GBUFFER = None

GW, GH = 80, 47        # simulation grid (a cell ~13 px on screen)
STEPS = 320
NB = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))


def flood(h):
    """Priority flood (water surface): pools fill to their lips; water leaves at the bottom edge. A tiny gradient across flats lets the routing find each pool's outlet."""
    gh, gw = h.shape
    fill = np.full_like(h, np.inf)
    heap = []
    for y in range(gh):
        for x in range(gw):
            if y == gh - 1:
                fill[y, x] = h[y, x]
                heapq.heappush(heap, (h[y, x], y, x))
    eps = 1e-5
    while heap:
        z, y, x = heapq.heappop(heap)
        for dx, dy in NB[:4]:
            yy, xx = y + dy, x + dx
            if 0 <= yy < gh and 0 <= xx < gw and fill[yy, xx] == np.inf:
                fill[yy, xx] = max(h[yy, xx], z + eps)
                heapq.heappush(heap, (fill[yy, xx], yy, xx))
    return fill


def route(fill, source):
    """Sheet flow down the water surface: each row passes its water to the three cells below it,
    split by how far the surface drops to each (a flat pool splits evenly), so the water spreads as
    a sheet rather than gathering into channels. Returns flux and each cell's steepest drop."""
    gh, gw = fill.shape
    q = source.astype(np.float64).copy()
    drop_max = np.zeros_like(fill)
    for y in range(gh - 1):
        row, nxt = fill[y], fill[y + 1]
        ws, drops = [], []
        for dx in (-1, 0, 1):
            tgt = np.full(gw, np.inf)
            xs, xe = max(0, -dx), gw - max(0, dx)
            tgt[xs:xe] = nxt[xs + dx:xe + dx]
            d = (row - tgt) / (1.414 if dx else 1.0)
            drops.append(d)
            ws.append(np.where(np.isfinite(d), np.clip(d, 0, None) ** 1.2 + 1e-7, 0.0))
        tot = ws[0] + ws[1] + ws[2] + 1e-12
        for dx, w in zip((-1, 0, 1), ws):
            part = q[y] * w / tot
            xs, xe = max(0, -dx), gw - max(0, dx)
            q[y + 1, xs + dx:xe + dx] += part[xs:xe]
        drop_max[y] = np.max(np.where(np.isfinite(drops), drops, -1), axis=0)
    drop_max[-1] = drop_max[-2]
    return q, np.clip(drop_max, 0, None)


def blur(a, sigma):
    """Gaussian smoothing (edges padded by reflection)."""
    pad = int(3 * sigma) + 1
    b = np.pad(a, pad, mode="reflect")
    ky = np.fft.fftfreq(b.shape[0])[:, None]
    kx = np.fft.fftfreq(b.shape[1])[None, :]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (kx * kx + ky * ky))
    return np.real(np.fft.ifft2(np.fft.fft2(b) * g))[pad:-pad, pad:-pad]


def rank(a):
    """Rank-normalize to 0..1, keeping the order (ties share a value)."""
    flat = a.ravel()
    order = np.argsort(flat, kind="stable")
    r = np.empty_like(flat)
    r[order] = np.linspace(0, 1, flat.size)
    return r.reshape(a.shape)


def evolve(rng):
    """Run the deposition model. Returns final height, pool depth, flux, deposit, and per cell the
    model time (0..1) its terrace was built or its pool formed."""
    yy, xx = np.mgrid[0:GH, 0:GW].astype(np.float64)
    rough = noise(rng, GW, GH, rng.uniform(5, 10), 3) - 0.5
    lobes = noise(rng, GW, GH, rng.uniform(14, 26), 2) - 0.5   # broad lobes: crescent dams
    h = 1.0 * (1 - yy / GH) + 0.035 * rough + 0.08 * lobes
    h += 0.04 * (noise(rng, GW, GH, 60, 2) - 0.5)
    h0 = h.copy()
    source = np.zeros_like(h)
    for _ in range(int(rng.integers(2, 6))):            # springs along the top
        sx = rng.uniform(0.1, 0.9) * GW
        source[0:3] += np.exp(-((xx[0:3] - sx) / rng.uniform(4, 16)) ** 2) * rng.uniform(0.5, 1.5)
    source[0:2] += rng.uniform(0.7, 1.1) * (0.6 + 0.8 * noise(rng, GW, 2, 20, 2))
    k_dep = rng.uniform(0.0012, 0.002)                  # precipitation rate constant
    film = rng.uniform(0.6, 0.9)                          # smoothing length of the sheet flow (cells)
    l_ex = rng.uniform(0.95, 1.4)                        # calcite exhaustion over the elevation drop
    dep = np.zeros_like(h)
    built = np.full(h.shape, np.inf)
    pooled = np.full(h.shape, np.inf)
    hist = []
    for s in range(STEPS):
        fill = flood(h)
        depth = fill - h
        q, slope = route(fill, source)
        wet = q > 0.02
        speed = np.sqrt(q) * np.sqrt(np.clip(slope, 0, None) * GW) + 1e-6
        supply = np.exp(-(fill[0:3].mean() - fill).clip(0) / l_ex)   # calcite used up below the springs
        rel = speed / (np.median(speed[wet]) + 1e-9) if wet.any() else speed
        rate = k_dep * np.clip(rel, 0, 4) ** 1.5 * supply * wet * np.where(depth > 1.5e-3, 0.05, 1.0)
        rate = blur(rate, film)   # the water film's speed varies smoothly: sets the terrace scale
        h += rate
        dep += rate
        hist.append(dep.copy())
        pooled = np.where((depth > 4e-3) & np.isinf(pooled), s / STEPS, pooled)
    for s, d in enumerate(hist):                          # a cell's dam starts once it has 15% of its deposit
        built = np.where((d >= 0.15 * dep) & np.isinf(built) & (dep > 1e-4), s / STEPS, built)
    fill = flood(h)
    q, _ = route(fill, source)
    built = np.where(np.isinf(built), 1.0, built)
    dams = built.copy()   # the latest dam within a few cells: a pool cannot hold water before its dams
    for _ in range(2):
        dams = np.maximum.reduce([dams, np.roll(dams, 1, 0), np.roll(dams, -1, 0), np.roll(dams, 1, 1), np.roll(dams, -1, 1)])
    when = np.where(np.isfinite(pooled), np.maximum(pooled, dams), built)
    when = blur(when, 0.8)
    when = rank(when)   # the model's order, spread evenly over the growth
    return h0, h, fill - h, q, dep, when


def up(a, w, h):
    """Bicubic resample of a model field to the canvas."""
    return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w, h), Image.BICUBIC), np.float32)


def normals(z, scale):
    gy, gx = np.gradient(z * scale)
    n = np.dstack([-gx, -gy, np.ones_like(gx)])
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    h0, h, depth, q, dep, when = evolve(rng)
    W2, H2 = cv.w, cv.h
    # sample the model through a gentle noise warp: scalloped, organic rims instead of grid shapes
    wx = (noise(rng, W2, H2, 30 * SS, 3) - 0.5) * 22 * SS
    wy = (noise(rng, W2, H2, 30 * SS, 3) - 0.5) * 14 * SS
    gy_, gx_ = np.mgrid[0:H2, 0:W2]
    sx = np.clip((gx_ + wx).astype(np.int32), 0, W2 - 1)
    sy = np.clip((gy_ + wy).astype(np.int32), 0, H2 - 1)

    def warp(a):
        return up(a, W2, H2)[sy, sx]

    z0, z = up(h0, W2, H2), warp(h)
    d = np.clip(warp(depth), 0, None)
    fq = np.clip(warp(q), 0, None)
    dp = np.clip(warp(dep), 0, None)
    tw = warp(when)
    fine = noise(rng, W2, H2, 6 * SS, 3)
    lam_fine = noise(rng, W2, H2, 40 * SS, 2)
    hv = half_vector()
    relief = 380.0 / SS          # vertical exaggeration of the model heights

    # ---- background: the bare slope with a film of spring water, before the terraces
    n0 = normals(z0 + 0.002 * fine, relief)
    rock = mix(hexc("8d8578"), hexc("bdb4a4"), np.clip(0.3 + 0.8 * (lam_fine - 0.5) + 0.4 * (fine - 0.5), 0, 1))
    lit0 = np.clip(0.3 + 0.7 * (n0 @ L), 0, 1.2)
    cv.rgb[:] = np.clip(rock * lit0[..., None], 0, 1)
    cv.a[:] = 1.0
    cv.m[:] = 0.0
    cv.alb[:] = rock
    cv.nrm[:] = n0
    cv.gl[:] = 0.2
    Y = np.mgrid[0:H2, 0:W2][0].astype(np.float32)
    cv.t[:] = 0.08 * Y / H2
    cv.base()

    # ---- the terraces
    nt = normals(z + 0.0012 * fine, relief * 0.55)
    age = np.clip(dp / (dp.max() + 1e-9), 0, 1)
    steep = np.clip((1 - nt[..., 2]) * 8, 0, 1)
    lamin = 1 - 0.5 * steep * (0.5 - 0.5 * np.sin(z * relief * 0.9 + 6 * lam_fine))   # laminae on dam faces
    cream, ivory, tan = hexc("e9e1d0"), hexc("f8f4ea"), hexc("c9b89a")
    trav = mix(cream, ivory, np.clip(0.4 + 0.6 * age, 0, 1))
    trav = mix(trav, tan, np.clip((0.25 - age) * 2.0, 0, 1) * 0.25)
    trav = trav * (0.9 + 0.1 * lamin)[..., None] * (0.94 + 0.1 * fine)[..., None]
    # warm microbial mats where hot water runs thin and fast near the springs (Mammoth's oranges)
    hot = np.clip(np.log1p(fq) / 3.0, 0, 1) * np.clip((z - z.max() + 0.12) * 12, 0, 1) * (d < 3e-3)
    mats = mix(hexc("c8793a"), hexc("8a4b26"), np.clip(fine, 0, 1))
    trav = mix(trav, mats, 0.75 * hot)
    lit = np.clip(0.7 + 0.38 * (nt @ L) + 0.12 * (L[2] - 0.7), 0, 1.06) + 0.06 * steep   # white curtains
    # a wet sheen where water sheets over the dams
    wetf = np.clip(np.log1p(fq) / 2.0, 0, 1) * (d < 3e-3)
    sp = np.clip(nt @ hv, 0, 1)
    tcol = trav * lit[..., None] * (1 - 0.12 * wetf)[..., None] + (wetf * (0.55 * sp ** 40))[..., None]
    # the pools: turquoise over the white floor, sun glint and sky on the surface
    pool = np.clip(d / 0.02, 0, 1)
    wcol = mix(hexc("d3e3dc"), hexc("6aa5a6"), np.clip(pool ** 0.6, 0, 1))   # milky shallows to mineral turquoise
    ripple = noise(rng, W2, H2, 10 * SS, 2) - 0.5
    nw = np.dstack([0.12 * ripple, 0.12 * np.roll(ripple, 7, 0), np.ones_like(ripple)])
    nw /= np.linalg.norm(nw, axis=2, keepdims=True)
    floor = trav * np.clip(0.55 + 0.5 * (nt @ L), 0, 1.2)[..., None]
    absorb = 1 - np.exp(-d * 110)
    under = mix(floor * hexc("dce9e4"), wcol, absorb)
    glint = np.clip(nw @ hv, 0, 1) ** 220 * 1.4 + np.clip(nw @ hv, 0, 1) ** 18 * 0.12
    sky = hexc("e9f4fb") * 0.1
    pcol = under * (0.75 + 0.35 * L[2]) + glint[..., None] + sky
    water = np.clip((d - 2.5e-3) / 3e-3, 0, 1)   # pools stop short of the rim
    inner = np.asarray(Image.fromarray((water * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(9 * SS)), np.float32) / 255.0
    inner = np.clip((inner - 0.5) * 2.2, 0, 1) * water          # 0 at the rim .. 1 well inside
    wcol = mix(hexc("d6e6df"), hexc("528f8b"), np.clip(0.25 * pool + 0.85 * inner, 0, 1) ** 0.8)   # calcite-milky turquoise, deeper toward the middle
    absorb = np.clip(1 - np.exp(-(d * 60 + inner * 2.2)), 0, 1)
    under = mix(floor * hexc("e0ebe6"), wcol, absorb)
    pcol = under * (0.8 + 0.3 * L[2]) + glint[..., None] + sky
    wimg = Image.fromarray((water * 255).astype(np.uint8))
    halo = np.asarray(wimg.filter(ImageFilter.GaussianBlur(5 * SS)), np.float32) / 255.0
    rim = np.clip(halo * 2.2, 0, 1) * (1 - water)   # the white lip around each pool
    tcol = mix(tcol, ivory * np.clip(0.75 + 0.35 * (nt @ L), 0, 1.2)[..., None] + (0.4 * sp ** 30)[..., None], 0.7 * rim)
    col = mix(tcol, pcol, water)
    cv.rgb[:] = np.clip(col * 0.9, 0, 1)
    cv.alb[:] = mix(trav, mix(floor * 0.9, wcol, absorb), water)
    cv.nrm[:] = mix(nt, nw, water)
    cv.gl[:] = 0.15 + 0.45 * wetf * (1 - water) + 0.8 * water
    cv.m[:] = np.clip(water + 0.6 * hot, 0, 1)   # the water's colour (and the mats), never the stone
    t = 0.1 + 0.86 * np.clip(tw + 0.02 * (fine - 0.5), 0, 1)
    cv.tc[:] = t
    cv.t[:] = t
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.2, 0.88)
    return cv.finish()
