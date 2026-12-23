"""Noise-reduced diffusion-limited aggregation on a hexagonal lattice, for frost ferns.

Witten & Sander (1981) DLA: walkers diffuse until they touch the cluster and stick. Two changes make
the branches ice-like (Nittmann & Stanley 1986, "Non-deterministic approach to anisotropic growth
patterns with continuously tunable morphology"): the lattice is hexagonal, so the six neighbour
directions carry ice's six-fold anisotropy, and noise reduction: a perimeter site only joins the
cluster after it has been touched m times, which averages out the walk noise so arms grow straight
along the lattice directions with regular side branches at 60 degrees.

Walkers are stepped together (numpy), launched uniformly over the free pane (water vapour over the
glass), and relaunched after each touch."""

import math

import numpy as np

HEX = np.array([(1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1)], np.int32)


class HexPane:
    """A hexagonal lattice laid over a w x h pane, rotated by ang, cell spacing s (px)."""

    def __init__(self, w, h, s, ang):
        self.w, self.h, self.s, self.ang = w, h, s, ang
        n = int(math.hypot(w, h) / s * 1.25) + 4
        self.n = n
        q, r = np.meshgrid(np.arange(n) - n // 2, np.arange(n) - n // 2)
        x, y = self.to_xy(q, r)
        self.valid = (x >= -s) & (x <= w + s) & (y >= -s) & (y <= h + s)
        self.valid[0, :] = self.valid[-1, :] = self.valid[:, 0] = self.valid[:, -1] = False

    def to_xy(self, q, r):
        """Lattice (axial q, r about the pane centre) to pane pixels."""
        u, v = (q + 0.5 * r) * self.s, r * self.s * math.sqrt(3) / 2
        ca, sa = math.cos(self.ang), math.sin(self.ang)
        return self.w / 2 + u * ca - v * sa, self.h / 2 + u * sa + v * ca

    def to_qr(self, x, y):
        """Pane pixels to the nearest lattice cell (storage indices)."""
        ca, sa = math.cos(self.ang), math.sin(self.ang)
        dx, dy = x - self.w / 2, y - self.h / 2
        u, v = dx * ca + dy * sa, -dx * sa + dy * ca
        r = v / (self.s * math.sqrt(3) / 2)
        q = u / self.s - 0.5 * r
        return int(round(q)) + self.n // 2, int(round(r)) + self.n // 2

    def cell_xy(self, qi, ri):
        return self.to_xy(np.asarray(qi) - self.n // 2, np.asarray(ri) - self.n // 2)


def grow(rng, pane, seeds, sites, m=12, walkers=6000, max_steps=20000, launch_r=22):
    """Grow from seed cells (storage (qi, ri)) until `sites` cells have joined. Returns (order
    array of joined cells as (qi, ri), parent index per cell)."""
    n = pane.n
    occ = np.full((n, n), -1, np.int32)
    hits = np.zeros((n, n), np.int16)
    adj = np.zeros((n, n), bool)
    cells, parent = [], []

    def join(qi, ri, par):
        occ[ri, qi] = len(cells)
        cells.append((qi, ri))
        parent.append(par)
        for dq, dr in HEX:
            a, b = qi + dq, ri + dr
            if 0 <= a < n and 0 <= b < n and occ[b, a] < 0 and pane.valid[b, a]:
                adj[b, a] = True
        adj[ri, qi] = False

    for qi, ri in seeds:
        if pane.valid[ri, qi] and occ[ri, qi] < 0:
            join(qi, ri, -1)
    free_q, free_r = np.nonzero(pane.valid.T)

    def launch(k):
        """Walkers start on a ring a little way out from a random cluster cell (the usual DLA
        launch: far enough to be screened by the arms, near enough not to wander for ages)."""
        cq = np.array([c[0] for c in cells], np.int32)
        cr = np.array([c[1] for c in cells], np.int32)
        # vapour reaches the advancing tips first (the arms screen the interior): launch near
        # the newest cells, so fronds run out along their stems instead of filling in
        i = np.minimum((len(cq) * rng.random(k) ** 0.18).astype(np.int64), len(cq) - 1)
        rad = rng.uniform(launch_r * 0.6, launch_r, k)
        ang = rng.uniform(0, 2 * math.pi, k)
        dr = np.round(rad * np.sin(ang) * 2 / math.sqrt(3)).astype(np.int32)
        dq = np.round(rad * np.cos(ang) - dr / 2).astype(np.int32)
        q, r = np.clip(cq[i] + dq, 1, n - 2), np.clip(cr[i] + dr, 1, n - 2)
        bad = ~pane.valid[r, q] | (occ[r, q] >= 0)
        if bad.any():
            j = rng.integers(0, len(free_q), int(bad.sum()))
            q[bad], r[bad] = free_q[j], free_r[j]
        return q, r

    wq, wr = launch(walkers)
    age = np.zeros(walkers, np.int32)
    for _ in range(max_steps):
        if len(cells) >= sites:
            break
        d = HEX[rng.integers(0, 6, walkers)]
        nq, nr = wq + d[:, 0], wr + d[:, 1]
        ok = pane.valid[nr, nq] & (occ[nr, nq] < 0)
        wq, wr = np.where(ok, nq, wq), np.where(ok, nr, wr)
        age += 1
        touch = adj[wr, wq]
        if touch.any():
            tq, tr = wq[touch], wr[touch]
            np.add.at(hits, (tr, tq), 1)
            ready = np.unique(np.stack([tq, tr], 1)[hits[tr, tq] >= m], axis=0)
            for qi, ri in ready:
                if occ[ri, qi] >= 0:
                    continue
                nb = [occ[ri + dr, qi + dq] for dq, dr in HEX if occ[ri + dr, qi + dq] >= 0]
                join(int(qi), int(ri), int(min(nb)))     # hangs off the oldest neighbour (the stem)
        redo = touch | (occ[wr, wq] >= 0) | (age > 4 * launch_r * launch_r)
        if redo.any():
            lq, lr = launch(int(redo.sum()))
            wq[redo], wr[redo] = lq, lr
            age[redo] = 0
    return np.array(cells, np.int32), np.array(parent, np.int32)
