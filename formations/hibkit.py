"""Shared kit for hibiscus / rose of Sharon (and hydrangea leaves), built on flora.lamina
(translucent shading + surface data).

Petal margins ruffle by edge growth: Liang & Mahadevan (2011), "Growth, geometry, and mechanics
of a blooming lily", PNAS 108(14):5516-5521. Excess in-plane growth concentrated at the margin,
decaying inward over a length ell, makes the free edge longer than the tissue behind it; it buckles
out of plane with a wavelength set by ell and an amplitude that takes up the excess length
(for a sine of wavelength lam carrying strain eps: amplitude = lam * sqrt(eps) / pi), with a
second, finer generation of waves closest to the edge.

Iridescent base: Vignolini et al. (2015), "The flower of Hibiscus trionum is both visibly and
measurably iridescent", New Phytologist 205:97-101. Cuticular striations over the pigmented petal
base act as a diffraction grating; the first order seen from above has wavelength
d * |L . a| (a = across the striations, which run along the petal), so each petal shows its own
hue depending on how it faces the light. The striation period d is an assumption, chosen so the
first order is visible.
"""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import art
import flora
from art import SS, hexc, mix


def timed(cx, cy, ang, length, hw, t0, span):
    """An organ's time function: it grows out from its base (cx, cy) along its axis (art.organ),
    the flanks a little behind the midline."""
    return flora.organ_time(cx, cy, ang, length, hw, t0, span)


def outline(bx, by, ang, length, hw, n=40):
    ca, sa = math.cos(ang), math.sin(ang)
    us = np.linspace(0, 1, n)
    h = np.nan_to_num(np.maximum(hw(us), 0))
    left = [(bx + u * length * ca - w * sa, by + u * length * sa + w * ca) for u, w in zip(us, h)]
    right = [(bx + u * length * ca + w * sa, by + u * length * sa - w * ca) for u, w in zip(us, h)]
    return left + right[::-1]


def soft_shadow(cv, pts, tf, hgt, k):
    """A soft shadow of the outline pts, cast away from art.L, blurred by its height; the bbox is
    padded by the blur so it never clips. Part of the organ timed by tf."""
    lz = max(float(art.L[2]), 0.3)
    ox, oy = -float(art.L[0]) / lz * hgt, -float(art.L[1]) / lz * hgt
    blur = max(1.5, 0.6 * hgt)
    pad = int(3 * blur) + 3
    xs = [x + ox for x, _ in pts]
    ys = [y + oy for _, y in pts]
    x0, y0 = max(0, int(min(xs)) - pad), max(0, int(min(ys)) - pad)
    x1, y1 = min(cv.w, int(max(xs)) + pad), min(cv.h, int(max(ys)) + pad)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in zip(xs, ys)], fill=255)
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255.0
    m = np.clip((m - 0.04) / 0.96, 0, 1)   # no faint fringe: any touch counts as covering what lies below
    cv.paint(x0, y0, x1, y1, m, lambda X, Y: (np.zeros(3, np.float32), k), t=tf, shift=0.0)


def organ(cv, bx, by, ang, length, hw, t0, span, shadow=None, **kw):
    """flora.lamina with a cheap cached time function and a padded shadow. Returns the time fn."""
    pts = outline(bx, by, ang, length, hw)
    tf = timed(bx, by, ang, length, hw, t0, span)
    if shadow:
        soft_shadow(cv, pts, tf, shadow[0], shadow[1])
    flora.lamina(cv, bx, by, ang, length, hw, t=tf, **kw)
    return tf


def multi_lamina(cv, parts, tf, gloss, sss, shift=1.0, soft=1.2):
    """Several flat parts (bx, by, ang, length, hw, z_fn, col_fn, thin) composited in order in ONE
    paint: one organ (e.g. a floret's sepals), shaded together as one height field."""
    boxes = []
    for bx, by, ang, length, hw, *_ in parts:
        o = outline(bx, by, ang, length, hw, 16)
        boxes.append((min(p[0] for p in o), min(p[1] for p in o), max(p[0] for p in o), max(p[1] for p in o)))
    x0 = max(0, int(min(b[0] for b in boxes)) - 3)
    y0 = max(0, int(min(b[1] for b in boxes)) - 3)
    x1 = min(cv.w, int(max(b[2] for b in boxes)) + 4)
    y1 = min(cv.h, int(max(b[3] for b in boxes)) + 4)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    mask = np.zeros(X.shape, np.float32)
    z = np.zeros(X.shape, np.float32)
    alb = np.zeros(X.shape + (3,), np.float32)
    thin = np.zeros(X.shape, np.float32)
    for bx, by, ang, length, hw, z_fn, col_fn, thin_fn in parts:
        ca, sa = math.cos(ang), math.sin(ang)
        dx, dy = X - bx, Y - by
        U = (dx * ca + dy * sa) / length
        S = -dx * sa + dy * ca
        Uc = np.clip(U, 0, 1)
        HW = np.maximum(np.nan_to_num(hw(Uc)), 1e-3)
        V = np.clip(S / HW, -1.05, 1.05)
        m = np.clip((HW - np.abs(S)) / soft + 0.5, 0, 1)
        m *= np.clip(U * length / soft + 0.5, 0, 1) * np.clip((1 - U) * length / soft + 0.5, 0, 1)
        if m.max() <= 0:
            continue
        mm = m[..., None]
        z = z * (1 - m) + z_fn(Uc, V, S) * m
        alb = alb * (1 - mm) + np.clip(col_fn(Uc, V, S), 0, 1) * mm
        thin = thin * (1 - m) + thin_fn(Uc, V) * m
        mask = mask + m * (1 - mask)
    if mask.max() <= 0:
        return
    rgb, n = flora.shade_surface(z, alb, gloss, sss, thin)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, 0.98, alb, n, gloss), t=tf, shift=shift)


def wavelength_rgb(lam):
    """Visible wavelength (nm, array) to an approximate RGB (0 outside 380-700)."""
    lam = np.asarray(lam, np.float32)
    r = np.where(lam < 440, (440 - lam) / 60, np.where(lam < 510, 0, np.where(lam < 580, (lam - 510) / 70, 1)))
    g = np.where(lam < 440, 0, np.where(lam < 490, (lam - 440) / 50, np.where(lam < 580, 1, np.where(lam < 645, (645 - lam) / 65, 0))))
    b = np.where(lam < 490, 1, np.where(lam < 510, (510 - lam) / 20, 0))
    vis = np.clip((lam - 380) / 40, 0, 1) * np.clip((700 - lam) / 40, 0, 1)
    return np.clip(np.dstack([r, g, b]) * vis[..., None], 0, 1) if lam.ndim == 2 else np.clip(np.array([r, g, b]) * vis, 0, 1)


def margin_coords(U, V, length, hw):
    """Exact distance (px) to the petal outline and arclength (px) of the nearest outline point."""
    us = np.linspace(0, 1, 60)
    h = np.maximum(hw(us), 0)
    ox = np.concatenate([us, us[::-1]]) * length
    oy = np.concatenate([-h, h[::-1]])
    cum = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(ox), np.diff(oy)))])
    px = U * length
    py = V * np.maximum(hw(U), 1e-3)
    best = np.full(U.shape, np.inf, np.float32)
    arc = np.zeros(U.shape, np.float32)
    for i in range(len(ox) - 1):   # project onto each outline segment: continuous arclength
        ax, ay, bx_, by_ = ox[i], oy[i], ox[i + 1], oy[i + 1]
        sx, sy = bx_ - ax, by_ - ay
        ln2 = sx * sx + sy * sy
        if ln2 < 1e-9:
            continue
        t = np.clip(((px - ax) * sx + (py - ay) * sy) / ln2, 0, 1)
        d2 = (px - ax - t * sx) ** 2 + (py - ay - t * sy) ** 2
        closer = d2 < best
        best = np.where(closer, d2, best)
        arc = np.where(closer, cum[i] + t * math.sqrt(ln2), arc)
    return np.sqrt(best), arc


def ruffle(d, s, eps0, ell, ph):
    """Liang & Mahadevan edge-growth buckling: out-of-plane height (px) of the margin, from the
    distance d to the margin and the arclength s along it."""
    z = 0.0
    for lam_f, e_f, l_f, p in ((2.6, 1.0, 1.0, ph[0]), (0.95, 0.5, 0.4, ph[1])):
        lam = lam_f * ell
        eps = eps0 * e_f * np.exp(-d / (l_f * ell))
        z = z + lam * np.sqrt(eps) / math.pi * np.sin(2 * math.pi * s / lam + p)
    return z * np.clip(1 - d / (2.5 * ell), 0, 1) ** 2   # gone before the medial line, where s jumps


def petal_hw(width, wob, base=0.13, broad=0.7, scallop=0.0, waves=9.0):
    """Obovate petal half-width: a narrow claw widening to a broad rounded blade; the buckled
    margin, seen from above, scallops the outline (scallop = depth, waves along the margin)."""
    def hw(u):
        u = np.clip(u, 0, 1)
        rise = np.sin(0.5 * math.pi * np.clip(u / broad, 0, 1)) ** 0.8
        tip = np.sqrt(np.clip(1 - (np.clip(u - broad, 0, None) / (1 - broad)) ** 2, 0, 1))
        sc = 1 - scallop * (0.5 + 0.5 * np.sin(u * waves * 2 * math.pi + wob)) * np.clip((u - 0.35) / 0.3, 0, 1)
        return width * (base + (1 - base) * rise) * tip * sc
    return hw


def petal(cv, rng, bx, by, ang, length, width, t0, span, pal, eps0, ell, eye=0.22, rays=None,
          irid=0.0, cup=0.1, shadow=None):
    """One translucent petal growing from its base. pal: petal, edge, vein, eye colours.
    rays = (count, reach) for crimson rays running out from the eye (rose of Sharon)."""
    ph = rng.uniform(0, 2 * math.pi, 2)
    lam1 = 2.6 * ell
    hw = petal_hw(width, ph[0], scallop=min(0.12, 1.6 * math.sqrt(eps0) * lam1 / (math.pi * width)),
                  waves=0.6 * length / lam1)
    eye_jit = rng.uniform(0, 6.3)
    tilt = rng.normal(0, 0.18)
    mott = rng.uniform(0, 6.3, 3)

    memo = {}

    def z(U, V, S):
        key = (U.shape, float(U.flat[0]), float(S.flat[-1]))
        if key not in memo:   # the iridescent overlay shares this surface
            bowl = cup * length * U ** 1.6 + 0.07 * width * V ** 2 + tilt * S
            groove = -0.015 * length * np.exp(-(V / 0.07) ** 2) * U
            if min(U.shape) > 12:   # smooth fields: solve at 1/3 resolution, interpolate
                d3, a3 = margin_coords(U[::3, ::3], V[::3, ::3], length, hw)
                size = (U.shape[1], U.shape[0])
                d = np.asarray(Image.fromarray(d3.astype(np.float32), "F").resize(size, Image.BILINEAR))
                arc = np.asarray(Image.fromarray(a3.astype(np.float32), "F").resize(size, Image.BILINEAR))
            else:
                d, arc = margin_coords(U, V, length, hw)
            memo.clear()
            memo[key] = bowl + groove + ruffle(d, arc, eps0, ell, ph)
        return memo[key]

    def col(U, V, S):
        c = mix(pal["petal"] * 0.78, pal["edge"], np.clip(U ** 1.4 * 0.8 + 0.15 * np.abs(V), 0, 1))
        m = 0.5 + 0.25 * np.sin(U * 7 + V * 3 + mott[0]) * np.sin(V * 5 - U * 4 + mott[1])
        c = c * (0.93 + 0.14 * m)[..., None]
        wav = 0.03 * np.sin(U * 11 + mott[2])            # veins wander a little
        vn = flora.veins(U, V + wav, 34, 5, 0.92) * np.clip((U - 0.05) / 0.2, 0, 1) * (0.6 + 0.4 * m)
        fine = flora.veins(U, V - wav, 68, 6, 0.92) * np.clip((U - 0.45) / 0.3, 0, 1)
        c = mix(c, pal["vein"], np.clip(0.09 * vn + 0.05 * fine, 0, 1))
        edge = eye * (1 + 0.1 * np.sin(V * 7 + eye_jit) + 0.08 * (m - 0.5))
        e = np.clip((edge - U) / (0.35 * eye), 0, 1) ** 0.7                  # a soft, feathered eye
        streak = flora.veins(U, V + wav, 26, 14, 0.92) * np.clip((1.7 * eye - U) / (0.8 * eye), 0, 1)
        e = np.clip(e + 0.75 * streak * (U > 0.5 * eye), 0, 1)              # thin dark streaks beyond it
        if rays:
            n, reach = rays
            ray = flora.veins(U, V, n, 26, 0.95) * np.clip((reach - U) / (0.4 * reach), 0, 1) * (U > 0.6 * eye)
            e = np.clip(e + 0.9 * ray, 0, 1)
        deep = mix(pal["eye"], pal["eye"] * 0.6, np.clip(1 - U / max(eye, 1e-3), 0, 1))
        c = mix(c, deep, e)
        # saturation: deeper toward the eye, paler (toward white-pink) at the margin
        lum = c.mean(axis=-1, keepdims=True)
        sat = np.clip(1.15 - 0.5 * np.clip((U - eye) / (1 - eye), 0, 1) ** 1.4, 0.6, 1.2)[..., None]
        c = np.clip(lum + (c - lum) * sat, 0, 1)
        return mix(c, np.clip(c * 0.6 + 0.4, 0, 1), np.clip((U - 0.75) / 0.25, 0, 1) ** 2 * 0.35)

    thin = lambda U, V: 0.45 + 0.55 * np.clip(U, 0, 1) ** 1.3
    alpha = lambda U, V, S: 1.0 - 0.16 * np.clip((U - 0.45) / 0.55, 0, 1) ** 1.5   # thin margins let overlaps show
    tf = organ(cv, bx, by, ang, length, hw, t0, span, shadow=shadow, z_fn=z, col_fn=col, alpha_fn=alpha,
                            gloss=0.1, sss=0.6, thin_fn=thin)
    if irid > 0:   # Vignolini et al.: a diffraction grating over the pigmented base
        a = np.array([-math.sin(ang), math.cos(ang), 0.0])      # across the striations
        lam = 820.0 * abs(float(art.L @ a))                      # first order, seen from above
        sheen = wavelength_rgb(lam) * irid * (0.4 + 0.6 * max(0.0, float(art.L[2])))
        if sheen.max() > 0.02:
            flora.lamina(cv, bx, by, ang, length, hw, z, lambda U, V, S: np.broadcast_to(sheen, U.shape + (3,)),
                         t=tf, gloss=0.5, sss=0.0, opacity=1.0, shift=0.0,
                         alpha_fn=lambda U, V, S: np.clip((eye * 1.15 - U) / 0.08, 0, 1) * np.clip(U / 0.06, 0, 1)
                         * 0.16 * flora.veins(U, V, 90, 2, 0.92))   # faint, along the striations
    return tf


def column(cv, rng, cx, cy, ang, length, rad, t0, span, tube, pollen, stigma, n_anthers=34, shadow=True):
    """Staminal column: a tube with anthers on its upper part and five stigma pads at the tip."""
    hwf = lambda u: rad * (1 - 0.35 * np.clip(u, 0, 1))

    def z(U, V, S):
        return rad * (1 - 0.35 * U) * np.sqrt(np.clip(1 - V * V, 0, 1)) + 0.1 * length * U

    tf = timed(cx, cy, ang, length, lambda u: 3 * rad + 0 * u, t0, span)   # the column extends from the eye
    if shadow:
        soft_shadow(cv, outline(cx, cy, ang, length, hwf, 12), tf, 0.16 * length, 0.45)
    flora.lamina(cv, cx, cy, ang, length, hwf, z, lambda U, V, S: mix(tube * 0.85, tube * 1.15, U),
                 t=tf, gloss=0.3, sss=0.35, thin_fn=lambda U, V: 0.3 + 0.0 * U)
    ca, sa = math.cos(ang), math.sin(ang)
    for _ in range(n_anthers):   # pollen-laden anthers on short filaments around the upper column
        u = rng.uniform(0.5, 0.93)
        off = rng.normal(0, 1.3) * rad
        ax, ay = cx + ca * u * length - sa * off, cy + sa * u * length + ca * off
        ra = rad * rng.uniform(0.45, 0.7)
        aa = rng.uniform(0, 2 * math.pi)
        flora.lamina(cv, ax - math.cos(aa) * ra, ay - math.sin(aa) * ra, aa, 2 * ra,
                     lambda u_: ra * 0.8 * np.sqrt(np.clip(1 - (2 * np.clip(u_, 0, 1) - 1) ** 2, 0, 1)),
                     lambda U, V, S: ra * 0.7 * np.sqrt(np.clip(1 - (2 * U - 1) ** 2 - V * V * 0.6, 0, 1)),
                     lambda U, V, S: mix(pollen * 0.8, pollen * 1.1, np.clip(0.5 + 0.5 * V, 0, 1)),
                     t=tf, gloss=0.15, sss=0.2, shift=0.0)
    tx, ty = cx + ca * length, cy + sa * length
    for k in range(5):   # stigma pads on short style branches
        b = ang + (k - 2) * 0.45 + rng.normal(0, 0.08)
        bl = rad * rng.uniform(1.6, 2.4)
        px, py = tx + math.cos(b) * bl, ty + math.sin(b) * bl
        rp = rad * 0.75
        flora.lamina(cv, tx, ty, b, bl, lambda u_: rad * 0.18 + 0 * u_, lambda U, V, S: 0 * U,
                     lambda U, V, S: np.broadcast_to(stigma * 0.9, U.shape + (3,)), t=tf, gloss=0.1, sss=0.2)
        flora.lamina(cv, px - rp, py, 0.0, 2 * rp,
                     lambda u_: rp * np.sqrt(np.clip(1 - (2 * np.clip(u_, 0, 1) - 1) ** 2, 0, 1)),
                     lambda U, V, S: rp * 0.8 * np.sqrt(np.clip(1 - (2 * U - 1) ** 2 - V * V, 0, 1)),
                     lambda U, V, S: stigma * (0.85 + 0.3 * (np.sin(U * 40) * np.sin(V * 30) > 0.3))[..., None],
                     t=tf, gloss=0.05, sss=0.3)
    return tf


def leaf(cv, rng, x, y, ang, length, width, t0, span, green, lobes=0.0, serrate=1.0, gloss=0.35, teeth=16):
    """A leaf (curving pinnate veins, irregular toothed margin, optional pair of side lobes, an
    acuminate tip); never hue-shifted."""
    arch = rng.uniform(0.04, 0.14) * length
    keel = rng.uniform(0.08, 0.22) * width
    tint = rng.uniform(-0.1, 0.1)
    jit = rng.uniform(0.75, 1.25, 64)
    ph = rng.uniform(0, 6.3, 2)

    def smooth(u):
        u = np.clip(u, 0, 1)
        base = width * np.sin(math.pi * u ** 0.7) ** 0.9 * (1 - 0.55 * u ** 3)        # drawn-out tip
        return base + lobes * width * 0.5 * np.exp(-((u - 0.4) / 0.09) ** 2)

    def prof(u):
        u = np.clip(u, 0, 1)
        k = np.clip((u * teeth).astype(int), 0, 63)
        saw = 1 + serrate * 0.075 * ((u * teeth) % 1.0) ** 1.5 * jit[k] * (u > 0.1) * (u < 0.96)
        return smooth(u) * saw

    pale = mix(green, hexc("d8e8a0"), 0.35)

    vmemo = {}

    def vs(U, S):   # across-coordinate from the untoothed blade: the teeth do not step the veins
        key = (U.shape, float(U.flat[0]), float(S.flat[0]))
        if key not in vmemo:
            vmemo.clear()
            vmemo[key] = np.clip(S / np.maximum(smooth(U), 1e-3), -1.1, 1.1)
        return vmemo[key]

    def z(U, V, S):
        V = vs(U, S)
        return arch * np.sin(math.pi * U) + keel * np.abs(V) ** 1.2 + 0.015 * length * np.sin(U * 9 + ph[0]) * V ** 2

    def col(U, V, S):
        V = vs(U, S)
        av = np.abs(V)
        sec = np.abs(np.cos(math.pi * (U * 7 - av * 1.1 - 0.5 * av ** 2) + ph[1])) ** 40 * (av < 0.85) * (1 - av)
        tert = np.abs(np.cos(math.pi * (U * 23 + av * 3.0))) ** 30 * np.abs(np.cos(math.pi * (av * 11 - U * 5))) ** 30
        mid = np.exp(-(V / 0.045) ** 2)
        c = mix(green * (1 + tint), green * 1.22, 0.3 * (1 - av))
        c = mix(c, pale, np.clip(0.4 * mid + 0.09 * sec + 0.05 * tert, 0, 1))
        return c * (0.86 + 0.22 * U[..., None] ** 0.5)

    return organ(cv, x, y, ang, length, prof, t0, span, shadow=(6 * SS, 0.4), z_fn=z, col_fn=col,
                              gloss=gloss, sss=0.25, thin_fn=lambda U, V: 0.2 + 0.4 * np.abs(V) ** 3, shift=0.0)


def bud(cv, rng, x, y, ang, length, width, t0, span, petal_col, green):
    """A furled bud: green calyx with epicalyx bracts, the petal colour showing at the tip."""
    hwf = lambda u: width * np.clip(np.sin(math.pi * np.clip(u, 0, 1) ** 0.8), 0, 1) ** 0.75
    ph = rng.uniform(0, 6.3)

    def z(U, V, S):
        return width * np.clip(np.sin(math.pi * U), 0, 1) ** 0.7 * np.sqrt(np.clip(1 - V * V, 0, 1))

    def col(U, V, S):
        twist = np.abs(np.sin(5 * (V * 1.2 + U * 2.0) + ph)) ** 6          # furled petal seams
        c = mix(green * 0.9, green * 1.2, np.clip(0.5 + 0.5 * V, 0, 1))
        sep = np.abs(np.cos(math.pi * V * 2.5 + ph)) ** 10                  # calyx lobes
        c = mix(c, green * 0.6, 0.35 * sep)
        tip = np.clip((U - 0.62) / 0.15, 0, 1)
        return mix(c, mix(petal_col, petal_col * 0.7, twist), tip)

    tf = organ(cv, x, y, ang, length, hwf, t0, span, shadow=(5 * SS, 0.35), z_fn=z, col_fn=col,
                            gloss=0.2, sss=0.3, shift=0.4)
    for k in range(7):   # epicalyx: narrow bracts below the calyx
        b = ang + math.pi + (k - 3) * 0.32 + rng.normal(0, 0.05)
        bl = length * rng.uniform(0.25, 0.4)
        flora.lamina(cv, x, y, b, bl, lambda u_: width * 0.09 * (1 - np.clip(u_, 0, 1)) + 0.5,
                     lambda U, V, S: 0 * U, lambda U, V, S: np.broadcast_to(green * 0.85, U.shape + (3,)),
                     t=tf, gloss=0.2, sss=0.2, shift=0.0)
    return tf


def stem(cv, pts, w0, w1, t0, span, young, old):
    """A woody stem along the polyline pts, growing from pts[0]: one organ with one time function
    (time by arclength of the nearest stem point). Returns (time fn, cumulative arclength)."""
    p = np.asarray(pts, np.float64)
    seg = np.hypot(*np.diff(p, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    tot = cum[-1]
    pk = p[::3]
    ck = cum[::3]

    def tf(X, Y):
        d2 = (X[..., None] - pk[:, 0]) ** 2 + (Y[..., None] - pk[:, 1]) ** 2
        return (t0 + span * ck[np.argmin(d2, axis=-1)] / tot).astype(np.float32)

    for i in range(len(p) - 1):
        u0 = cum[i] / tot
        w = w0 + (w1 - w0) * u0
        a = math.atan2(p[i + 1, 1] - p[i, 1], p[i + 1, 0] - p[i, 0])
        ln = seg[i] + w * 0.6
        c = mix(old, young, u0 ** 1.5)
        flora.lamina(cv, p[i, 0], p[i, 1], a, ln, lambda u, w=w: w + 0 * u,
                     lambda U, V, S, w=w: w * np.sqrt(np.clip(1 - V * V, 0, 1)),
                     lambda U, V, S, c=c: c * (0.9 + 0.12 * np.sin(S * 0.9 + U * 7))[..., None],
                     t=tf, gloss=0.15, sss=0.1, soft=1.5, shift=0.0)
    return tf, cum
