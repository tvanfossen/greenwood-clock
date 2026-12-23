"""Fast diffusion-limited aggregation for the manganese dendrite formations (dendrite.py,
dendagate.py). Chopard, Herrmann & Vicsek (1991, Nature 353, 409): a diffusing reactant
precipitates where it touches the growing aggregate; modelled as DLA (Witten & Sander 1981) with
thousands of walkers moving at once (numpy), half released anywhere in the stone (the reactant
spread through it) and half a little way out from the aggregate (keeping the fronts fed).
Sticking probability below 1 gives denser, bushier dendrites."""

import math

import numpy as np

STEPS = np.array([(1, 0), (-1, 0), (0, 1), (0, -1)], np.int32)
NBR = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))


def grow(rng, gw, gh, seeds, n_target, stick, walkers=16000, near_frac=0.75, r_near=(8, 28),
         max_iter=60000, supply=None, fan=None, fan_spread=0.6):
    """Grow from seed cells [(x, y)] until n_target particles have stuck. Returns (parent, pts):
    parent index per point (-1 for seeds), points in precipitation order.
    Walkers set off from just beyond one tree's current reach (classic DLA, so each tree screens
    its own interior and branches); `supply` weights how often each seed's tree is fed (default
    equal), so every fracture grows rather than the biggest cluster taking everything. `fan`
    (an angle per seed) sets the walkers off mostly on that side of the tree (spread
    `fan_spread` rad), as when the solution comes from one side: plumes instead of discs."""
    grid = np.full((gh, gw), -1, np.int32)
    near = np.zeros((gh, gw), bool)
    pts, parent, root = [], [], []
    pxy = np.zeros((len(seeds) + n_target + walkers, 2), np.int32)   # the points so far, as an array

    def put(x, y, par, r):
        grid[y, x] = len(pts)
        pxy[len(pts)] = (x, y)
        pts.append((x, y))
        parent.append(par)
        root.append(r)
        near[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = True

    for x, y in seeds:
        if 0 <= x < gw and 0 <= y < gh and grid[y, x] < 0:
            put(int(x), int(y), -1, len(pts))
    roots = np.array([i for i in range(len(pts))], np.int32)
    reach = np.zeros(len(pts), np.float32)                 # each tree's reach from its seed
    w = np.ones(len(roots)) if supply is None else np.asarray(supply, np.float64)[:len(roots)]
    w = w / w.sum()
    fan_ang = None if fan is None else np.asarray(fan, np.float64)[:len(roots)]

    cnt = np.zeros(len(roots), np.int64)                   # particles per tree

    def launch(k):
        # a tree boxed in by its neighbours fills compactly (mass ~ R^2, not DLA's R^1.71):
        # starve it rather than paint a solid disc
        dense = (cnt > 60) & (cnt > 0.9 * np.maximum(reach[roots], 1) ** 1.71)
        p = np.where(dense, 0.0, w)
        p = w if p.sum() <= 0 else p / p.sum()
        by_front = rng.random(k) < near_frac
        ri = roots[rng.choice(len(roots), k, p=p)]
        launch.ri = ri
        src = pxy[ri]
        if fan is None:
            a = rng.uniform(0, 2 * math.pi, k)
        else:
            a = fan_ang[ri] + rng.normal(0, fan_spread, k)
        r = reach[ri] + rng.uniform(*r_near, k)
        fx = src[:, 0] + (r * np.cos(a)).astype(np.int32)
        fy = src[:, 1] + (r * np.sin(a)).astype(np.int32)
        off = (fx < 0) | (fy < 0) | (fx >= gw) | (fy >= gh)
        fx = np.where(off, src[:, 0] - (r * np.cos(a)).astype(np.int32), fx)   # off the stone: the other side
        fy = np.where(off, src[:, 1] - (r * np.sin(a)).astype(np.int32), fy)
        off = (fx < 0) | (fy < 0) | (fx >= gw) | (fy >= gh)
        by_front &= ~off            # never clip onto the edge: that fed edge trees from point blank
        x = np.where(by_front, fx, rng.integers(0, gw, k))
        y = np.where(by_front, fy, rng.integers(0, gh, k))
        return x, y

    xs, ys = launch(walkers)
    wroot = launch.ri.copy()                                # the tree each walker was sent to
    age = np.zeros(walkers, np.int32)
    idx = np.arange(walkers)
    n_seed = len(pts)
    for _ in range(max_iter):
        if len(pts) - n_seed >= n_target:
            break
        act = idx < min(walkers, 40 * len(roots) + (len(pts) - n_seed) // 3)   # ramp: young trees stay sparse
        d = STEPS[rng.integers(0, 4, walkers)] * act[:, None]
        px, py = xs, ys
        xs, ys = xs + d[:, 0], ys + d[:, 1]
        out = act & ((xs < 0) | (ys < 0) | (xs >= gw) | (ys >= gh))   # left the stone: lost (no border pile-up)
        cx, cy = np.clip(xs, 0, gw - 1), np.clip(ys, 0, gh - 1)   # waiting walkers may sit off the stone
        solid = act & (grid[cy, cx] >= 0)            # a walker that did not stick cannot pass through
        xs, ys = np.where(solid, px, xs), np.where(solid, py, ys)
        cx, cy = np.clip(xs, 0, gw - 1), np.clip(ys, 0, gh - 1)
        age += act
        hit = act & ~out & near[cy, cx] & (grid[cy, cx] < 0) & (rng.random(walkers) < stick)
        done = np.zeros(walkers, bool)
        for i in np.nonzero(hit)[0]:
            x, y = int(cx[i]), int(cy[i])
            if grid[y, x] >= 0:
                continue
            for dx, dy in NBR:
                xx, yy = x + dx, y + dy
                if 0 <= xx < gw and 0 <= yy < gh and grid[yy, xx] >= 0:
                    par = int(grid[yy, xx])
                    rt = root[par]
                    done[i] = True
                    if rt != wroot[i] and age[i] < 12:
                        break                           # set off inside another tree: set off again
                    put(x, y, par, rt)
                    cnt[rt] += 1
                    sx, sy = pxy[rt]
                    reach[rt] = max(reach[rt], math.hypot(x - sx, y - sy))
                    break
        redo = done | out | (age > 3000)
        k = int(redo.sum())
        if k:
            xs[redo], ys[redo] = launch(k)
            wroot[redo] = launch.ri
            age[redo] = 0
    return parent, pts


def weights(parent):
    """Branch weight per point: how many points hang off it (trunks are heavy)."""
    count = np.ones(len(parent), np.float32)
    for i in range(len(parent) - 1, -1, -1):
        if parent[i] >= 0:
            count[parent[i]] += count[i]
    return count


def distance_to(lines_pts, gw, gh, stride=3):
    """Distance (cells) from every cell to a polyline's points (subsampled)."""
    ys, xs = np.mgrid[0:gh, 0:gw].astype(np.float32)
    d = np.full((gh, gw), np.inf, np.float32)
    for x, y in lines_pts[::stride]:
        d = np.minimum(d, np.hypot(xs - x, ys - y))
    return d


def grow_fronts(rng, gw, gh, lines, n_target, stick, height, walkers=12000, max_iter=40000):
    """Dendrites growing away from fractures (Chopard-Herrmann-Vicsek: the reactant arrives from
    the fracture side): seeds along each fracture; a walker belongs to one fracture and sets off
    just past that fracture's precipitation front (by distance from the fracture), is lost if it
    strays well beyond it, and sticks on touching the aggregate. Each fracture's ferns stop at
    their height (cells). A walker that touches another fracture's tree within a few steps of
    setting off sets off again (no straight bands along a launch contour). Returns (parent, pts)
    and the seed count."""
    grid = np.full((gh, gw), -1, np.int32)
    near = np.zeros((gh, gw), bool)
    pts, parent, root = [], [], []

    def put(x, y, par, r):
        grid[y, x] = len(pts)
        pts.append((x, y))
        parent.append(par)
        root.append(r)
        near[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = True

    nf = len(lines)
    dist = np.stack([distance_to(l, gw, gh) for l in lines])
    for f, l in enumerate(lines):
        k = 0
        while k < len(l):
            x, y = int(l[k][0]), int(l[k][1])
            if 0 <= x < gw and 0 <= y < gh and grid[y, x] < 0:
                put(x, y, -1, f)
            k += int(rng.integers(3, 7))
    n_seed = len(pts)
    front = np.zeros(nf, np.float32)
    band_cache = {}

    def band(f):
        key = (f, int(front[f]))
        if key not in band_cache:
            sel = np.nonzero((dist[f] >= front[f] + 3) & (dist[f] < front[f] + 7) & ~near)
            band_cache[key] = sel
        return band_cache[key]

    def launch(fs):
        xs, ys = np.zeros(len(fs), np.int32), np.zeros(len(fs), np.int32)
        for f in np.unique(fs):
            m = fs == f
            sy, sx = band(f)
            if len(sx) == 0:
                continue
            j = rng.integers(0, len(sx), int(m.sum()))
            xs[m], ys[m] = sx[j], sy[j]
        return xs, ys

    lw = np.array([max(1, len(l)) for l in lines], np.float64)
    lw /= lw.sum()                                    # walkers per fracture follow its length
    fw = rng.choice(nf, walkers, p=lw)
    xs, ys = launch(fw)
    age = np.zeros(walkers, np.int32)
    for _ in range(max_iter):
        if len(pts) - n_seed >= n_target or np.all(front >= height):
            break
        d = STEPS[rng.integers(0, 4, walkers)]
        px, py = xs, ys
        xs, ys = xs + d[:, 0], ys + d[:, 1]
        out = (xs < 0) | (ys < 0) | (xs >= gw) | (ys >= gh)
        xs, ys = np.clip(xs, 0, gw - 1), np.clip(ys, 0, gh - 1)
        solid = grid[ys, xs] >= 0                     # a walker that did not stick cannot pass through
        xs, ys = np.where(solid, px, xs), np.where(solid, py, ys)
        age += 1
        dw = dist[fw, ys, xs]
        stray = dw > front[fw] + 24
        hit = ~out & near[ys, xs] & (grid[ys, xs] < 0) & (rng.random(walkers) < stick)
        done = np.zeros(walkers, bool)
        for i in np.nonzero(hit)[0]:
            x, y = int(xs[i]), int(ys[i])
            for dx, dy in NBR:
                xx, yy = x + dx, y + dy
                if 0 <= xx < gw and 0 <= yy < gh and grid[yy, xx] >= 0:
                    par = int(grid[yy, xx])
                    rt = root[par]
                    if rt != fw[i] and age[i] < 12:
                        done[i] = True          # set off again
                        break
                    if front[rt] < height:
                        put(x, y, par, rt)
                        front[rt] = max(front[rt], dist[rt][y, x])
                    done[i] = True
                    break
        redo = done | out | stray | (age > 4000)
        k = int(redo.sum())
        if k:
            open_ = front < height
            if np.any(open_):
                pw = lw * open_
                fw[redo] = rng.choice(nf, k, p=pw / pw.sum())
            xs[redo], ys[redo] = launch(fw[redo])
            age[redo] = 0
    return parent, pts, n_seed


def precipitate_map(w, h, parent, pts, n_seed, scale, width=(0.6, 0.75), jitter=0.0):
    """Draw every precipitate as a segment to its parent (trunks wider, by branch weight) into a
    w x h map of precipitation times (0..1 by order, inf where none), and spread those times a
    little outward so stains and blurs around the oxide reveal with it. `jitter` (cells) moves each
    point off the lattice a little so fine twigs do not read as stair-steps. Returns (times, spread)."""
    from PIL import Image, ImageDraw

    wt = weights(parent)
    off = np.random.default_rng(len(pts)).uniform(-jitter, jitter, (len(pts), 2))
    q = np.asarray(pts, np.float64) + 0.5 + off
    order = Image.new("I", (w, h), -1)
    draw = ImageDraw.Draw(order)
    for i in range(n_seed, len(pts)):
        p = parent[i]
        x0, y0 = q[p, 0] * scale, q[p, 1] * scale
        x1, y1 = q[i, 0] * scale, q[i, 1] * scale
        wd = max(1, int(scale / 2 * (width[0] + width[1] * math.log1p(wt[i]) ** 0.95)))
        draw.line([(x0, y0), (x1, y1)], fill=i, width=wd)
        draw.ellipse([x1 - wd / 2, y1 - wd / 2, x1 + wd / 2, y1 + wd / 2], fill=i)
    om = np.asarray(order, np.int32)
    t = np.where(om >= 0, (om - n_seed) / max(1, len(pts) - n_seed), np.inf).astype(np.float32)
    h2, w2 = h // 2, w // 2      # spread at half resolution (2x2 earliest), then back up: 4x cheaper
    t2 = t[:h2 * 2, :w2 * 2].reshape(h2, 2, w2, 2).min(axis=(1, 3))
    near = np.repeat(np.repeat(spread_nearest(t2, 1.5 * scale), 2, 0), 2, 1)
    near = np.pad(near, ((0, h - near.shape[0]), (0, w - near.shape[1])), mode="edge")
    return t, np.where(np.isfinite(t), t, near)


def spread_nearest(t, radius):
    """Give every pixel within `radius` of a timed pixel the time of the NEAREST one (jump flooding,
    Rong & Tan 2006), inf beyond. Taking the minimum instead would hand later branches the time of
    any earlier one nearby, in square blocks that show as straight cut-offs mid-reveal."""
    h, w = t.shape
    big = 1 << 20
    ys, xs = np.nonzero(np.isfinite(t))
    sx = np.full((h, w), -big, np.int32)
    sy = np.full((h, w), -big, np.int32)
    sx[ys, xs], sy[ys, xs] = xs, ys
    X = np.arange(w, dtype=np.int64)[None, :]
    Y = np.arange(h, dtype=np.int64)[:, None]
    step = 1 << int(math.ceil(math.log2(max(2, radius))))
    while step >= 1:
        for dy in (-step, 0, step):
            for dx in (-step, 0, step):
                if dx == 0 and dy == 0:
                    continue
                cx, cy = np.full_like(sx, -big), np.full_like(sy, -big)
                ty0, ty1, fy0 = max(0, -dy), min(h, h - dy), max(0, dy)
                tx0, tx1, fx0 = max(0, -dx), min(w, w - dx), max(0, dx)
                cx[ty0:ty1, tx0:tx1] = sx[fy0:fy0 + ty1 - ty0, fx0:fx0 + tx1 - tx0]
                cy[ty0:ty1, tx0:tx1] = sy[fy0:fy0 + ty1 - ty0, fx0:fx0 + tx1 - tx0]
                dc = (X - cx) ** 2 + (Y - cy) ** 2
                dn = (X - sx) ** 2 + (Y - sy) ** 2
                better = dc < dn
                sx, sy = np.where(better, cx, sx), np.where(better, cy, sy)
        step //= 2
    ok = (X - sx) ** 2 + (Y - sy) ** 2 <= radius * radius
    out = np.full((h, w), np.inf, np.float32)
    out[ok] = t[sy[ok], sx[ok]]
    return out
