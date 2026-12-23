"""Leaf look-dev: overlapping translucent leaves, backlit, filling the frame.

Venation: Runions, Fuhrer, Lane, Federl, Rolland-Lagan & Prusinkiewicz (2005), ACM TOG 24, 702,
"Modeling and visualization of leaf venation patterns" - space colonization. Auxin sources are
scattered over the blade; each source pulls on its nearest vein node within an influence radius;
every node so pulled grows one step toward the mean direction of its sources; a source is removed
once a vein comes within the kill distance. From a single node at the petiole the midrib, the
secondaries and the fine open venation emerge. Vein width follows the pipe model (each vein's
width^n is the sum of its branches'). Reveal = the bloom of the leaf: veins in the order they
grew, then a translucent lamina closing over them from the petiole as one smooth front, the
skeleton still showing through the finished blade. Per render: leaf count, shapes and sizes, source
density and the kill/influence distances (venation density), colours, layout, light (art.L).
"""

import math

import numpy as np
from PIL import Image, ImageDraw

import art
from art import SS, Canvas, hexc, mix, noise
from bloom import blur, leaf_outline, velvet

TURNS = [0, 35, 70]   # spring green -> late-summer yellow-green -> autumn gold (a positive turn runs green -> yellow)
LAST_GBUFFER = None


def inside(poly, P):
    """Points P (N x 2) inside polygon poly (list of (x, y)), even-odd rule."""
    x, y = P[:, 0], P[:, 1]
    res = np.zeros(len(P), bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        hit = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1)
        res ^= hit
    return res


def colonize(rng, poly, base, step, kill, birth, s0=0.07, grow=1.018, extra=60):
    """Runions et al. (2005) open venation with marginal growth: the blade enlarges uniformly from
    s0 to full size; every iteration new auxin sources are dart-thrown into the blade (kept only
    if at least the birth distance from all sources and veins), each source draws its nearest vein
    node, each such node grows one step toward the mean direction of its sources, and sources
    within the kill distance of a vein are removed. Distances are physical, so in the final
    (full-size) coordinates used here they shrink as 1/scale. Returns nodes, parents, birth iter."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    nodes = [np.asarray(base, float)]
    parent, born = [-1], [0]
    S = np.zeros((0, 2))
    s, it, after = s0, 0, 0
    while after < extra and it < 900:
        it += 1
        s = min(1.0, s * grow)
        after += s >= 1.0
        N = np.asarray(nodes)
        # new sources in the grown blade: the region already reached grows about the base
        C = np.column_stack([rng.uniform(bx0, bx1, 90), rng.uniform(by0, by1, 90)])
        C = C[inside(poly, C)]
        bd = birth / s
        for c in C:
            if len(S) and np.min(np.hypot(*(S - c).T)) < bd:
                continue
            if np.min(np.hypot(*(N - c).T)) < bd:
                continue
            S = np.vstack([S, c])
        if len(S) == 0:
            continue
        d = np.hypot(S[:, None, 0] - N[None, :, 0], S[:, None, 1] - N[None, :, 1])
        near = np.argmin(d, axis=1)
        st = step / s
        for k in np.unique(near):
            v = S[near == k] - N[k]
            v = (v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)).sum(0)
            ln = np.linalg.norm(v)
            if ln < 1e-6:
                continue
            nodes.append(N[k] + st * v / ln)
            parent.append(int(k))
            born.append(it)
        N = np.asarray(nodes)
        d = np.hypot(S[:, None, 0] - N[None, :, 0], S[:, None, 1] - N[None, :, 1])
        S = S[d.min(axis=1) > kill / s]
    return np.asarray(nodes), np.asarray(parent), np.asarray(born)


def paint_leaf(cv, rng, bx, by, ang, length, width, t0, span, depth, greens, coarse=1.0, shift=1.0,
               growth="veins", lamina_a=0.92):
    """One leaf. growth='veins' (the leaf formation: the skeleton grows first, in the order the
    Runions model grew it, then the lamina closes over it as one smooth front from the petiole);
    growth='organ' (foliage of the flowers: the whole blade unfolds from its petiole to its tip,
    art.organ, so no bare vein 'straws' show early). lamina_a < 1: translucent lamina."""
    poly = leaf_outline(bx, by, ang, length, width, serr=rng.uniform(0.0, 0.015), n=120)
    step = rng.uniform(2.2, 3.0) * SS * coarse
    birth = step * rng.uniform(3.2, 4.4)          # source spacing: venation density
    kill = step * rng.uniform(1.0, 1.4)
    base = (bx + math.cos(ang) * step, by + math.sin(ang) * step)
    nodes, parent, born = colonize(rng, poly, base, step, kill, birth)
    # pipe model (Murray-like): width^2.5 of a vein = sum over its branches
    size = np.ones(len(nodes))
    for i in range(len(nodes) - 1, 0, -1):
        size[parent[i]] += size[i]
    # relax the grid-step zigzag: each node toward the mean of its parent and children
    kids_sum = np.zeros_like(nodes)
    kids_n = np.zeros(len(nodes))
    np.add.at(kids_sum, parent[1:], nodes[1:])
    np.add.at(kids_n, parent[1:], 1)
    for _ in range(3):
        kids_sum[:] = 0
        np.add.at(kids_sum, parent[1:], nodes[1:])
        nb = nodes[np.maximum(parent, 0)]
        mean = np.where(kids_n[:, None] > 0, (nb + kids_sum / np.maximum(kids_n, 1)[:, None]) / 2, nb)
        nn = 0.5 * nodes + 0.5 * mean
        nn[0] = nodes[0]
        leaf_tip = kids_n == 0
        nn[leaf_tip] = nodes[leaf_tip]
        nodes = nn
    # pipe-model width; the finest veins at least ~1 display px so the skeleton survives downsampling
    vw = np.clip(0.42 * SS * size ** (1 / 2.5), 0.9 * SS, 5.0 * SS)
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, y0 = max(0, int(min(xs)) - 2), max(0, int(min(ys)) - 2)
    x1, y1 = min(cv.w, int(max(xs)) + 3), min(cv.h, int(max(ys)) + 3)
    if x1 <= x0 or y1 <= y0:
        return
    W, H = x1 - x0, y1 - y0
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in poly], fill=255)
    mask = np.asarray(m, np.float32) / 255.0
    vim = Image.new("F", (W, H), 0.0)
    dv = ImageDraw.Draw(vim)
    tim = Image.new("F", (W, H), 1e6)
    dtm = ImageDraw.Draw(tim)
    last = max(1, int(born.max()))
    for i in np.argsort(-born):            # latest first: the earliest time wins where veins overlap
        p = parent[i]
        if p < 0:
            continue
        seg = [(nodes[p][0] - x0, nodes[p][1] - y0), (nodes[i][0] - x0, nodes[i][1] - y0)]
        dtm.line(seg, fill=float(born[i] / last), width=max(1, int(vw[i] + 1)))
    for i in np.argsort(vw):
        p = parent[i]
        if p < 0:
            continue
        seg = [(nodes[p][0] - x0, nodes[p][1] - y0), (nodes[i][0] - x0, nodes[i][1] - y0)]
        dv.line(seg, fill=float(min(1.0, 0.6 + 0.2 * vw[i] / SS)), width=max(1, int(round(vw[i]))))
    veins = blur(np.asarray(vim, np.float32), 0.6) * mask
    vt = np.asarray(tim, np.float32)
    X, Y = cv.grid(x0, y0, x1, y1)
    ca, sa = math.cos(ang), math.sin(ang)
    u = np.clip(((X - bx) * ca + (Y - by) * sa) / length, 0, 1)          # base 0 -> tip 1
    v = ((X - bx) * -sa + (Y - by) * ca) / (0.5 * width)                  # across
    if growth == "organ":
        tmap = art.organ(bx, by, bx + ca * length, by + sa * length, t0, span, width=0.5 * width)(X, Y)
    else:
        # veins in the order they grew, then the lamina closes over the skeleton as ONE smooth
        # front from the petiole (out along the midrib, then to the margin): never areole islands
        front = np.clip(0.8 * u + 0.25 * np.abs(v) ** 1.5, 0, 1)
        tmap = np.where(vt < 1e5, t0 + span * 0.55 * vt, t0 + span * (0.45 + 0.55 * front))
    tmap = tmap.astype(np.float32)
    # the blade folds along the midrib, puckers between the veins (areoles bulge) and arches
    hgt = blur(1 - np.clip(veins * 2, 0, 1), 2.0 * SS)
    gy, gx = np.gradient(hgt * 3.0)
    fold = 0.3 * np.sign(v) * np.minimum(1, np.abs(v) * 3)
    nrm = np.dstack([-sa * fold + ca * (u - 0.5) * 0.3 - gx,
                     ca * fold + sa * (u - 0.5) * 0.3 - gy,
                     np.ones_like(u)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    lam = np.clip(nrm @ art.L, 0, 1)
    sp = np.clip(nrm @ art.half_vector(), 0, 1) ** 40 * 0.12
    areole = blur(veins, 3.0 * SS)
    mott = noise(rng, W, H, 22 * SS, 3)
    g_dark, g_light, g_vein = greens
    alb = mix(g_dark, g_light, np.clip(0.25 + 0.55 * (1 - areole) + 0.3 * (mott - 0.5) - 0.3 * np.abs(v) ** 4, 0, 1))
    alb = mix(alb, g_vein, np.clip(veins, 0, 1) * 0.85)
    # transmission: light through the blade, a gradient toward the light, darker at the margin
    lxy = math.hypot(art.L[0], art.L[1]) + 1e-6
    toward = np.clip(0.55 + 0.45 * ((X - (bx + ca * length * 0.5)) * art.L[0] + (Y - (by + sa * length * 0.5)) * art.L[1]) / (lxy * length * 0.5), 0, 1)
    edge = blur(mask, 2.5 * SS)
    thru = (0.35 + 0.5 * toward) * (0.55 + 0.45 * edge)
    lam_lit = alb * (0.16 + 0.32 * lam)[..., None] + alb * thru[..., None] * 0.7 + sp[..., None]
    # the skeleton stays legible on the finished blade: veins carry the backlight as pale lines
    vk = np.clip(veins * 1.3, 0, 1)
    vein_lit = g_vein * (0.3 + 0.4 * lam + 0.45 * toward)[..., None]
    lit = np.clip(mix(lam_lit, vein_lit, vk * 0.8) * depth, 0, 1)
    a = lamina_a + (1 - lamina_a) * vk
    tfun = lambda Xa, Ya, tmap=tmap: tmap
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (lit, a, alb, nrm, 0.12), t=tfun, shift=shift)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    velvet(cv, rng, "030503", "122214")
    cv.base()
    families = [
        (hexc("2c5a12"), hexc("8cc63f"), hexc("d8f08a")),   # spring
        (hexc("3a5f0b"), hexc("b0cf34"), hexc("eef4a0")),   # lime
        (hexc("1f4a20"), hexc("5fa83f"), hexc("bde890")),   # deep
        (hexc("40600c"), hexc("9fc23a"), hexc("e4ec98")),   # olive
    ]
    # leaves on a jittered grid over the whole frame, every one a different size and lean
    cols, rows = 4, 3
    cells = [(i, j) for i in range(cols) for j in range(rows)]
    cells += [(rng.uniform(0, cols - 1), rng.uniform(0, rows - 1)) for _ in range(2)]
    items = []
    for i, j in cells:
        L = rng.uniform(0.55, 0.9) * h
        Wd = L * rng.uniform(0.4, 0.58)
        cx = (i + rng.uniform(0.15, 0.85)) / cols * w
        cy = (j + rng.uniform(0.15, 0.85)) / rows * h
        ang = rng.uniform(0, 2 * math.pi)
        bx, by = cx - math.cos(ang) * L * 0.5, cy - math.sin(ang) * L * 0.5
        items.append((rng.uniform(0.55, 1.0), bx, by, ang, L, Wd, families[int(rng.integers(len(families)))]))
    for depth, bx, by, ang, L, Wd, greens in sorted(items, key=lambda it: it[0]):
        t0 = rng.uniform(0.0, 0.3)
        paint_leaf(cv, rng, bx, by, ang, L, Wd, t0, rng.uniform(0.55, 0.98 - t0), depth, greens, lamina_a=0.8)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(4, 0.2, 0.75)
    return cv.finish()
