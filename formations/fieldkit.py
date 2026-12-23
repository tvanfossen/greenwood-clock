"""Helpers for the light-angle stones (opal, labradorite) and thunder egg: float blur, a smooth
orientation field, domain offsets feathered across boundaries, and a jittered-grid cell texture."""

import numpy as np

from art import SS, noise


def blur(a, r):
    """Box blur, three passes (close to Gaussian), radius r px, any float array (H, W[, C])."""
    r = max(1, int(r))
    out = a.astype(np.float32)
    for axis in (0, 1):
        for _ in range(3):
            c = np.cumsum(np.pad(out, [(r + 1, r) if k == axis else (0, 0) for k in range(out.ndim)], mode="edge"), axis=axis)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[axis]), axis=axis)
            lo = np.take(c, np.arange(0, c.shape[axis] - 2 * r - 1), axis=axis)
            out = (hi - lo) / (2 * r + 1)
    return out


def orientation(rng, w, h, base, amp, scales=(420, 190, 90)):
    """A smooth lattice-normal field: base (unit 3-vector) bent by a few smooth noise octaves."""
    bx = np.zeros((h, w), np.float32)
    by = np.zeros((h, w), np.float32)
    k = 1.0
    for s in scales:
        bx += k * (noise(rng, w, h, s * SS, 2) - 0.5)
        by += k * (noise(rng, w, h, s * SS, 2) - 0.5)
        k *= 0.5
    nx, ny, nz = base[0] + amp * bx, base[1] + amp * by, np.full((h, w), base[2], np.float32)
    nl = np.sqrt(nx * nx + ny * ny + nz * nz)
    return nx / nl, ny / nl, nz / nl


def feathered(values, owner, r):
    """A per-domain value (n,) or (n, k) spread over its pixels, softened across boundaries."""
    v = values[owner]
    return blur(v, r)


def cells(rng, X, Y, size):
    """Jittered-grid Voronoi: owner cell centre (cx, cy) per pixel and nearest/second distances."""
    c = size
    h, w = X.shape
    gw, gh = w // c + 3, h // c + 3
    jx = (np.arange(gw)[None, :] + rng.uniform(0.1, 0.9, (gh, gw))) * c - c
    jy = (np.arange(gh)[:, None] + rng.uniform(0.1, 0.9, (gh, gw))) * c - c
    ix, iy = ((X + c) // c).astype(np.int32), ((Y + c) // c).astype(np.int32)
    d1 = np.full(X.shape, 1e12, np.float32)
    d2 = np.full(X.shape, 1e12, np.float32)
    ox = np.zeros(X.shape, np.float32)
    oy = np.zeros(X.shape, np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            gx, gy = np.clip(ix + dx, 0, gw - 1), np.clip(iy + dy, 0, gh - 1)
            px, py = jx[gy, gx], jy[gy, gx]
            d = (X - px) ** 2 + (Y - py) ** 2
            closer = d < d1
            d2 = np.where(closer, d1, np.minimum(d2, d))
            ox, oy = np.where(closer, px, ox), np.where(closer, py, oy)
            d1 = np.where(closer, d, d1)
    return ox, oy, np.sqrt(d1), np.sqrt(d2)
