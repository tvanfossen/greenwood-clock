"""Stromatolite look-dev: the classic polished cross-section: columns of stacked convex-up
laminae (light carbonate, thin dark organic layers), branching and widening upward, separated by
darker grainy sediment that fills the troughs, set in a dark matrix.

Growth model: Grotzinger & Rothman (1996, Nature 383, 423). The mat surface grows by
precipitation along its normal (Huygens: each step the surface advances a distance v along its
normal, a dilation, which bulges tops into domes and lets columns widen), with diffusive
smoothing and correlated noise (which raises bumps that become branches); sediment fallout
settles vertically at rate r into the troughs. Where the fallout surface stands above the mat,
the trough is sediment; columns win while v > r. A pixel's reveal time is when the growing
surface passed it. Per render: nuclei (count, places), v, r, nu, noise, lamina rhythm, light."""

import numpy as np

from art import SS, Canvas, L, hexc, mix, noise

TURNS = [0, -12, 18]   # tan carbonate -> honey dolomite -> iron-stained red (Mary Ellen jasper stromatolite)
LAST_GBUFFER = None
UNIT = SS   # one lattice cell of the surface model, in canvas pixels
NONE = -1e9


def dilate(hc, v, vh):
    """Advance the mat surface along its normal (Huygens): an elliptical front, v upward and vh
    sideways (cells per step), so tops outgrow flanks and each lamina drapes the column."""
    out = hc + v
    for dx in range(1, int(np.floor(vh)) + 1):
        rise = v * np.sqrt(max(1.0 - (dx / vh) ** 2, 0.0))
        out = np.maximum(out, np.roll(hc, dx) + rise)
        out = np.maximum(out, np.roll(hc, -dx) + rise)
    return out


def margin_distance(alive):
    """Per cell, how far (cells) it is from the nearest cell that is not mat."""
    n = len(alive)
    i = np.arange(n)
    dead_left = np.maximum.accumulate(np.where(~alive, i, -n))
    dead_right = np.minimum.accumulate(np.where(~alive, i, 2 * n)[::-1])[::-1]
    return np.minimum(i - dead_left, dead_right - i).astype(np.float32)


def grow(rng, n, top):
    """Run the model; returns mat and sediment heights per step (cells)."""
    v = rng.uniform(4.5, 6.0)                 # precipitation along the normal, per step
    vh = rng.uniform(1.05, 1.25)              # its sideways reach
    spread = int(rng.integers(3, 5))          # flanks advance sideways only every few steps
    dome = rng.uniform(10, 18)                # margin zone (cells) where growth tapers: domed tops
    r = v * rng.uniform(0.62, 0.74)           # sediment fallout
    nu = rng.uniform(0.12, 0.28)
    amp = v * rng.uniform(0.10, 0.18)
    floor = 6.0
    mat = np.full(n, NONE, np.float32)
    k = int(rng.integers(6, 10))
    for c in np.sort(rng.choice(np.arange(30, n - 30, 20), k, replace=False)):   # discrete nuclei on a flat base
        wdt = int(rng.integers(14, 34))
        mat[max(0, c - wdt):c + wdt + 1] = floor + 3.0
    sed = np.full(n, floor, np.float32)
    kern = np.exp(-0.5 * (np.arange(-40, 41) / 12.0) ** 2)
    kern /= kern.sum()
    mats, seds = [mat.copy()], [sed.copy()]
    eta = np.zeros(n, np.float32)
    while mat.max() < top and len(mats) < 2000:   # stop when the tallest dome nears the top: every dome stays whole
        if len(mats) % 2 == 1:   # noise correlated over part of a column: it raises the branches
            eta = np.convolve(rng.normal(0, 1, n), kern, mode="same").astype(np.float32) * 3.5
        alive = mat > sed + 0.5                                               # buried flanks stop
        live = np.where(alive, mat, NONE)
        # precipitation tapers toward each column's margin, where fallout competes: convex tops
        rise = np.clip(margin_distance(alive) / dome, 0, 1)
        vt = v * (0.78 + 0.22 * rise ** 0.7)
        if len(mats) % spread == 0:
            grown = dilate(live, v, vh) - (v - vt)
        else:
            grown = np.where(alive, live + vt, NONE)
        ok = grown > NONE / 2
        for _ in range(2):                                                    # diffusive smoothing
            nb = (np.roll(grown, 1) > NONE / 2) & (np.roll(grown, -1) > NONE / 2) & ok
            lap = np.roll(grown, 1) - 2 * grown + np.roll(grown, -1)
            grown = np.where(nb, grown + nu * lap, grown)
        mat = np.where(ok, grown + amp * eta, NONE).astype(np.float32)
        sp = np.pad(sed, 1, mode="edge")
        sed = sed + r + 0.3 * (sp[2:] - 2 * sed + sp[:-2])
        mat = np.maximum(mat, mats[-1])
        mats.append(mat.copy())
        seds.append(sed.copy())
    return np.array(mats, np.float32), np.array(seds, np.float32)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    n = w // UNIT + 2
    mats, seds = grow(rng, n, rng.uniform(0.74, 0.82) * h / UNIT)
    steps = len(mats)
    xc = (np.arange(n) - 0.5) * UNIT
    xf = np.arange(w) + 0.5
    mf = np.array([np.interp(xf, xc, np.maximum(m, NONE / 1e6)) for m in mats], np.float32) * UNIT
    sf = np.array([np.interp(xf, xc, s) for s in seds], np.float32) * UNIT
    # the fallout settles in gently wavy beds (draped over the trough floor), not a ruled slab
    wv = np.array([noise(rng, w, 1, 110 * SS, 3)[0] - 0.5 for _ in range(4)], np.float32)
    fr = np.linspace(0, 3, len(sf), dtype=np.float32)
    i0 = np.minimum(fr.astype(np.int32), 2)
    fk = (fr - i0)[:, None]
    sf = sf + 18 * SS * (wv[i0] * (1 - fk) + wv[i0 + 1] * fk)   # each bed's own gentle undulation
    top = np.maximum(mf, sf)
    top = np.maximum.accumulate(top, axis=0)

    up = (h - Y).astype(np.float32)
    arrive = np.empty((h, w), np.float32)
    for i in range(w):                         # fractional step at which the surface passed
        k = np.clip(np.searchsorted(top[:, i], up[:, i]), 1, steps - 1)
        a, b = top[k - 1, i], top[k, i]
        arrive[:, i] = k - 1 + np.clip((up[:, i] - a) / np.maximum(b - a, 1e-3), 0, 1)
    ai = np.clip(arrive.astype(np.int32), 0, steps - 1)
    cols = np.broadcast_to(np.arange(w), (h, w))
    column = mf[ai, cols] >= sf[ai, cols] - 0.5 * UNIT
    below = up < 3.0 * UNIT                                              # the flat base
    above = up > top[-1][None, :]                                        # overlying rock: never reached
    tn = np.clip(arrive / steps, 0, 1)

    # column laminae: crisp thin dark organic layers between light carbonate, evenly spaced in time
    period = rng.uniform(3.0, 4.2)
    lam_i = np.floor(arrive / period)
    ph = (arrive / period) % 1.0
    jit = np.sin(lam_i * 12.9898 + seed * 78.233) * 43758.5453 % 1.0      # each lamina its own weight
    jit2 = np.sin(lam_i * 39.3468 + seed * 11.135) * 24634.6345 % 1.0
    half = 0.06 + 0.12 * np.abs(jit2)
    dark_lam = np.clip(1 - np.abs(ph - 0.5) / half, 0, 1) * (0.35 + 0.65 * np.abs(jit))
    grain = noise(rng, w, h, 5 * SS, 2)
    carb = mix(hexc("e8d0a6"), hexc("c9a476"), noise(rng, w, h, 120 * SS, 2))   # tan carbonate (enough colour for a burst to show)
    alb_col = mix(carb, hexc("6b4126"), dark_lam * 0.9) * (0.95 + 0.08 * grain)[..., None]
    # trough sediment: darker, grainy, faintly bedded
    sedc = mix(hexc("5e4e3e"), hexc("86735d"), grain)
    sedc = sedc * (0.92 + 0.08 * np.sin(arrive / 1.3))[..., None]
    speck = rng.random((h, w)) > 0.985
    sedc = np.where(speck[..., None], hexc("c9b89a"), sedc)
    # host rock (shows from the start, and above the finished domes): grey-brown bedded limestone
    beds = 0.5 + 0.5 * np.sin(Y / (rng.uniform(9, 14) * SS) + 6 * noise(rng, w, h, 220 * SS, 2))
    broad = noise(rng, w, h, 160 * SS, 2)
    # the same grainy sediment as the trough fill, a shade darker: the fill rising into it is a soft
    # change of tone along wavy beds, not a slab sliding up
    bsh = np.clip((beds - 0.25) * 1.5, 0, 1)
    matrix = mix(hexc("4a3d31"), hexc("6e5d4b"), grain) * (0.84 + 0.14 * bsh + 0.15 * (broad - 0.5))[..., None]
    matrix = np.where(speck[..., None], hexc("a8977c"), matrix)
    alb = np.where(column[..., None], alb_col, sedc)
    alb = np.where((below | above)[..., None], matrix, alb)

    # polished face: organic laminae and sediment sit a hair lower; light from art.L
    hv = L + np.array([0, 0, 1.0])
    hv /= np.linalg.norm(hv)

    def lit(relief, alb, gl):
        gy, gx = np.gradient(relief)
        nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
        nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
        diff = np.clip(nrm @ L, 0, 1)
        sp = np.clip(nrm @ hv, 0, 1) ** 70
        return alb * (0.4 + 0.7 * diff)[..., None] + (0.15 * sp * gl / 0.35)[..., None], nrm

    rock = below | above
    col_m, nrm_m = lit((0.45 + 0.3 * beds + 0.2 * grain) * 1.6 * SS, matrix, 0.1)
    relief = np.where(column, 1 - dark_lam * 0.6, 0.55 + 0.25 * grain) * 1.6 * SS
    gl = np.where(column, 0.35, 0.1)
    col, nrm = lit(relief, alb, gl)
    col = np.where(rock[..., None], col_m, col)
    nrm = np.where(rock[..., None], nrm_m, nrm)

    cv.rgb[:] = np.clip(col_m, 0, 1)   # the host rock is there from the first frame
    cv.a[:] = 1.0
    cv.t[:] = 0.0
    cv.alb[:] = matrix
    cv.nrm[:] = nrm_m
    cv.gl[:] = 0.1
    cv.base()
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.alb[:] = np.clip(alb, 0, 1)
    cv.nrm[:] = nrm
    cv.gl[:] = np.where(rock, 0.1, gl)
    cv.m[:] = np.where(column & ~rock, 1.0, 0.0)   # the burst is the mat's carbonate only
    cv.t[:] = np.where(rock, 0.0, tn).astype(np.float32)
    cv.tc[:] = np.where(rock, np.inf, tn).astype(np.float32)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(3, 0.12, 0.85)
    return cv.finish()
