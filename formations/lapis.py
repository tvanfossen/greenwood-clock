"""Lapis lazuli look-dev: a polished slab of deep ultramarine lazurite, mottled, with golden
pyrite specks and white calcite veins and wisps.

Growth:
- Lazurite grains: nucleation and growth with impingement (JMAK: Kolmogorov 1937, Johnson & Mehl
  1939, Avrami 1939): grains nucleate at random times and free places and grow until they meet;
  the reveal follows their arrival.
- Host: calcite marble with diopside, painted first; calcite veins follow a crack network
  propagated tip by tip (Iben & O'Brien 2006), broken up by noise into ragged pinch-and-swell
  calcite that the lazurite never replaced.
- Pyrite: small cubes in clusters, each growing as its own outline where its grain arrives."""

import math

import numpy as np
from PIL import Image, ImageFilter

import cracknet
from art import SS, Canvas, L, half_vector, hexc, mix, noise, silhouette
from cubes import outline, rotation, visible
from geology import first_free, impinge, poisson_nuclei

# Bursts recolour only the lazurite (YIQ hue turn; ultramarine sits at ~146 deg) to real lapis grades:
TURNS = [0, -38, 22]   # deep ultramarine (Afghan) -> violet-blue -> denim/azure blue (Chilean)
LAST_GBUFFER = None

BLUES = [hexc("15237f"), hexc("1a2b92"), hexc("121e70"), hexc("1d309c"), hexc("172689")]
CALCITE, DIOPSIDE = hexc("b9bfcc"), hexc("3d4a4c")


def grains(rng, w, h):
    """JMAK lazurite grains at (w, h): arrival times (0..1), owners and nucleation times (0..1)."""
    acc = []
    v = rng.uniform(30, 45)

    def free(x, y, t):
        ok = first_free(acc, v, x, y, t)
        if ok:
            acc.append((x, y, t))
        return ok

    nuc = poisson_nuclei(rng, rng.uniform(1100, 1700), 1.0, w, h, free=free)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    arrival, owner = impinge(xs + 0.5, ys + 0.5, nuc, v)
    t0 = np.array([t for _, _, t in nuc], np.float32)
    return arrival / arrival.max(), owner, len(nuc), t0 / max(float(t0.max()), 1e-6)


def blur(m, r):
    img = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))
    return np.asarray(img, np.float32) / 255.0


def polish(cv):
    """The slab's polished face: gently domed (a lens of light across it)."""
    ys, xs = np.mgrid[0:cv.h, 0:cv.w].astype(np.float32)
    cxn, cyn = (xs - cv.w / 2) / cv.w, (ys - cv.h / 2) / cv.h
    nrm = np.dstack([0.35 * cxn, 0.35 * cyn, np.ones_like(cxn)])
    return nrm / np.linalg.norm(nrm, axis=2, keepdims=True)


def lit_slab(alb, nrm, gloss):
    lam = np.clip(nrm @ L, 0, 1)
    sp = np.clip(nrm @ half_vector(), 0, 1)
    return np.clip(alb * (0.32 + 0.78 * lam)[..., None]
                   + (gloss * (0.4 * sp ** 140 + 0.05 * sp ** 10))[..., None] * hexc("eef1ff"), 0, 1)


def vein_mask(cv, rng):
    """Calcite veins along a crack network (Iben & O'Brien 2006) that wanders, pinches and swells:
    the crack path rasterised, then broken up by noise so its edges are ragged, its width varies
    and it fades out in places; a feathered halo of calcite wisps around it."""
    tips = []
    for _ in range(int(rng.integers(1, 3))):
        x, y = rng.uniform(100, 924), rng.uniform(80, 520)
        a = rng.uniform(0, 2 * math.pi)
        tips += [(x, y, a, 0.0, 0), (x, y, a + math.pi, 0.0, 0)]
    segs = cracknet.grow(rng, tips, lambda x, y: -20 < x < 1044 and -20 < y < 620, step=3.0, speed=900.0,
                         wander=0.14, branch_p=0.012, branch_angle=(0.3, 0.8))
    shape = (cv.h, cv.w)
    if not segs:
        return np.zeros(shape, np.float32)
    core, _ = cracknet.raster(shape, segs, lambda s: max(1.0, 2.5 * 0.6 ** s[5]), lambda s: 1.0, SS)
    body = blur(core, 3 * SS)
    body = body / max(float(body.max()), 1e-6)          # 1 on the crack, falling off ~3 px either side
    swell = np.clip((noise(rng, cv.w, cv.h, 70 * SS, 3) - 0.35) / 0.3, 0, 1)   # pinch and swell
    rag = noise(rng, cv.w, cv.h, 4 * SS, 3)             # ragged grain-scale edges
    thr = 0.85 - 0.75 * swell                           # wide where it swells, gone where it pinches
    vein = np.clip((body * (0.6 + 0.8 * rag) - thr) / 0.12, 0, 1)
    wisp = blur(core, 14 * SS)
    wisp = wisp / max(float(wisp.max()), 1e-6) * np.clip((noise(rng, cv.w, cv.h, 12 * SS, 3) - 0.4) * 2.0, 0, 1)
    return np.clip(np.maximum(vein, 0.45 * wisp * (0.4 + 0.6 * swell)), 0, 1)


def marble(cv, rng, nrm, vein):
    """The host: white-grey calcite marble with grey-green diopside, and the calcite veins. Painted
    first; lazurite then replaces it grain by grain wherever it is not vein or calcite cloud."""
    big = noise(rng, cv.w, cv.h, 160 * SS, 3)
    fine = noise(rng, cv.w, cv.h, 3 * SS, 2)
    alb = mix(hexc("8e8d89"), hexc("cfcdc6"), np.clip(0.3 + 0.9 * (big - 0.4), 0, 1)) * (0.88 + 0.24 * fine)[..., None]
    dio = np.clip((noise(rng, cv.w, cv.h, 50 * SS, 3) - 0.66) / 0.1, 0, 1)
    alb = mix(alb, DIOPSIDE, dio * 0.55)
    alb = mix(alb, hexc("dcdad3") * (0.9 + 0.14 * fine)[..., None], vein)
    cv.rgb[:] = lit_slab(alb, nrm, 0.85)
    cv.alb[:], cv.nrm[:], cv.gl[:] = alb, nrm, 0.85
    cv.a[:] = 1.0
    cv.t[:] = 0.0


def slab(cv, rng, nrm, vein):
    """The lazurite: grains (JMAK), each its own blue, mottled, replacing the marble. A grain
    crystallises at its JMAK arrival, delayed by how late the fluid front reached its region, so
    the blue spreads through the marble in patches rather than as evenly sown dots."""
    g = 4 * SS // 2   # canvas px per grain-grid cell (grid at half display resolution)
    arr, own, n, t0 = grains(rng, 512, 300)
    wx = (noise(rng, cv.w, cv.h, 18 * SS, 2) - 0.5) * 6 * SS
    wy = (noise(rng, cv.w, cv.h, 18 * SS, 2) - 0.5) * 6 * SS
    ys, xs = np.mgrid[0:cv.h, 0:cv.w]
    gx = np.clip(((xs + wx) / g).astype(np.int32), 0, 511)
    gy = np.clip(((ys + wy) / g).astype(np.int32), 0, 299)
    o, t = own[gy, gx], arr[gy, gx]
    front = noise(rng, 512, 300, 120, 3)
    front = (front - front.min()) / (np.ptp(front) + 1e-6)
    tf = front[gy, gx]
    # a grain crystallises whole (no disc growing from its centre): at its own nucleation time,
    # delayed by the fluid front, with a little grain-scale ragging on its edge
    t = 0.4 * t0[o] + 0.6 * tf + 0.04 * noise(rng, cv.w, cv.h, 3 * SS, 2)
    t = (t - t.min()) / (np.ptp(t) + 1e-6)
    pal = np.mean(BLUES, axis=0) * rng.uniform(0.96, 1.04, (n, 1))
    tilt = rng.normal(0, 0.015, (n, 2))
    big = noise(rng, cv.w, cv.h, 220 * SS, 3)
    mid = noise(rng, cv.w, cv.h, 40 * SS, 3)
    fine = noise(rng, cv.w, cv.h, 3 * SS, 2)
    speck = noise(rng, cv.w, cv.h, 1.5 * SS, 1)
    alb = pal[o] * (0.7 + 0.55 * big)[..., None] * (0.85 + 0.3 * mid)[..., None]
    alb = alb * (0.82 + 0.36 * fine)[..., None] + (np.clip(speck - 0.8, 0, 1) * 0.6)[..., None] * hexc("3c58d8")
    cloud = np.clip((noise(rng, cv.w, cv.h, 90 * SS, 4) - 0.6) / 0.18, 0, 1) ** 1.5   # calcite left unreplaced
    alpha = np.clip(1 - 0.92 * cloud, 0, 1) * (1 - vein)
    alpha = alpha * (0.85 + 0.15 * fine)                 # lazurite thins to marble at its edges
    n2 = nrm.copy()
    n2[..., 0] += tilt[o, 0]
    n2[..., 1] += tilt[o, 1]
    n2 /= np.linalg.norm(n2, axis=2, keepdims=True)
    col = lit_slab(alb, n2, 0.85)
    cv.paint(0, 0, cv.w, cv.h, alpha, lambda X, Y: (col, 1.0, alb, n2, 0.85), t=lambda X, Y: 0.05 + 0.65 * t)
    return t


def pyrite(cv, rng, tgrain):
    """Golden specks: small cubes in a few clusters, each appearing as its grain arrives."""
    hv = half_vector()
    gold = hexc("c9a64e")
    for _ in range(int(rng.integers(4, 9))):
        cx, cy, spread = rng.uniform(0, 1024), rng.uniform(0, 600), rng.uniform(20, 90)
        for _ in range(int(rng.integers(5, 25))):
            x, y = cx + rng.normal(0, spread), cy + rng.normal(0, spread)
            if not (0 <= x < 1024 and 0 <= y < 600):
                continue
            half = rng.uniform(0.8, 3.5) * SS
            rot = rotation(rng, tilt=0.6)
            px, py = x * SS, y * SS
            t0 = float(0.05 + 0.65 * tgrain[int(py), int(px)]) + 0.01
            tm = silhouette(outline(rot, px, py, half), px, py, t0, 0.03)
            for q, nr, _k, _uv in visible(rot, px, py, half):
                lam, sp = max(0.0, float(nr @ L)), max(0.0, float(nr @ hv)) ** 30
                c = np.clip(gold * (0.25 + 0.95 * lam) + 0.8 * sp, 0, 1)
                cv.poly(q, lambda X, Y, c=c, nr=nr: (c, 1.0, gold, nr, 0.9), t=tm, shift=0.0)   # not the subject


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    nrm = polish(cv)
    vein = vein_mask(cv, rng)
    marble(cv, rng, nrm, vein)
    cv.base()
    tg = slab(cv, rng, nrm, vein)
    pyrite(cv, rng, tg)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.25, 0.8)
    return cv.finish()
