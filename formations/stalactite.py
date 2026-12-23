"""Stalactite look-dev: a cave ceiling hung with wet calcite stalactites and soda straws.

Growth: Short, Baygents, Beck, Stone, Toomey & Goldstein (2005), PRL 94, 018501, "Stalactite
growth as a free-boundary problem: a geometric law and its Platonic ideal". A thin film of
calcite-rich water flows down the surface; its thickness goes as (Q / (r sin(theta)))^(1/3) for
a surface of radius r whose tangent makes angle theta with the horizontal, and deposition is
proportional to the film's thickness, so each point of the surface moves out along its normal at
v_n = k (r sin(theta))^(-1/3). The tip, fed by the hanging drop, advances as a soda straw of the
drop's radius. Started from a straw, every stalactite thickens toward the paper's universal
(Platonic) carrot profile; straws that never get the flow to thicken stay straws. Reveal time =
when the growing surface first reached a pixel. Light from art.L (new every render), wet and glossy.
"""

import math

import numpy as np

import art
from art import SS, Canvas, hexc, mix, noise

TURNS = [0, -15, 18]   # cream-brown calcite -> honey-gold (humic) -> rose-red (iron/manganese stained)
LAST_GBUFFER = None

DZ = 2.0                # profile resolution (canvas px)
STEPS = 160


def smooth(r, n):
    """Box-smooth a profile, padding with its end values (no dip at the root)."""
    pad = np.pad(r, n // 2, mode="edge")
    return np.convolve(pad, np.ones(n) / n, mode="valid")


def grow_profile(rng, length, r0, k, v_tip, zf=0.0, feed=6.0, vary=0.0, mono=True):
    """Evolve one axisymmetric profile r(z) (z from the root) under the geometric law.
    Near the root the film is fed from the ceiling (floor) sheet as well as from above, so it is
    thicker than r sin(theta) alone gives: the film thickness there sees an effective
    sin(theta) * (z + 0.25 zf) / (z + 0.25 zf + feed zf), and the root flares out concavely
    over about zf. vary > 0: the drip rate wanders over time (wet and dry spells), scaling the
    deposition and the apex (splash) radius - a stalagmite's stacked candle bulges. Returns the snapshot radii (STEPS+1, nz) on the fixed z grid, 0 beyond the tip."""
    nz = int(length / DZ) + 2
    z = np.arange(nz) * DZ
    r = np.zeros(nz)
    tip = 4 * r0
    r[z <= tip] = r0
    snaps = [r.copy()]
    dt = 1.0 / STEPS
    walk = np.cumsum(rng.normal(0, 1, STEPS + 8))
    walk = np.convolve(walk - walk.mean(), np.ones(8) / 8, mode="valid")[:STEPS]
    drip = 1 + vary * walk / (np.abs(walk).max() + 1e-6)
    for step in range(STEPS):
        on = z <= tip
        rs = smooth(r, 5)                                   # the film sees a smooth surface
        rp = np.gradient(rs, DZ)
        sec = np.minimum(np.sqrt(1 + rp * rp), 3.0)         # 1 / sin(theta), capped where the drop meets the body
        sec_f = sec * (1 + feed * zf / (z + 0.25 * zf)) if zf > 0 else sec   # the sheet's feed
        vn = k * drip[step] * (np.maximum(r, r0) / sec_f) ** (-1.0 / 3.0)
        r = np.where(on, r + vn * sec * dt, r)
        if mono:
            r = np.where(on, np.minimum.accumulate(np.where(on, r, np.inf)), r)   # narrows downward
        new_tip = min(length, tip + v_tip * dt)
        r = np.where((z > tip) & (z <= new_tip), r0 * drip[step], r)   # the drop extends the straw
        tip = new_tip
        snaps.append(r.copy())
    return np.asarray(snaps, np.float32), z


def cave(cv, rng):
    """The cave: a wet flowstone roof across the top (curtain draperies with scalloped hems,
    bacon-banded, glossy), the dark back wall, and a flowstone ledge at the pool's edge.
    Returns roof edge y(x), the pool line y, the ledge top y(x) (canvas px)."""
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    xs = np.arange(w, dtype=np.float32)
    # the roof's hem: broad swells plus the scalloped lower edges of the drapery curtains
    p_fold = rng.uniform(26, 42) * SS
    warp = noise(rng, w, h, 70 * SS)
    hem = h * rng.uniform(0.13, 0.19) + 22 * SS * np.sin(xs / (rng.uniform(160, 260) * SS) + rng.uniform(0, 6)) \
        + 12 * SS * np.sin(xs / (rng.uniform(60, 100) * SS) + rng.uniform(0, 6))
    scal = np.abs(np.sin((xs + 30 * SS * warp[0]) / p_fold * math.pi)) ** 0.6
    edge_x = hem + 14 * SS * scal
    edge = edge_x[None, :]
    up = edge - Y                                      # distance above the hem
    roof = np.clip(up / (2.5 * SS), 0, 1)
    # height field: curtain folds (strongest near the hem), flow ripples, rough rock above
    folds = np.sin((X + 40 * SS * warp) / p_fold * 2 * math.pi) * np.exp(-np.maximum(up, 0) / (90 * SS))
    rip = np.sin(up / (rng.uniform(5, 8) * SS) + 6 * warp) * 0.25
    rough = noise(rng, w, h, 18 * SS, 4)
    bulge = np.sqrt(np.clip(up / (55 * SS), 0, 1))     # the roof curves down into the hem
    hgt = 9 * SS * (0.8 * folds + 0.15 * rip + 0.6 * (rough - 0.5)) + 20 * SS * bulge
    gy, gx = np.gradient(hgt)
    nrm = np.dstack([-gx * 0.9, -gy * 0.9 + 0.25 * (1 - bulge), np.ones_like(Y)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ art.L, 0, 1)
    hv = art.half_vector()
    spec = np.clip(nrm @ hv, 0, 1)
    wet = np.clip(0.55 + 0.45 * folds, 0, 1)           # the film collects in the fold ridges
    sp = (spec ** 70 * 0.7 + spec ** 10 * 0.06) * wet
    # bacon banding: iron-stained layers following the curtains' growth contours
    band = 0.5 + 0.5 * np.sin(up / (rng.uniform(3.5, 6) * SS) + 4 * warp + 2 * folds)
    stain = noise(rng, w, h, 120 * SS)
    ralb = mix(hexc("6b4a30"), hexc("d8c2a0"), np.clip(0.3 + 0.35 * band * (0.4 + 0.6 * stain) + 0.3 * (rough - 0.5) + 0.2 * folds, 0, 1))
    ralb = ralb * (0.55 + 0.45 * np.exp(-np.maximum(up, 0) / (120 * SS)))[..., None]   # deeper roof darker
    lit_roof = ralb * (0.12 + 0.9 * lam)[..., None] + sp[..., None]
    # back wall: deep, faintly lit on the light's side
    lxy = max(1e-3, math.hypot(art.L[0], art.L[1]))
    glow = np.clip(0.5 + 0.5 * ((X / w - 0.5) * art.L[0] + (Y / h - 0.5) * art.L[1]) / lxy, 0, 1)
    wall = noise(rng, w, h, 200 * SS)
    walbedo = mix(hexc("070504"), hexc("3a2a1c"), np.clip(0.2 + 0.7 * wall, 0, 1))
    wall_lit = walbedo * (0.25 + 0.6 * glow)[..., None]
    # the ledge: a flowstone shelf the stalagmites stand on, its lip at the pool
    y_pool = h * rng.uniform(0.76, 0.82)
    ledge_x = y_pool - (6 + 22 * noise(rng, w, 1, 60 * SS)[0]) * SS
    lt = ledge_x[None, :]
    ledge = np.clip((Y - lt) / (1.5 * SS), 0, 1) * (Y < y_pool + 2 * SS)
    ln = np.dstack([0.3 * (rough - 0.5), -np.clip(1 - (Y - lt) / (10 * SS), 0, 1) * 0.9, np.ones_like(Y)])
    ln /= np.linalg.norm(ln, axis=2, keepdims=True)
    llam = np.clip(ln @ art.L, 0, 1)
    lsp = np.clip(ln @ hv, 0, 1) ** 60 * 0.8
    lalb = mix(hexc("4a3220"), hexc("b89c7a"), np.clip(0.4 + 0.6 * (rough - 0.5) + 0.25 * (stain - 0.5), 0, 1))
    ledge_lit = lalb * (0.12 + 0.8 * llam)[..., None] + lsp[..., None]
    rgb = mix(mix(wall_lit, lit_roof, roof), ledge_lit, ledge)
    cv.rgb[:] = np.clip(rgb, 0, 1)
    cv.a[:] = 1.0
    cv.alb[:] = mix(mix(walbedo, ralb, roof), lalb, ledge)
    flat = np.zeros_like(nrm)
    flat[..., 2] = 1.0
    cv.nrm[:] = np.where(roof[..., None] > 0.5, nrm, np.where(ledge[..., None] > 0.5, ln, flat))
    cv.gl[:] = 0.65 * roof + 0.6 * ledge
    cv.m[:] = 0.0
    cv.t[:] = 0.0
    return edge_x, y_pool, ledge_x


def round_tip(snaps, frac=1.0):
    """Stalagmite apex: the drip splash keeps it a dome of about its own radius."""
    out = snaps.copy()
    for j in range(len(out)):
        on = np.nonzero(out[j] > 0)[0]
        if len(on) < 3:
            continue
        tip = on[-1]
        rt = out[j, tip]
        n = max(2, int(frac * rt / DZ))
        for i in range(max(0, tip - n + 1), tip + 1):
            s_ = (i - (tip - n)) / n
            out[j, i] *= math.sqrt(max(0.0, 1 - s_ * s_))
    return out


def pool(cv, y_pool, rng):
    """Still water below the ledge: everything above the waterline mirrored, darkened and tinted,
    broken by slow ripples; it shows when what it mirrors shows."""
    w, h = cv.w, cv.h
    yp = int(y_pool)
    n = h - yp
    if n <= 0:
        return
    rows = np.arange(n)
    src_y = np.clip(yp - 1 - rows, 0, h - 1)
    wob = noise(rng, w, n, 40 * SS, 3)
    xs = np.arange(w)
    amp = (1.0 + 6.0 * rows / max(1, n)) * SS
    dx = ((wob - 0.5) * 2 * amp[:, None]).astype(np.int64)
    sx = np.clip(xs[None, :] + dx, 0, w - 1)
    sy = np.broadcast_to(src_y[:, None], sx.shape)
    fres = (0.32 + 0.4 * np.exp(-rows / (0.35 * max(1, n))))[:, None]    # the far water mirrors more
    tint = hexc("0d1a1c")
    def refl(a):
        return a[sy, sx]
    for name in ("rgb",):
        v = refl(cv.rgb)
        cv.rgb[yp:] = v * fres[..., None] + tint * (1 - fres[..., None]) * 0.5
    for k in range(len(cv.u_rgb)):
        cv.u_rgb[k][yp:] = refl(cv.u_rgb[k]) * fres[..., None] + tint * (1 - fres[..., None]) * 0.5
        cv.tu[k][yp:] = refl(cv.tu[k])
    cv.b_rgb[yp:] = refl(cv.b_rgb) * fres[..., None] + tint * (1 - fres[..., None]) * 0.5
    cv.b_t[yp:] = refl(cv.b_t)
    for nm in ("a", "t", "m", "tc", "cid"):
        getattr(cv, nm)[yp:] = refl(getattr(cv, nm))
    wn = np.dstack([(wob - 0.5) * 0.15, -0.1 + (wob - 0.5) * 0.15, np.ones_like(wob)])
    wn /= np.linalg.norm(wn, axis=2, keepdims=True)
    cv.nrm[yp:] = wn
    cv.alb[yp:] = tint * np.ones((n, w, 1), np.float32)
    cv.gl[yp:] = 0.95


def paint_hanging(cv, rng, xa, y0, snaps, z, t_start, t_span, depth, straw, up=False):
    """Paint one stalactite (or straw) hanging at x = xa from roof height y0; up=True paints a
    stalagmite standing at y0 instead."""
    final = snaps[-1]
    rmax = float(final.max())
    nz = int(np.count_nonzero(final > 0))
    if nz < 3:
        return
    length = z[nz - 1]
    x0, x1 = max(0, int(xa - rmax - 4)), min(cv.w, int(xa + rmax + 5))
    if up:
        ya, yb = max(0, int(y0 - length - 3 * DZ - 4)), min(cv.h, int(y0 + 2))
    else:
        ya, yb = max(0, int(y0 - 2)), min(cv.h, int(y0 + length + 3 * DZ + 4))
    if x1 <= x0 or yb <= ya:
        return
    X, Y = cv.grid(x0, ya, x1, yb)
    zz = (y0 - Y) if up else (Y - y0)
    sgn = -1.0 if up else 1.0
    iz = np.clip((zz / DZ).astype(np.int64), 0, len(z) - 1)
    R = final[iz]
    dx = X - xa
    inside = (zz >= 0) & (np.abs(dx) < R)
    mask = np.clip((R - np.abs(dx)) / 1.2, 0, 1) * (zz >= 0)
    # reveal: the first snapshot whose surface reached the pixel
    tm = np.full(X.shape, np.inf, np.float32)
    J = len(snaps)
    for row in range(X.shape[0]):
        k = iz[row, 0]
        if zz[row, 0] < 0:
            continue
        col = snaps[:, k]
        j = np.searchsorted(col, np.abs(dx[row]), side="right")
        ok = j < J
        tm[row, ok] = t_start + t_span * j[ok] / (J - 1)
    # shading: a surface of revolution r(z), seen side on
    rp = np.gradient(smooth(final, 9), DZ)[iz]
    if not straw:   # the film's ripples leave fine crenulations round the surface
        rp = rp + 0.07 * np.sin(zz / (rng.uniform(5, 9) * SS) + 2 * np.sin(zz / (23 * SS)))
    u = np.clip(dx / np.maximum(R, 1e-3), -1, 1)
    cz = np.sqrt(np.clip(1 - u * u, 0, 1))
    nrm = np.dstack([u, -sgn * rp * np.ones_like(u), cz])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=2, keepdims=True), 1e-6)
    lam = np.clip(nrm @ art.L, 0, 1)
    hv = art.half_vector()
    sp = np.clip(nrm @ hv, 0, 1) ** 90 + 0.12 * np.clip(nrm @ hv, 0, 1) ** 8   # wet: sharp glint + sheen
    layers = 0.5 + 0.2 * np.sin(np.where(np.isfinite(tm), tm, 1.0) * rng.uniform(14, 22))   # broad growth layers
    raw = noise(rng, X.shape[1], X.shape[0], 3 * SS, 2)
    kk = int(18 * SS)                                     # drip streaks: the noise smeared down the surface
    cs = np.cumsum(np.vstack([np.zeros((1, raw.shape[1]), np.float32), raw]), axis=0)
    lo = np.clip(np.arange(raw.shape[0]) - kk // 2, 0, raw.shape[0])
    hi = np.clip(np.arange(raw.shape[0]) + kk // 2, 1, raw.shape[0])
    streak = (cs[hi] - cs[lo]) / (hi - lo)[:, None]
    streak = np.clip((streak - streak.mean()) * 4 + 0.5, 0, 1)
    if straw:
        alb = mix(hexc("cdb48e"), hexc("f1e4c8"), np.clip(0.5 + 0.4 * cz, 0, 1))
        alb = alb * (1 - 0.35 * np.exp(-(u / 0.25) ** 2))[..., None]           # the hollow shows through
        alpha = 0.88
    else:
        tipness = np.clip(zz / max(1.0, length) - 0.55, 0, 1) / 0.45      # tips are younger, paler, translucent
        alb = mix(hexc("6e4527"), hexc("ead8b8"), np.clip(0.25 + 0.12 * layers + 0.35 * streak + 0.45 * tipness, 0, 1))
        alpha = np.clip(1.0 - 0.15 * tipness, 0, 1)
    alb = np.clip(alb * (1 + rng.normal(0, 0.06) * np.array([1.0, 0.2, -0.6])), 0, 1)   # each its own trace of iron
    lit = alb * (0.12 + 0.95 * lam)[..., None] + (0.9 * sp)[..., None]
    lit = lit * depth + hexc("0a0705") * (1 - depth)
    tfun = lambda Xa, Ya, tm=tm: tm   # this stalactite's one time function
    cv.paint(x0, ya, x1, yb, mask * inside, lambda Xa, Ya: (np.clip(lit, 0, 1), alpha, alb, nrm, 0.8), t=tfun)
    if up:
        return
    # the drop at the tip, glinting
    tip_y = y0 + length + 0.6 * DZ
    rd = max(2.5 * SS, final[max(0, nz - 3)] * 1.25)
    dx0, dy0 = max(0, int(xa - rd - 2)), max(0, int(tip_y - rd - 2))
    dx1, dy1 = min(cv.w, int(xa + rd + 3)), min(cv.h, int(tip_y + rd + 3))
    if dx1 > dx0 and dy1 > dy0:
        DX, DY = cv.grid(dx0, dy0, dx1, dy1)
        qx, qy = (DX - xa) / rd, (DY - tip_y) / rd
        rr = qx * qx + qy * qy
        dm = np.clip((1 - rr) * rd / 1.5, 0, 1)
        dn = np.dstack([qx, qy, np.sqrt(np.clip(1 - rr, 0, 1))])
        dlam = np.clip(dn @ art.L, 0, 1)
        dsp = np.clip(dn @ art.half_vector(), 0, 1) ** 120
        water = hexc("9fb6c4")
        drop_lit = (water * (0.15 + 0.4 * dlam)[..., None] + 1.2 * dsp[..., None]) * depth
        t_drop = t_start + t_span
        cv.paint(dx0, dy0, dx1, dy1, dm, lambda Xa, Ya: (np.clip(drop_lit, 0, 1), 0.75, water, dn, 1.0),
                 t=lambda Xa, Ya, td=t_drop: np.full(Xa.shape, td, np.float32))


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    edge, y_pool, ledge = cave(cv, rng)
    cv.base()
    w, h = cv.w, cv.h
    roof_y = lambda x: float(edge[int(np.clip(x, 0, w - 1))]) - 6 * SS
    room = y_pool - float(np.mean(edge))
    items = []
    # stalagmites first (they stand behind the hanging ones' tips): squat, domed, flared feet
    for depth, count, hmin, hmax in ((0.55, int(rng.integers(6, 10)), 0.12, 0.35), (0.85, int(rng.integers(3, 6)), 0.2, 0.55)):
        for _ in range(count):
            items.append((depth, "up", rng.uniform(0, w), rng.uniform(hmin, hmax) * room, rng.uniform(5, 10) * SS * depth))
    # hanging: back row smaller and dimmer, front row big carrots, straws among them
    for depth, count, lmin, lmax, rmin in ((0.45, int(rng.integers(14, 20)), 0.2, 0.5, 2.2),
                                           (0.72, int(rng.integers(8, 12)), 0.3, 0.65, 3.0),
                                           (1.0, int(rng.integers(5, 8)), 0.4, 0.8, 3.6)):
        for _ in range(count):
            items.append((depth, "down", rng.uniform(0, w), rng.uniform(lmin, lmax) * room, rmin * SS))
    for _ in range(int(rng.integers(14, 24))):
        items.append((rng.uniform(0.55, 1.0), "straw", rng.uniform(0, w), rng.uniform(0.06, 0.3) * room, 2.0 * SS))
    order = sorted(items, key=lambda it: (it[1] != "up", it[0]))
    for depth, kind, xa, length, r0 in order:
        start = rng.uniform(0.02, 0.25)
        span = rng.uniform(0.6, 0.98 - start)
        if kind == "up":
            # stalagmite: the same film law, fed by the drip at the apex; the floor sheet flares the foot
            k = 0.75 * (rng.uniform(0.12, 0.2) * length) ** (4.0 / 3.0)
            snaps, z = grow_profile(rng, length, r0, k, length, zf=rng.uniform(0.08, 0.14) * length, feed=8.0,
                                   vary=rng.uniform(0.25, 0.45), mono=False)
            snaps = round_tip(snaps, 1.2)
            ybase = float(ledge[int(np.clip(xa, 0, w - 1))]) + 6 * SS
            paint_hanging(cv, rng, xa, ybase, snaps, z, start, span, depth, False, up=True)
            continue
        straw = kind == "straw"
        # r^(4/3) = (4/3) k t: k sets the final girth (about 0.06 of the length at the root)
        k = 0.0 if straw else 0.75 * (rng.uniform(0.04, 0.07) * length) ** (4.0 / 3.0)
        zf = 0.0 if straw else rng.uniform(0.05, 0.1) * length
        snaps, z = grow_profile(rng, length, r0, k, length, zf=zf, feed=rng.uniform(5, 9))
        paint_hanging(cv, rng, xa, roof_y(xa), snaps, z, start, span, depth, straw)
    pool(cv, y_pool, rng)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.3, 0.7)
    return cv.finish()
