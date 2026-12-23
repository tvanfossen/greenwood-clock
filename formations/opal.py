"""Opal look-dev: a polished precious-opal face: a potch body (dark grey-blue black opal, or milky
white opal) in which patches of play-of-colour flash as the light catches them.

Growth model: domains of ordered silica spheres nucleate at random places and times in the
silica gel and grow until they meet (JMAK impingement, geology.poisson_nuclei / geology.impinge);
they grow a little faster along the gel's settling direction (one per render), so patches are
elongated and the flash is directional; boundaries are where the fronts met, wavy. Colour model
(Sanders 1964, geology.opal_rgb): each domain has a sphere spacing d (mostly blue-green, some
gold-red) and a lattice-plane normal near the surface normal that bends across the domain
(curvature), so its colour rolls across it as a broad flash rather than a flat tile; it reflects
lambda = 2 d n_eff cos(theta), theta between that normal and the half-vector of the per-render
light art.L and the viewer. Domains turned away stay potch, as real opal does at some angles.
Each patch fades in as its domain orders (three-step fade), over the potch shown from frame 0.

Writes out/opal_<seed>_domains.json ({spacing, nx, ny, nz, cx, cy, stri} per domain: cx, cy the
curvature) and out/opal_<seed>_dom.png (uint16 domain id per display pixel) for live re-lighting."""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from art import SS, Canvas, H, W, half_vector, hexc, mix, noise
from fieldkit import blur
from geology import first_free, impinge, opal_rgb, poisson_nuclei
from malachite import background, fade_paint

# play-of-colour really runs blue-green dominant (common), green-gold dominant, and violet-blue
TURNS = [0, 45, -40]   # blue-green flash -> green-gold flash -> violet-blue flash
LAST_GBUFFER = None
N_EFF = 1.37
OUT = Path(__file__).parent / "out"


def domains(rng, n):
    """Per patch: sphere spacing (nm), lattice-plane normal, curvature, striation angle."""
    u = rng.random(n)
    spacing = np.select([u < 0.42, u < 0.8, u < 0.93], [rng.uniform(152, 175, n), rng.uniform(175, 200, n),
                                                        rng.uniform(200, 224, n)], rng.uniform(224, 250, n))
    tilt = np.minimum(np.abs(rng.normal(0, 0.16, n)), 0.4)
    az = rng.uniform(0, 2 * math.pi, n)
    nrm = np.stack([np.sin(tilt) * np.cos(az), np.sin(tilt) * np.sin(az), np.cos(tilt)], -1)
    curv = rng.normal(0, 0.38, (n, 2))   # how far the planes turn across a patch (per 100 px)
    return spacing, nrm, curv, rng.uniform(0, math.pi, n)


def jewel(c):
    """Opal colour as the eye sees it: green toned toward its luminance, mids deepened, so the
    flash reads as gem colour rather than neon."""
    lum = (c @ np.array([0.3, 0.59, 0.11], np.float32))[..., None]
    green = np.clip(c[..., 1:2] - np.maximum(c[..., 0:1], c[..., 2:3]), 0, 1)
    c = c + (lum - c) * np.clip(1.2 * green, 0, 0.45)
    c = c * np.array([1.0, 0.9, 0.92], np.float32)
    return np.clip(c, 0, 1.2) ** 1.15


def potch(rng, w, h, X, Y, hv, white):
    """The opal's body: black (dark grey-blue, faint cloudy depth) or white (milky, soft), a
    polished dome whose glare sits where it mirrors the light. Returns (colour, albedo, shade)."""
    cloud = noise(rng, w, h, 90 * SS, 3)
    fine = noise(rng, w, h, 8 * SS, 2)
    if white:
        alb = mix(hexc("a9aeb4"), hexc("d2d4d2"), np.clip(0.2 + 0.8 * cloud, 0, 1))
    else:
        alb = mix(hexc("0f1116"), hexc("2a2f3a"), np.clip(0.1 + 0.9 * cloud * (0.7 + 0.5 * fine), 0, 1))
    sx, sy = w * (0.5 + 0.42 * hv[0] / hv[2]), h * (0.5 + 0.42 * hv[1] / hv[2])
    gloss = np.exp(-(((X - sx) / (w * 0.22)) ** 2 + ((Y - sy) / (h * 0.17)) ** 2))
    r = np.sqrt(((X - w * 0.5) / (w * 0.65)) ** 2 + ((Y - h * 0.5) / (h * 0.65)) ** 2)
    shade = np.clip(1.06 - 0.25 * r * r, 0.6, 1.06)
    col = alb * shade[..., None] + (0.1 * gloss)[..., None] * np.array([0.92, 0.95, 1.0], np.float32)
    return col, alb, shade


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    hv = half_vector()
    white = seed % 3 == 0
    body, alb, shade = potch(rng, w, h, X, Y, hv, white)
    background(cv, body, alb, None, 0.8)

    # domains: nucleation in still-free gel at a constant rate, growth (faster along the settling
    # direction) until impingement, on a wavy plane; solved on the half grid
    span = 0.9 * math.hypot(w, h) / 8.0
    nuclei = poisson_nuclei(rng, rng.uniform(150, 230) / span, span, w, h)
    kept = []
    for x, y, t in nuclei:
        if first_free(kept, 1.0, x, y, t):
            kept.append((x, y, t))
    ang, elong = rng.uniform(0, math.pi), rng.uniform(1.6, 2.6)
    ca, sa = math.cos(ang), math.sin(ang)
    wa, wb = noise(rng, w, h, 110 * SS, 3) - 0.5, noise(rng, w, h, 110 * SS, 3) - 0.5
    Xw, Yw = (X + 40 * SS * wa)[::2, ::2], (Y + 40 * SS * wb)[::2, ::2]

    def gauge(i, Xg, Yg):
        dx, dy = Xg - kept[i][0], Yg - kept[i][1]
        return np.hypot((dx * ca + dy * sa) / elong, -dx * sa + dy * ca)

    bh, oh = impinge(Xw, Yw, kept, 1.0, gauge=gauge)
    best = np.repeat(np.repeat(bh, 2, 0), 2, 1)[:h, :w]
    owner = np.repeat(np.repeat(oh, 2, 0), 2, 1)[:h, :w]
    n = len(kept)
    spacing, nrm, curv, sang = domains(rng, n)

    # each patch one lattice orientation, bending across it (its colour rolls); the stone is
    # turned until a fair share of the patches catch this light
    sx_, sy_ = np.array([k[0] for k in kept]), np.array([k[1] for k in kept])
    du, dv = (X - sx_[owner]) / (100 * SS), (Y - sy_[owner]) / (100 * SS)
    for k in (0.0, 0.2, 0.4, 0.6, 0.8):
        pn = nrm[:, :2] + k * np.array(hv[:2])
        pc = (pn @ np.array(hv[:2]) + nrm[:, 2] * hv[2]) / np.sqrt((pn ** 2).sum(1) + nrm[:, 2] ** 2)
        if np.mean(pc > 1 - 0.03) >= 0.35:
            break
    nx = pn[owner, 0] + curv[owner, 0] * du
    ny = pn[owner, 1] + curv[owner, 1] * dv
    nz = nrm[owner, 2]
    cos_t = (nx * hv[0] + ny * hv[1] + nz * hv[2]) / np.sqrt(nx * nx + ny * ny + nz * nz)
    order = rng.uniform(0.6, 1.0, n)[owner]
    # a narrow reflection lobe on a curving lattice: each patch flashes as a rolling streak where
    # its planes pass the mirror angle, dimming away from it (directional flash, not a flat tile)
    lobe = np.exp(-(1 - np.clip(cos_t, 0, 1)) / 0.02)
    fire = jewel(opal_rgb(spacing[owner], N_EFF, cos_t)) * np.clip(order * (0.01 + 1.35 * lobe), 0, 1.2)[..., None]
    # inside a patch the flash is not flat: soft brighter and duller clouds (local order), and the
    # patch edges dim (disorder where domains met); then a little softening (no vector edges)
    along = noise(rng, w, h, 34 * SS, 3)
    fire = fire * (0.55 + 0.6 * along)[..., None]
    edge = np.zeros((h, w), np.float32)
    edge[:, 1:] += owner[:, 1:] != owner[:, :-1]
    edge[1:, :] += owner[1:, :] != owner[:-1, :]
    rim = np.clip(blur(np.clip(edge, 0, 1), 3 * SS) * 6, 0, 1)
    fire = blur(fire * (1 - 0.6 * rim)[..., None], 1.5 * SS)
    lum = fire.max(axis=2)
    if white:   # white opal: the milky body scatters, the colour reads pastel and softer
        col = body + 0.75 * fire * shade[..., None] * (1 - 0.35 * body)
    else:
        col = body + fire * shade[..., None]
    cover = np.clip(lum / 0.12, 0, 1)

    tmax = float(np.percentile(best, 99.5))
    tt = np.clip((best - best.min()) / (tmax - best.min()), 0, 1)
    tg = (0.06 + 0.88 * tt).astype(np.float32)
    fade_paint(cv, np.clip(col, 0, 1), tg, cover, steps=(0.25, 0.5, 0.75, 1.0), dt=0.015, alb=alb, gloss=0.85, composited=True)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(2, 0.18, 0.7)

    # sidecars for live re-lighting: per-domain lattice data and the display-pixel domain map
    OUT.mkdir(exist_ok=True)
    recs = [{"spacing": round(float(spacing[i]), 1), "nx": round(float(pn[i, 0]), 5),
             "ny": round(float(pn[i, 1]), 5), "nz": round(float(nrm[i, 2]), 5),
             "cx": round(float(curv[i, 0]), 4), "cy": round(float(curv[i, 1]), 4),
             "stri": round(float(sang[i]), 4)} for i in range(n)]
    (OUT / f"opal_{seed}_domains.json").write_text(json.dumps(recs))
    dom = owner[SS // 2::SS, SS // 2::SS][:H, :W].astype(np.uint16)
    Image.fromarray(dom).save(OUT / f"opal_{seed}_dom.png")
    return cv.finish()
