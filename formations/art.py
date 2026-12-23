"""Crystal look-dev: shared painting kit (supersampled float RGBA canvas, shaded polygons, noise,
glow) plus two maps beside the colours:
  t: when each pixel crystallises (0..1 of the growth; the reveal follows it),
  m: how much each pixel takes part in a burst's colour shift (1 crystal, 0 rock/matrix).
A formation module defines render(seed) -> canvas.finish(), and TURNS: three hue turns (degrees,
the first 0) its colour shifts step through. Everything is opaque, edge to edge, on black.

A crystal is identified by the time function its polygons are painted with: give every polygon of
one crystal the SAME t callable (e.g. one silhouette() per crystal), and different crystals
different ones. A formation that paints a background first (rock, sky, glass) calls cv.base() once it is done. The
background then shows on its own first, and every pixel the crystals change afterwards (shadows,
glow, edge lines, sparkles included) waits for the nearest crystal's own time, so nothing of a
crystal shows before the crystal does."""

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H, SS = 1024, 600, 2
DEPTH = 4   # crystals remembered under the top one (overlaps deeper than this show the background)
TOUCH = 1e-3   # alpha above which a paint counts as touching a pixel (soft fringes included, else they tint early)
L = np.array([-0.42, -0.58, 0.70])
L = L / np.linalg.norm(L)   # the key light; each Canvas re-aims it IN PLACE (modules keep this array)


def half_vector():
    """The half-vector between the current light and the viewer (straight ahead)."""
    h = L + np.array([0.0, 0.0, 1.0])
    return h / np.linalg.norm(h)


class Canvas:
    def __init__(self, seed):
        self.w, self.h = W * SS, H * SS
        self.rgb = np.zeros((self.h, self.w, 3), np.float32)
        self.a = np.zeros((self.h, self.w), np.float32)
        self.t = np.full((self.h, self.w), 2.0, np.float32)  # 2: never (stays clear)
        self.m = np.ones((self.h, self.w), np.float32)        # colour-shift weight
        self.tc = np.full((self.h, self.w), np.inf, np.float32)  # crystal times (after base())
        self.cid = np.full((self.h, self.w), -1, np.int32)        # which crystal is on top
        self._crystals = {}   # a crystal is identified by its time function (kept alive here)
        self.b_rgb = None                                     # the background snapshot
        # surface data for live relighting: unlit colour, surface normal, gloss (0..1)
        self.alb = np.zeros((self.h, self.w, 3), np.float32)
        self.nrm = np.zeros((self.h, self.w, 3), np.float32)
        self.nrm[..., 2] = 1.0
        self.gl = np.zeros((self.h, self.w), np.float32)
        self.u_rgb = None   # [DEPTH]: what lay under the top crystal, then under that one, ...
        self.tu = [np.full((self.h, self.w), np.inf, np.float32) for _ in range(DEPTH)]  # their times
        self.rng = np.random.default_rng(seed)
        # a fresh light for every render: any direction around, 35-65 degrees above the stone
        az, el = self.rng.uniform(0, 2 * np.pi), self.rng.uniform(0.61, 1.13)
        L[:] = (np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el))

    def grid(self, x0, y0, x1, y1):
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        return xs + 0.5, ys + 0.5

    def poly(self, pts, shade, t=None, feather=0, shift=1.0):
        """Fill polygon pts (canvas coords, already x SS) with shade(X, Y) -> (rgb, alpha)."""
        pts = [(float(x), float(y)) for x, y in pts]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0 = max(0, int(min(xs)) - 2), max(0, int(min(ys)) - 2)
        x1, y1 = min(self.w, int(max(xs)) + 3), min(self.h, int(max(ys)) + 3)
        if x1 <= x0 or y1 <= y0:
            return
        m = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
        if feather:
            m = m.filter(ImageFilter.GaussianBlur(feather))
        self.paint(x0, y0, x1, y1, np.asarray(m, np.float32) / 255.0, shade, t, shift)

    def paint(self, x0, y0, x1, y1, mask, shade, t=None, shift=1.0):
        X, Y = self.grid(x0, y0, x1, y1)
        out = shade(X, Y)
        rgb, a = out[0], out[1]
        if len(out) == 5:   # (rgb, alpha, albedo, normal, gloss): surface data for live relighting
            al = mask * np.broadcast_to(np.asarray(a, np.float32), mask.shape)
            for buf, val in ((self.alb, out[2]), (self.nrm, out[3])):
                v = np.broadcast_to(np.asarray(val, np.float32), mask.shape + (3,))
                cb = buf[y0:y1, x0:x1]
                cb[:] = v * al[..., None] + cb * (1 - al[..., None])
            gv = np.broadcast_to(np.asarray(out[4], np.float32), mask.shape)
            cg = self.gl[y0:y1, x0:x1]
            cg[:] = gv * al + cg * (1 - al)
        rgb = np.broadcast_to(np.asarray(rgb, np.float32), mask.shape + (3,))
        alpha = mask * np.broadcast_to(np.asarray(a, np.float32), mask.shape)
        cr, ca = self.rgb[y0:y1, x0:x1], self.a[y0:y1, x0:x1]
        if t is not None and self.b_rgb is not None:   # covering another crystal: keep it as the under layer
            key = id(t) if callable(t) else ("value", float(t))
            if key not in self._crystals:
                self._crystals[key] = (len(self._crystals), t)
            me = self._crystals[key][0]
            cc0, ci0 = self.tc[y0:y1, x0:x1], self.cid[y0:y1, x0:x1]
            over = (alpha > TOUCH) & (ci0 >= 0) & (ci0 != me)   # another crystal is being covered
            # Keep only crystals that can ever be seen: one under the top shows only if it arrives
            # before everything above it, so the stack's times fall strictly going down.
            tv0 = np.broadcast_to(np.asarray(t(X, Y) if callable(t) else t, np.float32), mask.shape)
            us = [u[y0:y1, x0:x1] for u in self.u_rgb]
            ts = [tt[y0:y1, x0:x1] for tt in self.tu]
            push = over & (cc0 < tv0)        # the old top shows before the new one arrives
            for k in range(DEPTH - 1, 0, -1):
                us[k][push], ts[k][push] = us[k - 1][push], ts[k - 1][push]
            us[0][push], ts[0][push] = cr[push], cc0[push]
            hide = over & ~push              # the old top never shows; drop buried ones that arrive later
            for _ in range(DEPTH):
                drop = hide & (ts[0] >= tv0)
                if not drop.any():
                    break
                for k in range(DEPTH - 1):
                    us[k][drop], ts[k][drop] = us[k + 1][drop], ts[k + 1][drop]
                ts[DEPTH - 1][drop] = np.inf
        cr[:] = rgb * alpha[..., None] + cr * (1 - alpha[..., None])
        ca[:] = alpha + ca * (1 - alpha)
        cm = self.m[y0:y1, x0:x1]
        cm[:] = shift * alpha + cm * (1 - alpha)
        if t is not None:
            tv = np.broadcast_to(np.asarray(t(X, Y) if callable(t) else t, np.float32), mask.shape)
            ct = self.t[y0:y1, x0:x1]
            ct[:] = np.where(alpha > 0.35, tv, ct)
            cc = self.tc[y0:y1, x0:x1]
            cc[:] = np.where(alpha > TOUCH, tv, cc)   # any pixel a crystal touches waits for it
            if self.b_rgb is not None:
                ci = self.cid[y0:y1, x0:x1]
                ci[:] = np.where(alpha > TOUCH, self._crystals[key][0], ci)

    def base(self):
        """The background is done: snapshot it (its colours and times)."""
        self.b_rgb, self.b_t = self.rgb.copy(), self.t.copy()
        self.m[:] = 0.0   # the background never takes part in a burst: only the subject recolours
        self.u_rgb = [self.rgb.copy() for _ in range(DEPTH)]
        self.tc[:] = np.inf
        self.cid[:] = -1
        for k in range(DEPTH):
            self.tu[k][:] = np.inf

    def glow(self, radius, gain, threshold=0.6):
        """Bloom: blur what is bright and add it back."""
        lum = self.rgb.mean(axis=2) * self.a
        bright = np.clip((lum - threshold) / (1 - threshold), 0, 1)[..., None] * self.rgb
        img = Image.fromarray((np.clip(bright, 0, 1) * 255).astype(np.uint8))
        b = np.asarray(img.filter(ImageFilter.GaussianBlur(radius * SS)), np.float32) / 255.0
        self.rgb = np.clip(self.rgb + gain * b, 0, 1)
        self.a = np.clip(self.a + gain * b.mean(axis=2), 0, 1)

    def sparkle(self, x, y, size, color=(1, 1, 1), strength=1.0):
        """Baked sparkles are off: the player draws moving glints instead (baked cross arms showed
        as straight lines while a crystal was being revealed). Kept so formations still call it."""
        return
        r = int(size * 3)
        x0, y0, x1, y1 = int(x - r), int(y - r), int(x + r), int(y + r)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(self.w, x1), min(self.h, y1)
        if x1 <= x0 or y1 <= y0:
            return
        X, Y = self.grid(x0, y0, x1, y1)
        dx, dy = np.abs(X - x) / size, np.abs(Y - y) / size
        arms = np.exp(-dx * 0.9) * np.exp(-dy * 14) + np.exp(-dy * 0.9) * np.exp(-dx * 14)
        halo = np.exp(-(dx * dx + dy * dy) * 1.2)
        k = np.clip(strength * (0.8 * arms + 0.7 * halo), 0, 1)
        c = np.asarray(color, np.float32)
        self.rgb[y0:y1, x0:x1] = self.rgb[y0:y1, x0:x1] * (1 - k[..., None]) + c * k[..., None]
        self.a[y0:y1, x0:x1] = np.maximum(self.a[y0:y1, x0:x1], k)

    def gbuffer(self):
        """The surface data at display size: albedo RGB uint8, normal RGB uint8 (n*0.5+0.5), gloss uint8."""
        alb = self.alb.reshape(H, SS, W, SS, 3).mean(axis=(1, 3))
        n = self.nrm.reshape(H, SS, W, SS, 3).mean(axis=(1, 3))
        n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
        g = self.gl.reshape(H, SS, W, SS).mean(axis=(1, 3))
        q = lambda v: (np.clip(v, 0, 1) * 255 + 0.5).astype(np.uint8)
        return q(alb), q(n * 0.5 + 0.5), q(g)

    def finish(self):
        """Downsample to the display. Returns (final RGBA uint8, final time, shift map, background
        RGB, background time, [under RGB x2], [under time x2]). A pixel shows final from its final
        time, else the first under layer (the crystals its top crystal covers) from its time, else
        the second (one crystal further down), else the
        background from its background time, else black. Times are 0..1 (2 or 9 = never)."""
        rgba = np.dstack([self.rgb, self.a])
        small = rgba.reshape(H, SS, W, SS, 4).mean(axis=(1, 3))
        t = self.t.reshape(H, SS, W, SS).min(axis=(1, 3))
        m = self.m.reshape(H, SS, W, SS).mean(axis=(1, 3))
        final = (np.clip(small, 0, 1) * 255).astype(np.uint8)
        if self.b_rgb is None:
            none, black = np.full_like(t, 9.0), np.zeros((H, W, 3), np.uint8)
            return final, t, m, black, t, [black] * (DEPTH + 1), [none] * (DEPTH + 1)
        b = self.b_rgb.reshape(H, SS, W, SS, 3).mean(axis=(1, 3))
        tb = self.b_t.reshape(H, SS, W, SS).min(axis=(1, 3))
        tc = self.tc.reshape(H, SS, W, SS).min(axis=(1, 3))
        near = tc.copy()   # each pixel takes the time of the nearest crystal pixel (filled outward)
        for _ in range(64):
            cand = np.full_like(near, np.inf)
            cand[1:] = np.minimum(cand[1:], near[:-1])
            cand[:-1] = np.minimum(cand[:-1], near[1:])
            cand[:, 1:] = np.minimum(cand[:, 1:], near[:, :-1])
            cand[:, :-1] = np.minimum(cand[:, :-1], near[:, 1:])
            cand[1:, 1:] = np.minimum(cand[1:, 1:], near[:-1, :-1])
            cand[:-1, :-1] = np.minimum(cand[:-1, :-1], near[1:, 1:])
            cand[1:, :-1] = np.minimum(cand[1:, :-1], near[:-1, 1:])
            cand[:-1, 1:] = np.minimum(cand[:-1, 1:], near[1:, :-1])
            near = np.where(np.isinf(near), cand, near)
        changed = np.abs(small[..., :3] - b).sum(axis=2) > 0.004
        # the anti-aliased final shows once EVERY crystal touching the pixel has arrived
        blk = self.tc.reshape(H, SS, W, SS)
        last = np.where(np.isfinite(blk), blk, -np.inf).max(axis=(1, 3))
        own = np.where(np.isfinite(last), last, near)
        tf = np.where(changed & np.isfinite(own), np.maximum(own, tb), tb)
        # before that, the representative subpixel's own top crystal, then what lies under it
        r = SS // 2
        top_t = self.tc[r::SS, r::SS]
        us = [(np.clip(self.rgb[r::SS, r::SS], 0, 1) * 255).astype(np.uint8)]
        tus = [np.where(np.isfinite(top_t) & (top_t < tf), np.maximum(top_t, tb), 9.0).astype(np.float32)]
        for k in range(DEPTH):
            u = self.u_rgb[k][SS // 2::SS, SS // 2::SS]   # one representative subpixel: a consistent stack
            tu = self.tu[k][SS // 2::SS, SS // 2::SS]
            tus.append(np.where(np.isfinite(tu) & (tu < tf), np.maximum(tu, tb), 9.0).astype(np.float32))
            us.append((np.clip(u, 0, 1) * 255).astype(np.uint8))
        return (final, tf.astype(np.float32), m, (np.clip(b, 0, 1) * 255).astype(np.uint8), tb, us, tus)


def noise(rng, w, h, scale, octaves=4):
    """Fractal value noise in 0..1 at canvas size (w, h); scale = the largest feature (px)."""
    out = np.zeros((h, w), np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        s = max(2, int(scale / (2**o)))
        g = rng.random((h // s + 2, w // s + 2)).astype(np.float32)
        img = Image.fromarray((g * 255).astype(np.uint8)).resize(
            ((w // s + 2) * s, (h // s + 2) * s), Image.BICUBIC
        )
        out += amp * np.asarray(img, np.float32)[:h, :w] / 255.0
        total += amp
        amp *= 0.5
    return out / total


def lit(n):
    """Lambert + a little ambient for a unit normal (array or vector)."""
    n = np.asarray(n, np.float32)
    n = n / np.linalg.norm(n)
    return 0.25 + 0.75 * max(0.0, float(n @ L))


def spec(n, power=40):
    n = np.asarray(n, np.float32)
    n = n / np.linalg.norm(n)
    h = L + np.array([0, 0, 1.0])
    h = h / np.linalg.norm(h)
    return max(0.0, float(n @ h)) ** power


def mix(a, b, t):
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    t = np.asarray(t, np.float32)
    return a + (b - a) * (t[..., None] if t.ndim else t)


def hexc(s):
    s = s.lstrip("#")
    return np.array([int(s[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def composite(rgba, bg_path, out_path):
    bg = Image.open(bg_path).convert("RGB").resize((W, H))
    fg = Image.fromarray(rgba, "RGBA")
    bg.paste(fg, (0, 0), fg)
    bg.save(out_path)


def hull(p):
    """Convex hull of points p (N x 2), counter-clockwise (monotone chain)."""
    p = p[np.lexsort((p[:, 1], p[:, 0]))]

    def half(pts):
        out = []
        for q in pts:
            while len(out) >= 2 and np.cross(out[-1] - out[-2], q - out[-2]) <= 0:
                out.pop()
            out.append(q)
        return out

    lo, up = half(p), half(p[::-1])
    return np.array(lo[:-1] + up[:-1])


def organ(bx, by, tx, ty, t0, span, width=None):
    """Reveal times for an organ (petal, leaf, sepal, stem, floret) that grows OUT FROM ITS BASE
    (bx, by) toward its tip (tx, ty): a pixel appears when the growth front, sweeping along the
    base->tip axis, reaches its projection; with `width` (canvas px) the front is also rounded so
    the organ's flanks follow a little behind its midline. Pixels behind the base get t0, past the
    tip t0 + span (and later for shadow/glow beyond it). Use instead of silhouette() for anything
    living: a petal unfurls from where it joins the flower, it does not inflate from its middle.
    A bud is its own earlier organ (painted first, small, closed); the open petals painted over it
    later cover it, so the reveal reads sprout -> bud -> flower."""
    ax, ay = tx - bx, ty - by
    ln = max(float(np.hypot(ax, ay)), 1e-6)
    ux, uy = ax / ln, ay / ln

    def t(X, Y):
        along = ((X - bx) * ux + (Y - by) * uy) / ln
        g = np.clip(along, 0.0, None)
        if width:
            side = np.abs(-(X - bx) * uy + (Y - by) * ux) / float(width)
            g = g + 0.25 * side * side
        return (t0 + span * g).astype(np.float32)

    return t


def silhouette(pts, cx, cy, t0, span):
    """Reveal times for a crystal growing as its own outline: the convex hull of pts (canvas
    coords) scaled about its seed (cx, cy), from a point at t0 to full size at t0 + span. Pixels
    outside the outline (its shadow, glow) get proportionally later times. Returns t(X, Y)."""
    p = hull(np.asarray(pts, np.float64))
    c = np.array([cx, cy])
    # hull edges' outward normals and their distance from the seed (a convex outline is assumed)
    edges = []
    for i in range(len(p)):
        a, b = p[i], p[(i + 1) % len(p)]
        n = np.array([b[1] - a[1], -(b[0] - a[0])])
        ln = np.hypot(*n)
        if ln < 1e-6:
            continue
        n /= ln
        d = float((a - c) @ n)
        if d < 0:
            n, d = -n, -d
        if d > 1e-3:
            edges.append((n, d))

    def t(X, Y):
        g = np.zeros_like(X, dtype=np.float32)
        for n, d in edges:
            g = np.maximum(g, ((X - cx) * n[0] + (Y - cy) * n[1]) / d)
        return t0 + span * g

    return t
