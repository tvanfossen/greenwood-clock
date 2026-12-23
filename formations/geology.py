"""Growth models the formations share, each re-run with fresh randomness every render so the
growth pattern (not just the layout) differs visit to visit. Sources (CITATIONS.md):

- Nucleation and growth with impingement (Kolmogorov 1937; Johnson & Mehl 1939; Avrami 1939,
  J. Chem. Phys. 7, 1103): nuclei appear at random places at a constant rate in the
  still-untransformed volume and grow at a constant speed until they meet; each point joins
  whichever grain reaches it first: arrival(x) = min_i (t_i + d_i(x) / v).
- Competitive columnar growth (van der Drift 1967): columns nucleated on a substrate with random
  axes grow at one speed along their axes; a column whose tip runs into another stops, so the
  survivors are those nearly normal to the substrate.
- Liesegang banding (Jablczynski 1923, spacing law): successive band positions form a geometric
  series, x_(n+1) / x_n -> 1 + p (p the spacing coefficient, typically 0.05-0.4).
- Diffusion-limited aggregation (Witten & Sander 1981, PRL 47, 1400): random walkers stick on
  touching the cluster, growing branched dendrites.
- Hopper growth (Bollada, Jimack & Mullis 2023): edges and corners advance faster than face
  centres, leaving stepped, sunken faces.
- Precious opal's play of colour (Sanders 1964, Nature 204, 1151): ordered silica spheres
  diffract light; a domain of lattice spacing d reflects wavelength lambda = 2 d n_eff cos(theta)
  (theta between the lattice-plane normal and the bisector of light and view), so its colour
  depends on the light's direction.
"""

import math

import numpy as np


def poisson_nuclei(rng, rate, duration, w, h, free=None):
    """Nuclei at a constant rate over [0, duration) at uniform places (JMAK). With free(x, y, t)
    -> bool, a nucleus only forms where the area is still untransformed at its time."""
    n = rng.poisson(rate * duration)
    out = []
    for t in np.sort(rng.uniform(0, duration, n)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        if free is None or free(x, y, t):
            out.append((x, y, float(t)))
    return out


def impinge(X, Y, nuclei, v, gauge=None):
    """Arrival time and owner per pixel: min over nuclei of t_i + d_i / v. gauge(i, X, Y) may
    replace the Euclidean distance with a crystal's own shape (a polygon's gauge times its
    in-radius), so faceted grains grow as their shapes."""
    best = np.full(X.shape, np.inf, np.float32)
    owner = np.full(X.shape, -1, np.int32)
    for i, (x, y, t) in enumerate(nuclei):
        d = gauge(i, X, Y) if gauge else np.hypot(X - x, Y - y)
        a = t + d / v
        m = a < best
        best[m], owner[m] = a[m], i
    return best, owner


def first_free(nuclei, v, x, y, t):
    """Whether (x, y) is still untransformed at time t, given earlier circular grains."""
    return all(t < tn + math.hypot(x - xn, y - yn) / v for xn, yn, tn in nuclei)


def liesegang(x0, p, x_max, jitter=0.0, rng=None):
    """Band positions from x0 outward by the spacing law, x_(n+1) = x_n (1 + p) (+ jitter)."""
    xs, x = [], x0
    while x < x_max:
        xs.append(x)
        k = 1 + p * (1 + (rng.uniform(-jitter, jitter) if rng is not None and jitter else 0))
        x *= k
    return xs


def van_der_drift(rng, bases, normals, speed, width, t_max, tilt_sd=0.6, blockers=None, dt=None):
    """Columns from bases (N x 2) with axes tilted from their normals (N x 2) by N(0, tilt_sd);
    each grows at `speed` until its tip comes within half a width of another column's body (or
    blockers(x, y) is true, or t_max). Returns per column: axis (ux, uy), final length, the time
    it stopped. Pure geometry: the survivors end up the near-normal ones."""
    n = len(bases)
    tilt = rng.normal(0, tilt_sd, n)
    c, s = np.cos(tilt), np.sin(tilt)
    nx, ny = normals[:, 0], normals[:, 1]
    ux, uy = nx * c - ny * s, nx * s + ny * c
    length = np.zeros(n)
    alive = np.ones(n, bool)
    stop = np.full(n, t_max)
    dt = dt or (width / speed) * 0.25
    t = 0.0
    bx, by = bases[:, 0], bases[:, 1]
    while alive.any() and t < t_max:
        t += dt
        length[alive] += speed * dt
        tx, ty = bx + ux * length, by + uy * length
        for i in np.flatnonzero(alive):
            # distance from i's tip to every other column's segment
            px, py = tx[i] - bx, ty[i] - by
            proj = np.clip(px * ux + py * uy, 0, length)
            dx, dy = px - proj * ux, py - proj * uy
            d = np.hypot(dx, dy)
            d[i] = np.inf
            hit = (d < width * 0.5) & (proj > width * 0.5)
            if hit.any() or (blockers is not None and blockers(tx[i], ty[i])):
                alive[i] = False
                stop[i] = t
    return np.stack([ux, uy], 1), length, stop, tilt


def dla(rng, seeds, w, h, n_particles, stick=1.0, step=1):
    """Diffusion-limited aggregation on a w x h grid from seed cells (list of (x, y)). Walkers
    are launched near the cluster and stick when touching it. Returns (grid of arrival order,
    -1 empty; parent index per order; list of (x, y))."""
    grid = np.full((h, w), -1, np.int32)
    pts, parent = [], []
    for sx, sy in seeds:
        grid[sy, sx] = len(pts)
        pts.append((sx, sy))
        parent.append(-1)
    nbr = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))
    for _ in range(n_particles):
        ax, ay = pts[rng.integers(len(pts))]
        r = rng.uniform(6, 18)
        a = rng.uniform(0, 2 * math.pi)
        x, y = int(ax + r * math.cos(a)), int(ay + r * math.sin(a))
        for _ in range(4000):
            x = min(w - 1, max(0, x + int(rng.integers(-step, step + 1))))
            y = min(h - 1, max(0, y + int(rng.integers(-step, step + 1))))
            if grid[y, x] >= 0:
                break
            hit = -1
            for dx, dy in nbr:
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h and grid[yy, xx] >= 0:
                    hit = grid[yy, xx]
                    break
            if hit >= 0 and rng.random() < stick:
                grid[y, x] = len(pts)
                pts.append((x, y))
                parent.append(int(hit))
                break
    return grid, parent, pts


def opal_rgb(spacing_nm, n_eff, cos_theta, sharp=8.0):
    """Sanders (1964): the colour a domain of sphere spacing d reflects at angle theta: the
    first-order Bragg wavelength lambda = 2 d n_eff cos(theta), seen through three channel
    sensitivities (a narrow spectral line, so it is vivid). Returns RGB 0..1 (black when the
    wavelength falls outside the visible)."""
    lam = 2.0 * spacing_nm * n_eff * np.clip(cos_theta, 0, 1)
    chans = ((600.0, 40.0), (550.0, 40.0), (450.0, 30.0))
    rgb = np.stack([np.exp(-0.5 * ((lam - mu) / sg) ** 2) for mu, sg in chans], -1)
    vis = np.clip((lam - 380) / 20, 0, 1) * np.clip((720 - lam) / 20, 0, 1)
    return np.clip(rgb * 1.25, 0, 1) * vis[..., None] ** (1 / sharp)
