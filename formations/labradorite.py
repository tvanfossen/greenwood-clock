"""Labradorite look-dev: a polished slab of grey-black feldspar whose schiller patches flash
electric blue, teal, gold and copper as the light moves.

Colour model: labradorescence comes from Bøggild-intergrowth exsolution lamellae: thin
alternating layers that reflect, like opal's lattice (Sanders 1964, geology.opal_rgb), the
wavelength lambda = 2 d n cos(theta) for lamella spacing d and theta between the lamella normal
and the half-vector of the light art.L and the viewer. Domains of one spacing and orientation grew
by nucleation and impingement (JMAK, geology.poisson_nuclei / impinge, stretched along the
crystal's elongation); inside each domain albite twinning alternates the lamella tilt in sharp
stripes, so alternate stripes light and go dark. Off-angle domains stay dark.
Per render: the domain growth, the stone's lamella orientation, the spacing zoning, the twin
stripes, the body's mottling and cleavage, and the light. Writes out/labradorite_<seed>_domains.json
({spacing, nx, ny, nz, twin}) and out/labradorite_<seed>_dom.png (uint16: domain id * 2 + twin
parity) for live re-lighting."""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from art import SS, Canvas, H, L, W, half_vector, hexc, mix, noise
from fieldkit import blur, feathered, orientation
from geology import first_free, impinge, opal_rgb, poisson_nuclei
from malachite import background, fade_paint

# labradorite schiller really comes blue-dominant, green-dominant and violet/purple-dominant
TURNS = [0, 55, -60]   # blue flash -> green flash -> violet flash
LAST_GBUFFER = None
N_EFF = 1.56
OUT = Path(__file__).parent / "out"


def body(rng, w, h, X, Y):
    """Grey-black feldspar: mottled, with faint cleavage traces and dark needle inclusions."""
    big = noise(rng, w, h, 160 * SS)
    mid = noise(rng, w, h, 40 * SS, 3)
    alb = mix(hexc("16191c"), hexc("3a3f42"), np.clip(0.25 + 0.7 * big * (0.6 + 0.6 * mid), 0, 1))
    alb = mix(alb, hexc("4a4d48"), np.clip((mid - 0.62) * 3, 0, 1) * 0.5)       # paler feldspar
    a = rng.uniform(0, math.pi)
    u = X * math.cos(a) + Y * math.sin(a)
    cleave = np.clip(1 - np.abs(((u / (37 * SS) + 3 * big) % 1.0) - 0.5) / 0.012, 0, 1)
    cleave *= np.clip((noise(rng, w, h, 90 * SS) - 0.55) * 4, 0, 1)            # broken, not ruled
    alb = alb * (1 - 0.35 * cleave)[..., None]
    return alb, big


def domains(rng, w, h, X, Y, elong, ang):
    """JMAK growth of schiller domains, elongated along the crystal: owner and arrival time."""
    v = 1.0
    span = 0.9 * math.hypot(w, h) / 7.0
    nuc = poisson_nuclei(rng, 420 / span, span, w, h)
    kept = []
    for x, y, t in nuc:
        if first_free(kept, v, x, y, t):
            kept.append((x, y, t))
    ca, sa = math.cos(ang), math.sin(ang)

    def gauge(i, X, Y):
        dx, dy = X - kept[i][0], Y - kept[i][1]
        return np.hypot((dx * ca + dy * sa) / elong, -dx * sa + dy * ca)

    bh, oh = impinge(X[::2, ::2], Y[::2, ::2], kept, v, gauge=gauge)   # half grid: 4x faster
    best = np.repeat(np.repeat(bh, 2, 0), 2, 1)[:h, :w]
    owner = np.repeat(np.repeat(oh, 2, 0), 2, 1)[:h, :w]
    return kept, best, owner


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    hv = half_vector()
    alb, big = body(rng, w, h, X, Y)

    # the stone's lamella orientation: near the mirror direction of this light, so it flashes
    tilt0 = rng.uniform(0.15, 0.45)
    az0 = math.atan2(hv[1], hv[0]) + rng.normal(0, 0.35)
    base_n = np.array([math.sin(tilt0) * math.cos(az0), math.sin(tilt0) * math.sin(az0), math.cos(tilt0)])
    hv_tilt = math.acos(min(1.0, hv[2]))
    near = np.array([math.sin(hv_tilt) * math.cos(az0), math.sin(hv_tilt) * math.sin(az0), hv[2]])
    base_n = base_n * 0.25 + near * 0.75 + rng.normal(0, 0.06, 3) * np.array([1, 1, 0])
    base_n /= np.linalg.norm(base_n)
    # a little off the mirror, so only where the field bends back does the stone flash
    off_a = rng.uniform(0, 2 * math.pi)
    base_n = base_n + 0.07 * np.array([math.cos(off_a), math.sin(off_a), 0.0])
    base_n /= np.linalg.norm(base_n)

    ang = rng.uniform(0, math.pi)
    kept, best, owner = domains(rng, w, h, X, Y, rng.uniform(1.8, 3.2), ang)
    n = len(kept)
    # the lamella normal: one smooth, gently bending field over the whole stone (so colour rolls
    # continuously across a flash zone); domains only nudge it, feathered over a few pixels
    fx, fy, fz = orientation(rng, w, h, base_n, rng.uniform(0.26, 0.34), scales=(520, 260, 120))
    # the stone is turned until a fair share of it catches this light (a cutter shows the flash face)
    for k in (0.0, 0.25, 0.5, 0.75):
        gx, gy = fx + k * (hv[0] - fx.mean()), fy + k * (hv[1] - fy.mean())
        c = (gx * hv[0] + gy * hv[1] + fz * hv[2]) / np.sqrt(gx * gx + gy * gy + fz * fz)
        if np.mean(c > 1 - 0.012) >= 0.3:
            break
    fx, fy = gx, gy
    dn = rng.normal(0, 0.012, (n, 2)).astype(np.float32)
    off = feathered(dn, owner, 6 * SS)
    # spacing: a smooth zoning field (mostly blue-teal, warmer zones gold-copper), domains nudge it
    zone = noise(rng, w, h, 320 * SS, 2)
    warm_t = rng.uniform(0.64, 0.78)
    warm = np.clip((zone - warm_t) / 0.12, 0, 1)
    warm = warm * warm * (3 - 2 * warm)                                 # smooth, not a cut edge
    spacing = (140 + 34 * zone) * (1 - warm) + (188 + 20 * np.clip(zone - warm_t, 0, 1)) * warm
    spacing = spacing + feathered(rng.normal(0, 2.0, n).astype(np.float32), owner, 6 * SS)
    order = feathered(rng.uniform(0.78, 1.0, n).astype(np.float32), owner, 6 * SS)

    # albite twin lamellae are far finer than a screen pixel: they are not drawn (a drawn hatch
    # read as screen-door moire); their parity is 0 everywhere in the sidecar
    pa = ang + math.pi / 2
    parity = np.zeros((h, w), np.int32)
    twin_t = 0.0
    tx, ty = -math.sin(pa), math.cos(pa)
    nx = fx + off[..., 0]
    ny = fy + off[..., 1]
    nz = fz
    nl = np.sqrt(nx * nx + ny * ny + nz * nz)
    cos_t = (nx * hv[0] + ny * hv[1] + nz * hv[2]) / nl
    lobe = np.exp(-(1 - np.clip(cos_t, 0, 1)) / 0.009)
    schiller = opal_rgb(spacing, N_EFF, cos_t) * np.clip(order * (0.01 + 1.5 * lobe), 0, 1.25)[..., None]
    barren = np.clip((big - 0.36) / 0.2, 0.0, 1)
    incl = np.clip((noise(rng, w, h, 38 * SS, 2) - 0.84) * 9, 0, 1)         # a few dark inclusions
    schiller *= (barren * (1 - incl))[..., None]
    alb = alb * (1 - 0.6 * incl)[..., None]
    nrm = np.stack([fx, fy, fz], -1)
    spacing_dom = spacing[np.clip(np.array([k[1] for k in kept]).astype(int), 0, h - 1),
                          np.clip(np.array([k[0] for k in kept]).astype(int), 0, w - 1)]
    twin_arr = np.full(n, twin_t)

    # polished slab: soft gloss where the face mirrors the light
    sxg, syg = w * (0.5 + 0.42 * hv[0] / hv[2]), h * (0.5 + 0.42 * hv[1] / hv[2])
    gloss = np.exp(-(((X - sxg) / (w * 0.26)) ** 2 + ((Y - syg) / (h * 0.2)) ** 2))
    diff = max(0.0, float(L[2]))
    base_col = alb * (0.55 + 0.5 * diff) + (0.08 * gloss)[..., None]

    # the slab is there from frame 0; the schiller then blooms in domain by domain (JMAK arrival,
    # softened across boundaries and bent by a smooth offset), each pixel fading in over three
    # steps, starting right at the beginning of the grow
    background(cv, base_col, alb, None, 0.6)
    tt = np.clip(best / np.percentile(best, 99.5), 0, 1).astype(np.float32)
    t_front = blur(tt, 28 * SS) + 0.16 * (noise(rng, w, h, 70 * SS, 2) - 0.5)
    lo_f, hi_f = np.percentile(t_front, [0.5, 99.5])
    t_front = np.clip((t_front - lo_f) / max(float(hi_f - lo_f), 1e-6), 0, 1)
    tg = (0.05 + 0.85 * t_front).astype(np.float32)
    cover = np.clip(schiller.max(axis=2) / 0.08, 0, 1)
    fade_paint(cv, np.clip(base_col + schiller, 0, 1), tg, cover, steps=(0.25, 0.5, 0.75, 1.0), dt=0.015,
               alb=alb, gloss=0.6, composited=True)

    OUT.mkdir(exist_ok=True)
    ky = np.clip(np.array([k[1] for k in kept]).astype(int), 0, h - 1)
    kx = np.clip(np.array([k[0] for k in kept]).astype(int), 0, w - 1)
    recs = [{"spacing": round(float(spacing_dom[i]), 1), "nx": round(float(nrm[ky[i], kx[i], 0] + dn[i, 0]), 5),
             "ny": round(float(nrm[ky[i], kx[i], 1] + dn[i, 1]), 5), "nz": round(float(nrm[ky[i], kx[i], 2]), 5),
             "twin": round(float(twin_arr[i]), 4)} for i in range(n)]
    meta = {"twin_axis": [round(tx, 5), round(ty, 5)], "domains": recs}
    (OUT / f"labradorite_{seed}_domains.json").write_text(json.dumps(meta))
    dom = (owner * 2 + parity)[SS // 2::SS, SS // 2::SS][:H, :W].astype(np.uint16)
    Image.fromarray(dom).save(OUT / f"labradorite_{seed}_dom.png")
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.3, 0.6)
    return cv.finish()


_ = ImageFilter
