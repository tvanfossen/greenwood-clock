"""Thunderegg look-dev: a slab sawn through thunder eggs pressed edge to edge: each a
brown rhyolite nodule whose star-shaped cavity is lined by agate bands closing in on a
quartz-crystal core.

Growth model: the bands precipitate from the cavity wall inward, rhythmically (Wang & Merino
1990's self-organised banding; band positions by the Liesegang / Jablczynski spacing law,
geology.liesegang, p drawn per egg), so the reveal runs shell, then band by band inward, then the
quartz core last. Per render: egg placement and sizes, each star's arm count, sharpness and
wobble, the band rhythm and palette, the core size, and the light."""

import math

import numpy as np

from art import SS, Canvas, L, hexc, lit, mix, noise, spec
from fieldkit import cells
from geology import liesegang

# blue chalcedony (YIQ hue ~165) -> lavender chalcedony (-60: ~105) -> carnelian / sard (-160: ~5)
TURNS = [0, -60, -160]
LAST_GBUFFER = None

#: one agate family per render (blue-grey chalcedony, milky to slate); a burst turns it whole
FAMILY = ["bcc6d2", "a2b3c8", "7a90ac", "c8d0da", "62769a", "b0bccc", "8c9cb2"]   # no near-white bands


def place_eggs(rng, w, h):
    """Egg centres by dart throwing (a few big eggs or more smaller ones); each egg's radius is half
    the gap to its nearest neighbour, so the eggs press against each other edge to edge."""
    n = int(rng.choice([2, 3, 4, 5, 6, 7], p=[0.12, 0.2, 0.22, 0.2, 0.16, 0.1]))
    dmin = math.sqrt(w * h / n) * 0.8
    pts = []
    for _ in range(4000):
        if len(pts) >= n:
            break
        x, y = rng.uniform(0.05, 0.95) * w, rng.uniform(0.08, 0.92) * h
        if all(math.hypot(x - px, y - py) > dmin for px, py in pts):
            pts.append((x, y))
    eggs = []
    for i, (x, y) in enumerate(pts):
        others = [math.hypot(x - px, y - py) for j, (px, py) in enumerate(pts) if j != i]
        er = 0.5 * min(others) if others else 0.45 * h
        er = min(er, 0.62 * h, 0.5 * max(w, h) / max(1, len(pts) - 1) if len(pts) > 1 else 0.62 * h)
        eggs.append((x, y, er, rng.uniform(0.88, 1.12), rng.uniform(0, math.pi)))
    return eggs


def star_q(rng, rr, th, cav_r):
    """An irregular star cavity: a lumpy body plus k arms at uneven angles, each crooked (its axis
    bends with radius), of its own length and width, tapering, and one or two pinched at the neck.
    Returns q: < 1 inside, 1 at the wall, nested shapes inside (the bands follow the wall)."""
    k = int(rng.integers(4, 8))
    ang = np.sort(rng.uniform(0, 2 * math.pi, k))
    ang = 0.5 * ang + 0.5 * (np.arange(k) * 2 * math.pi / k + ang[0])        # uneven but not clumped
    pinched = set(rng.choice(k, size=int(rng.integers(1, 3)), replace=False).tolist())
    rb = cav_r * rng.uniform(0.46, 0.6)
    q = rr / (rb * (1 + 0.12 * np.sin(3 * th + rng.uniform(0, 6)) + 0.08 * np.sin(5 * th + rng.uniform(0, 6))))
    for j in range(k):
        ln = cav_r * rng.uniform(0.78, 1.1)
        wd = cav_r * rng.uniform(0.26, 0.46)
        bend = rng.normal(0, 0.2)
        kink = rng.normal(0, 0.07)
        frac = rr / ln
        dth = (th - ang[j] - bend * frac - kink * np.clip(frac - 0.5, 0, 1) * 4 + math.pi) % (2 * math.pi) - math.pi
        along = rr * np.cos(dth)
        across = np.abs(rr * np.sin(dth))
        u = np.clip(along / ln, 0, 1)
        hw = wd * (0.18 + 0.82 * (1 - u) ** rng.uniform(0.35, 0.7)) * (1 + 0.3 * (1 - u))
        if j in pinched:
            hw = hw * (1 - rng.uniform(0.45, 0.65) * np.exp(-((u - rng.uniform(0.35, 0.55)) / 0.12) ** 2))
        hw = hw * rng.uniform(0.75, 1.0) if rng.random() < 0.5 else hw
        qa = np.where(along > 0, np.maximum(along / ln, across / np.maximum(hw, 1e-3)), 9.0)
        q = np.minimum(q, qa)
    return q


def spherulites(rng, X, Y):
    """Rhyolite shell texture: packed spherulites (jittered-grid cells) with radiating fibres, pale
    cores and dark rims, plus a fine granular speckle."""
    ox, oy, d1, d2 = cells(rng, X, Y, 9 * SS)
    hsh = np.sin(ox * 12.9898 + oy * 78.233) * 43758.5453
    hsh = hsh - np.floor(hsh)
    fib = 0.5 + 0.5 * np.sin(np.arctan2(Y - oy, X - ox) * (9 + 6 * hsh) + 40 * hsh)
    rim = np.clip((d2 - d1) / (1.6 * SS), 0, 1)
    centre = np.clip(1 - d1 / (6 * SS), 0, 1)
    return np.clip(0.35 + 0.4 * hsh + 0.12 * fib + 0.18 * centre, 0, 1) * (0.62 + 0.38 * rim)


def hollow_shade(q, cavity, box, cav_r, hollow, shell):
    """The empty star cavity before the agate fills it: rough rhyolite sloping down into a hollow
    (concave: the wall facing the light is lit, the near wall in shadow), darker where deeper."""
    x0, y0, x1, y1 = box
    gy, gx = np.gradient(np.clip(q, 0, 1.2) * 0.3 * cav_r)
    n = np.dstack([-gx, -gy, np.ones_like(gx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    alb = shell[y0:y1, x0:x1] * np.array([0.5, 0.46, 0.44], np.float32)
    lam = np.clip(n @ L, 0, 1)
    occ = 0.45 + 0.55 * np.clip(q, 0, 1)
    rgb = alb * ((0.3 + 0.8 * lam) * occ)[..., None]
    c = cavity[..., None]
    for key, val in (("rgb", rgb), ("alb", alb), ("nrm", n)):
        hollow[key][y0:y1, x0:x1] = np.where(c, val, hollow[key][y0:y1, x0:x1])
    hollow["mask"][y0:y1, x0:x1] |= cavity


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    grain = noise(rng, w, h, 4 * SS, 2)
    mott = noise(rng, w, h, 60 * SS)
    knob = noise(rng, w, h, 70 * SS, 3)

    # eggs pressed together: each pixel belongs to the egg it is relatively deepest in
    # (multiplicatively weighted Voronoi on knobbly outlines), so no host shows between them
    eggs = place_eggs(rng, w, h)
    s1 = np.full((h, w), 1e9, np.float32)
    s2 = np.full((h, w), 1e9, np.float32)
    own = np.zeros((h, w), np.int32)
    for i, (ex, ey, er, sq, rot) in enumerate(eggs):
        dx, dy = X - ex, Y - ey
        rr = np.hypot(dx * math.cos(rot) + dy * math.sin(rot), (-dx * math.sin(rot) + dy * math.cos(rot)) * sq)
        kn = noise(rng, w, h, 110 * SS, 2)                         # each egg's own knobbly outline
        si = rr / (er * (1 + 0.3 * (kn - 0.5)))
        closer = si < s1
        s2 = np.where(closer, s1, np.minimum(s2, si))
        own = np.where(closer, i, own)
        s1 = np.where(closer, si, s1)
    wall = np.clip((1 - s1 / s2) / 0.16, 0, 1)                      # 0 where two eggs meet

    eff_r = np.sqrt(np.bincount(own.ravel(), minlength=len(eggs)) / math.pi)   # each egg's own size
    sph = spherulites(rng, X, Y)
    shell = mix(hexc("5a3a26"), hexc("a8805c"), np.clip(0.6 * sph + 0.25 * mott + 0.2 * grain - 0.05, 0, 1))
    shell = shell * (0.3 + 0.7 * wall ** 0.7)[..., None]            # dark rind where eggs meet
    shell = shell * (1.05 - 0.25 * np.clip(s1 / np.maximum(s2, 1e-3), 0, 1) ** 2)[..., None]   # each egg domed
    alb = shell.copy()
    t = np.zeros((h, w), np.float32)
    # the open cavities, there from the first frame: a shaded hollow in the rhyolite
    hollow = {"mask": np.zeros((h, w), bool), "rgb": np.zeros((h, w, 3), np.float32),
              "alb": np.zeros((h, w, 3), np.float32), "nrm": np.zeros((h, w, 3), np.float32)}
    gam = rng.uniform(0.8, 1.25)          # this render's family: lighter or more slate
    family = [np.clip(hexc(c), 0, 1) ** gam for c in FAMILY]
    m = np.zeros((h, w), np.float32)
    shine = np.full((h, w), 0.3, np.float32)
    hv = L + np.array([0, 0, 1.0])
    hv /= np.linalg.norm(hv)
    cores = []

    for i, (ex, ey, er, sq, rot) in enumerate(eggs):
        cav_r = max(er, eff_r[i]) * rng.uniform(0.62, 0.78)        # agate fills 50-70% of the egg
        x0, y0 = max(0, int(ex - cav_r * 1.3)), max(0, int(ey - cav_r * 1.3))
        x1, y1 = min(w, int(ex + cav_r * 1.3)), min(h, int(ey + cav_r * 1.3))
        if x1 <= x0 or y1 <= y0:
            continue
        Xs, Ys = X[y0:y1, x0:x1], Y[y0:y1, x0:x1]
        dx, dy = Xs - ex, Ys - ey
        u = dx * math.cos(rot) + dy * math.sin(rot)
        v = (-dx * math.sin(rot) + dy * math.cos(rot)) * sq
        rr, th = np.hypot(u, v), np.arctan2(v, u)
        jag = noise(rng, x1 - x0, y1 - y0, 9 * SS, 2) - 0.5
        q = star_q(rng, rr, th, cav_r) * (1 + 0.05 * jag)
        mine = own[y0:y1, x0:x1] == i
        # the cavity stays inside its own egg, a shell's width from the rind
        cavity = (q < 1.0) & mine & (wall[y0:y1, x0:x1] > 0.4)
        # agate bands inward from the wall by the spacing law; quartz core in the middle
        hollow_shade(q, cavity, (x0, y0, x1, y1), cav_r, hollow, shell)
        p = rng.uniform(0.08, 0.25)
        core_q = rng.uniform(0.18, 0.35)
        depth = 1.0 - core_q
        nb = int(rng.integers(10, 26))
        xs = np.array([0.0] + liesegang(depth * (1 + p) ** (-nb), p, depth, jitter=0.2, rng=rng), np.float32)
        d = 1.0 - q
        bi = np.clip(np.searchsorted(xs, d) - 1, 0, len(xs) - 1)
        cols = np.array([family[int(rng.integers(0, len(family)))] for _ in xs], np.float32)
        lo, hi = xs[bi], np.append(xs[1:], depth)[bi]
        within = np.clip((d - lo) / np.maximum(hi - lo, 1e-4), 0, 1)
        agate = cols[bi] * (0.9 + 0.14 * np.sin(within * math.pi))[..., None]
        agate = agate * (1 + 0.04 * np.sin(d * 900.0 * SS / er * 200))[..., None]
        core = q < core_q
        quartz = mix(hexc("cfd6df"), hexc("8e98a8"), np.clip(q / core_q, 0, 1))
        sub_alb = np.where(core[..., None], quartz, agate)
        # bands deposit from the wall inward, quickly at first (the cavity is already there)
        sub_t = np.where(core, 0.84, 0.08 + 0.72 * np.clip(0.5 * bi / max(len(xs) - 1, 1) + 0.5 * d / depth, 0, 1) ** 1.3)
        alb[y0:y1, x0:x1] = np.where(cavity[..., None], sub_alb, alb[y0:y1, x0:x1])
        t[y0:y1, x0:x1] = np.where(cavity, sub_t, t[y0:y1, x0:x1])
        m[y0:y1, x0:x1] = np.where(cavity, 1.0, m[y0:y1, x0:x1])
        shine[y0:y1, x0:x1] = np.where(cavity, 1.0, shine[y0:y1, x0:x1])
        cores.append((ex, ey, rot, sq, core_q, cav_r, 0))
    host = shell

    # polished slab: soft gloss toward the light, faint grain relief
    gy, gx = np.gradient(grain * 0.7 * SS)
    nrm = np.dstack([-gx, -gy, np.ones_like(gx)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    diff = np.clip(nrm @ L, 0, 1)
    sx, sy = w * (0.5 + 0.42 * hv[0] / hv[2]), h * (0.5 + 0.42 * hv[1] / hv[2])
    gloss = np.exp(-(((X - sx) / (w * 0.3)) ** 2 + ((Y - sy) / (h * 0.24)) ** 2))
    col = alb * (0.45 + 0.65 * diff)[..., None] + (0.08 * gloss * (0.4 + 0.6 * shine))[..., None]

    hm = hollow["mask"][..., None]
    cv.rgb[:] = np.clip(np.where(hm, hollow["rgb"], host * (0.45 + 0.65 * diff)[..., None]), 0, 1)
    cv.a[:] = 1.0
    cv.t[:] = 0.0
    cv.alb[:] = np.where(hm, hollow["alb"], host)
    cv.nrm[:] = np.where(hm, hollow["nrm"], nrm)
    cv.gl[:] = 0.15
    cv.m[:] = 0.0
    cv.base()
    cv.nrm[:] = nrm   # the sawn, polished face: flat where the agate fills the hollow
    cv.rgb[:] = np.clip(col, 0, 1)
    cv.alb[:] = alb
    cv.gl[:] = 0.15 + 0.35 * shine
    cv.m[:] = m
    cv.t[:] = t
    cv.tc[:] = np.where(t > 0.0, t, np.inf)

    # quartz cores: small tip-on points catching the light, the last to grow
    for ex, ey, rot, sq, core_q, cav_r, k in cores:
        rq = core_q * cav_r * 0.38
        step = 11 * SS
        for gy_ in np.arange(-rq, rq, step * 0.86):
            for gx_ in np.arange(-rq, rq, step):
                if gx_ * gx_ + gy_ * gy_ > rq * rq * 0.9:
                    continue
                px, py = ex + gx_ + rng.uniform(-0.3, 0.3) * step, ey + gy_ + rng.uniform(-0.3, 0.3) * step
                r = step * rng.uniform(0.5, 0.75)
                a0 = rng.uniform(0, math.pi)
                tq = 0.86 + 0.12 * math.hypot(gx_, gy_) / max(rq, 1)
                vtx = [(px + r * math.cos(a0 + j * math.pi / 3), py + r * math.sin(a0 + j * math.pi / 3)) for j in range(7)]
                for j in range(6):
                    a = a0 + (j + 0.5) * math.pi / 3
                    nv = (math.cos(a) * 0.6, math.sin(a) * 0.6, 0.8)
                    c = np.clip(hexc("cdd4de") * (0.3 + 0.65 * lit(nv)) + 0.6 * spec(nv, 40), 0, 1)
                    cv.poly([(px, py), vtx[j], vtx[j + 1]],
                            lambda X_, Y_, c=c, nv=nv: (c, 1.0, hexc("cdd4de"), np.array(nv) / np.linalg.norm(nv), 0.7), t=tq)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.18, 0.75)
    return cv.finish()
