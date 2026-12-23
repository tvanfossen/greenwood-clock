"""Garden roses seen from above, filling the frame, with their compound leaves, at night.

Petal edges: Sharon, Roman, Marder, Shin & Swinney (2002), Nature 419, 579, "Buckling cascades in
free sheets". A sheet whose metric grows toward its edge (more length at the rim than flat geometry
allows) relieves the excess by buckling, and with growth rising steeply toward the edge it buckles
in a CASCADE: long waves that are subdivided into ever smaller waves closer to the rim (wavelength
roughly halving per generation). Each petal draws its own edge-growth profile (how fast the excess
rises toward the rim -> how many generations and how steep), which sets its ruffle: the outline
and the height field carry waves of wavenumber n0, 2 n0, 4 n0 ... confined ever nearer the edge.
Petals are laid on the golden-angle spiral of rose phyllotaxis, innermost tightest and tallest.
Reveal, in developmental order: the compound leaves; per flower a closed green bud with its five
sepals wrapped over it (a hint of colour at the tip); the sepals fold back; then the petals unfurl
from the centre outward, each from its base to its rim, throwing soft shadows on the petals below;
the heart last. A few buds stay closed.
"""

import math

import numpy as np

from PIL import Image, ImageFilter

import art
from art import SS, Canvas, hexc, mix
from flora import backdrop, closed_bud, fill_points, lamina_timed, leaf, shade_surface

TURNS = [0, 18, -26]   # YIQ turns of the petals only: red -> deep cerise-crimson, pink -> mauve-pink,
                       # yellow -> apricot, lavender -> lilac-blue ('Blue Moon'); red -> vermilion
                       # ('Tropicana'), pink -> coral-salmon, yellow -> lemon, lavender -> mauve
BUD = hexc("3f6a2a")      # the calyx over a closed bud
SEPAL = hexc("355a24")
FLUSH = hexc("6a2a24")    # rose sepals and buds redden in the sun
LAST_GBUFFER = None
GOLDEN = math.pi * (3 - math.sqrt(5))

MORPHS = {   # heart (petal base), rim
    "velvet": ("5a0010", "c8142c"),
    "pink": ("d84a70", "fab4c8"),
    "coral": ("e85a3a", "ffc09c"),
    "cream": ("efd6a4", "f6ead2"),
    "yellow": ("e8a010", "ffe890"),
    "delight": ("f6ead0", "d8183c"),
    "lavender": ("7a5296", "c4a8da"),
    "apricot": ("e88a3a", "fdd8a8"),
}


def cast_shadow(cv, mask, x0, y0, hgt, k, tf):
    """The soft shadow a petal (its mask at x0, y0) throws on the petals below it, hgt px above
    them, away from art.L. Part of the petal (same time function), so it arrives with it."""
    lz = max(float(art.L[2]), 0.3)
    ox, oy = -float(art.L[0]) / lz * hgt, -float(art.L[1]) / lz * hgt
    blur = max(1.5, 0.5 * hgt)
    pad = int(abs(ox) + abs(oy) + 3 * blur) + 2
    h, w = mask.shape
    big = np.zeros((h + 2 * pad, w + 2 * pad), np.uint8)
    iy, ix = pad + int(round(oy)), pad + int(round(ox))
    big[iy:iy + h, ix:ix + w] = (np.clip(mask, 0, 1) * 255).astype(np.uint8)
    sm = np.asarray(Image.fromarray(big).filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255.0
    sx0, sy0 = x0 - pad, y0 - pad
    cx0, cy0 = max(0, sx0), max(0, sy0)
    cx1, cy1 = min(cv.w, sx0 + big.shape[1]), min(cv.h, sy0 + big.shape[0])
    if cx1 <= cx0 + 2 or cy1 <= cy0 + 2:
        return
    sm = sm[cy0 - sy0:cy1 - sy0, cx0 - sx0:cx1 - sx0] * k
    cv.paint(cx0, cy0, cx1, cy1, sm, lambda X, Y: (np.zeros(3), 1.0, np.zeros(3), (0.0, 0.0, 1.0), 0.0), t=tf, shift=0.0)


def petal(cv, rng, cx, cy, th, half, r_in, r_out, height, heart, rim, t0, span, reflex, rich, point, drop):
    """One petal of a rose head, in polar coords about the head centre. It unfurls from its base
    (r_in) to its rim; its cast shadow lands on the petals below. rich (0..1): how saturated the
    cultivar is (pale roses shade cool and grey in their folds, not brown); point: how far the
    rolled-back rim draws the petal to a point (hybrid-tea outer petals)."""
    n0 = rng.integers(2, 4)
    gens = int(rng.integers(2, 4))             # Sharon et al.: generations of the cascade
    steep = rng.uniform(2.0, 4.0)              # how sharply the excess growth rises to the edge
    amp0 = rng.uniform(0.03, 0.06)
    phs = rng.uniform(0, 2 * math.pi, gens)
    R = r_out * 1.2   # the bounding box of the petal's sector only
    angs = th + np.linspace(-half, half, 24)
    xs = np.concatenate([cx + R * np.cos(angs), cx + r_in * 0.6 * np.cos(angs)])
    ys = np.concatenate([cy + R * np.sin(angs), cy + r_in * 0.6 * np.sin(angs)])
    x0, y0 = max(0, int(xs.min()) - 2), max(0, int(ys.min()) - 2)
    x1, y1 = min(cv.w, int(xs.max()) + 3), min(cv.h, int(ys.max()) + 3)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    dx, dy = X - cx, Y - cy
    r = np.hypot(dx, dy)
    a = (np.mod(np.arctan2(dy, dx) - th + math.pi, 2 * math.pi) - math.pi) / half          # -1..1 across the petal
    ac = np.clip(a, -1, 1)
    wav = np.zeros_like(r)
    for j in range(gens):
        n = n0 * 2 ** j
        wav += amp0 * 0.55 ** j * np.sin(n * math.pi * ac + phs[j])
    tipf = 1 + point * 0.13 * np.clip(1 - np.abs(ac) / 0.4, 0, 1) ** 2
    edge = r_in + (r_out - r_in) * np.sqrt(np.clip(1 - np.abs(ac) ** 4, 0, 1)) * (1 + wav) * tipf
    b = (r - r_in) / np.maximum(edge - r_in, 1)
    soft = 1.4
    mask = np.clip((edge - r) / soft + 0.5, 0, 1) * np.clip((1 - np.abs(a)) * half * r / soft + 0.5, 0, 1)
    mask *= r > r_in * 0.6
    rows, cols = np.nonzero(mask.any(axis=1))[0], np.nonzero(mask.any(axis=0))[0]
    if len(rows) == 0:
        return
    sl = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))   # crop to the petal itself
    mask, b, ac = mask[sl], b[sl], ac[sl]
    x0, y0, x1, y1 = x0 + cols[0], y0 + rows[0], x0 + cols[-1] + 1, y0 + rows[0] + len(mask)
    bc = np.clip(b, 0, 1)
    z = height * bc ** 1.3
    for j in range(gens):   # each generation's waves confined nearer the edge
        n = n0 * 2 ** j
        z = z + r_out * amp0 * 0.8 * 0.55 ** j * bc ** (steep * (j + 1)) * np.sin(n * math.pi * ac + phs[j] + 0.7)
    z = z - reflex * r_out * 0.1 * np.clip((bc - 0.82) / 0.18, 0, 1) ** 2      # the rim rolls back
    vein = np.abs(np.cos(ac * half * r_out / (5.0 * SS))) ** 12 * 0.025
    alb = mix(heart, rim, np.clip(bc ** 1.3 * 1.05, 0, 1)) * (1 - vein[..., None] - 0.05 * (1 - bc[..., None]))
    ao = 0.12 + 0.88 * np.clip(bc / 0.55, 0, 1) ** 1.2
    # deep folds: a saturated rose goes darker AND richer there; a pale one goes cool grey
    alb = np.clip(alb, 0, 1) ** (1 + 1.6 * rich * (1 - ao[..., None]))
    fold = mix(float(rim.mean()) * np.array([0.55, 0.535, 0.52], np.float32), rim * 0.55, rich)
    alb = mix(alb, fold, (1 - ao) * (0.25 + 0.3 * rich))
    # the rolled rim catches the light: a paler, brighter edge that separates petal from petal
    roll = np.clip((bc - 0.86) / 0.14, 0, 1) ** 1.5
    alb = mix(alb, np.clip(rim * 1.1 + 0.05, 0, 1), roll * 0.45)
    floor = 0.35 + 0.3 * (1 - rich)   # light bounces round inside a pale rose: its depths stay luminous
    ao = floor + (1 - floor) * ao
    rgb, nrm = shade_surface(z, alb, 0.12, 0.32, 0.15 + 0.85 * bc ** 3, ao)
    alpha = 0.985 - 0.09 * bc ** 4                                     # thin rims let the petal below glow through

    def tf(Xa, Ya):   # unfurls from its base to its rim
        return t0 + span * np.clip((np.hypot(Xa - cx, Ya - cy) - r_in) / (r_out - r_in), 0, 1.3)

    cast_shadow(cv, mask, x0, y0, drop, 0.5, tf)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, alpha, alb * ao[..., None], nrm, 0.12), t=tf)
    return tf


def sepals(cv, rng, cx, cy, Rh, t0, span, green):
    """The five sepals, reflexed flat under the opening flower ("of five brothers, two are bearded,
    two beardless, one half"): slender, drawn-out, the bearded ones with leafy side lobes; their
    the open flower hides them. Each unfolds from its base at the bud's rim."""
    th = rng.uniform(0, 2 * math.pi)
    pale = mix(green, hexc("b8c8a0"), 0.45)
    for k in range(5):
        a = th + k * 2 * math.pi / 5 + rng.normal(0, 0.12)
        r0 = 0.22 * Rh
        ln = Rh * rng.uniform(0.6, 0.76) - r0   # about the bud's length: hidden under the open flower
        wd = Rh * rng.uniform(0.07, 0.09)
        beard = 1.0 if k < 2 else (0.5 if k == 2 else 0.0)
        lob = rng.uniform(0.38, 0.5) + np.array([0.0, 0.14, 0.27])

        def hw(u, wd=wd, beard=beard, lob=lob):
            u = np.clip(u, 0, 1)
            body = wd * np.clip(np.sin(math.pi * u ** 0.4), 0, 1) ** 0.7 * (1 - u) ** 0.45
            lobes = sum(np.exp(-((u - q) / 0.05) ** 2) for q in lob) * 0.45 * wd * beard * (1 - u)
            return body + lobes

        def z(U, V, S, ln=ln, wd=wd):
            return 0.05 * ln * np.sin(math.pi * U) + 0.3 * wd * V ** 2

        def col(U, V, S):
            c = mix(green * 1.05, pale, np.clip(0.3 + 0.35 * np.abs(V), 0, 1))     # the woolly inner face
            c = mix(c, green * 0.7, np.exp(-(V / 0.1) ** 2) * 0.5)
            return mix(c, FLUSH, np.clip((U - 0.75) / 0.25, 0, 1) * 0.3)

        lamina_timed(cv, cx + r0 * math.cos(a), cy + r0 * math.sin(a), a, ln, hw, t0, span, shadow=(3 * SS, 0.35),
                     z_fn=z, col_fn=col, gloss=0.12, sss=0.3, shift=0.0)


def head(cv, rng, cx, cy, Rh, morph, start, dur):
    """One rose, in developmental order: the closed green bud (sepals wrapped over it), the sepals
    folding back, then the petals unfurling from the centre outward, the heart last."""
    heart, rim = (hexc(c) for c in MORPHS[morph])
    rich = float(np.clip((rim.max() - rim.min()) / 0.45, 0.1, 1.0))
    n = int(rng.integers(18, 30))
    th0 = rng.uniform(0, 2 * math.pi)
    div = GOLDEN + rng.normal(0, 0.01)
    expo = rng.uniform(0.5, 0.7)
    reflex = rng.uniform(0.3, 1.0)
    p0 = start + 0.09   # the petals start as the sepals part
    # the flower's soft shadow on the leaves, spreading as the petals do
    hgt = 0.16 * Rh
    lz = max(art.L[2], 0.3)
    sx, sy = cx - art.L[0] / lz * hgt, cy - art.L[1] / lz * hgt
    R = Rh * 1.3
    x0, y0, x1, y1 = max(0, int(sx - R)), max(0, int(sy - R)), min(cv.w, int(sx + R)), min(cv.h, int(sy + R))
    if x1 > x0 + 2 and y1 > y0 + 2:
        X, Y = cv.grid(x0, y0, x1, y1)
        m = np.clip(1.1 - np.hypot(X - sx, Y - sy) / (Rh * 1.12), 0, 1) ** 1.5 * 0.45
        tsh = lambda Xa, Ya: p0 + 0.06 + dur * np.clip(np.hypot(Xa - cx, Ya - cy) / Rh, 0, 1.3) ** 2
        cv.paint(x0, y0, x1, y1, m, lambda Xa, Ya: (np.zeros(3), 1.0, np.zeros(3), (0.0, 0.0, 1.0), 0.0),
                 t=tsh, shift=0.0)
    closed_bud(cv, rng, cx, cy, 0.24 * Rh, BUD, start, 0.06, n=5, twist=0.12, peek=mix(heart, rim, 0.6),
               open_=0.12, flush=FLUSH, tips=0.35)
    sepals(cv, rng, cx, cy, Rh, start + 0.08, 0.07, SEPAL)
    for k in range(n - 1, -1, -1):           # outermost (lowest) first; the youngest on top
        f = (k + 1) / n
        r_out = Rh * f ** expo * rng.uniform(0.94, 1.04)
        half = math.pi * (0.62 - 0.3 * f) * rng.uniform(0.9, 1.1)
        r_in = r_out * (0.2 + 0.25 * (1 - f))
        height = Rh * (0.12 + 0.5 * (1 - f) ** 1.5)
        point = reflex * rng.uniform(0.3, 1.0) * np.clip((f - 0.5) / 0.3, 0, 1)
        drop = Rh * (0.025 + 0.035 * (1 - f))
        petal(cv, rng, cx, cy, th0 + k * div, half, r_in, r_out, height, heart, rim, p0 + dur * f ** 1.2, 0.12,
              reflex, rich, point, drop)
    centre(cv, cx, cy, Rh * rng.uniform(0.05, 0.07), mix(heart, rim, 0.55), th0, p0)


def centre(cv, cx, cy, rb, col, th0, t0):
    """The tight heart: a low dome of the youngest petals, lit like the top of the flower it is,
    with a few soft overlapping edges (not a shell spiral)."""
    x0, y0 = max(0, int(cx - rb) - 2), max(0, int(cy - rb) - 2)
    x1, y1 = min(cv.w, int(cx + rb) + 3), min(cv.h, int(cy + rb) + 3)
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    X, Y = cv.grid(x0, y0, x1, y1)
    r = np.hypot(X - cx, Y - cy) / rb
    ang = np.arctan2(Y - cy, X - cx) - th0
    mask = np.clip((1 - r) * rb / 1.4 + 0.5, 0, 1)
    edges = np.abs(np.sin(ang * 1.5 + np.log(np.maximum(r, 0.05)) * 2.2)) ** 2
    z = rb * 0.8 * np.sqrt(np.clip(1 - r ** 2, 0, 1)) * (0.9 + 0.1 * edges)
    alb = np.clip(col * (0.82 + 0.18 * edges)[..., None], 0, 1)
    rgb, nrm = shade_surface(z, alb, 0.1, 0.3, 0.3 + 0.0 * r, 0.75 + 0.25 * edges)
    tf = lambda Xa, Ya: t0 + 0.05 * np.clip(np.hypot(Xa - cx, Ya - cy) / rb, 0, 1.3)
    cv.paint(x0, y0, x1, y1, mask, lambda Xa, Ya: (rgb, 0.99, alb, nrm, 0.1), t=tf)


def compound_leaf(cv, rng, x, y, ang, size, t0, green):
    """A rose leaf: a rachis with 2 pairs of serrated, glossy leaflets and a terminal one."""
    ca, sa = math.cos(ang), math.sin(ang)
    young = rng.random() < 0.1
    g = mix(green, hexc("6a1424"), 0.32) if young else green   # young foliage: bronze-red
    for j, s in enumerate((0.15, 0.5)):
        px, py = x + s * size * ca, y + s * size * sa
        for side in (-1, 1):
            a = ang + side * rng.uniform(0.9, 1.25)
            leaf(cv, rng, px, py, a, size * 0.5, size * 0.17, t0 + 0.02 * j, 0.1, g * rng.uniform(0.85, 1.1),
                 "ovate", 0.45, 1.0)
    leaf(cv, rng, x + 0.85 * size * ca, y + 0.85 * size * sa, ang, size * 0.6, size * 0.2, t0 + 0.05, 0.1,
         g, "ovate", 0.45, 1.0)


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    backdrop(cv, rng, hexc("050604"), hexc("16200f"), hexc("203a1c"))
    morphs = list(MORPHS)
    main = morphs[int(rng.integers(len(morphs)))]
    alt = morphs[int(rng.integers(len(morphs)))]
    heads = []
    for _ in range(int(rng.integers(7, 10))):   # best-candidate placement: even, frame-filling
        best, bd = None, -1.0
        for _ in range(40):
            x, y = rng.uniform(0.05, 0.95) * w, rng.uniform(0.07, 0.93) * h
            d = min([math.hypot(x - fx, y - fy) for fx, fy, _ in heads] + [1e9])
            if d > bd:
                best, bd = (x, y), d
        heads.append((best[0], best[1], rng.uniform(115, 185) * SS))
    greens = [hexc("1e3a18"), hexc("28461e"), hexc("1a3014")]
    pts = fill_points(rng, w, h, 170 * SS)
    for i, (x, y) in enumerate(pts):   # leaves only where the flowers will not cover them
        depth = 0.45 + 0.55 * (i / len(pts)) ** 0.7
        ln = rng.uniform(110, 170) * SS
        if any(math.hypot(x - hx, y - hy) < hr - 0.5 * ln for hx, hy, hr in heads):
            continue
        compound_leaf(cv, rng, x, y, rng.uniform(0, 2 * math.pi), ln, rng.uniform(0, 0.22),
                      greens[int(rng.integers(3))] * depth)
    starts = np.sort(rng.uniform(0.12, 0.32, len(heads)))
    for st, k in zip(starts, rng.permutation(len(heads))):
        x, y, rh = heads[k]
        head(cv, rng, x, y, rh, main if rng.random() < 0.65 else alt, st,
             rng.uniform(0.26, 0.36))
    rmean = float(np.mean([hr for _, _, hr in heads]))
    buds, nb = [], int(rng.integers(2, 5))
    for _ in range(400):   # a few buds that have not opened yet, in the gaps
        if len(buds) >= nb:
            break
        x, y = rng.uniform(0.05, 0.95) * w, rng.uniform(0.07, 0.93) * h
        if all(math.hypot(x - hx, y - hy) > hr * 1.02 for hx, hy, hr in heads) and \
                all(math.hypot(x - bx, y - by) > 0.5 * rmean for bx, by in buds):
            buds.append((x, y))
    for x, y in buds:
        hrt, rm = (hexc(c) for c in MORPHS[main])
        closed_bud(cv, rng, x, y, rmean * rng.uniform(0.2, 0.27), BUD, rng.uniform(0.14, 0.34), 0.07, n=5,
                   twist=0.12, peek=mix(hrt, rm, 0.6), open_=rng.uniform(0.1, 0.5), flush=FLUSH, tips=0.4)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.15, 0.8)
    return cv.finish()
