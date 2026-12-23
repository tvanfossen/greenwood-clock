"""Rhodochrosite: a polished slab cut across a cluster of rhodochrosite stalactites (the classic
Capillitas slices): a few rose-and-white "eyes", each round a small hollow drip canal, and later
bands that wrap the whole cluster in smooth, flowing envelopes, set in dark manganese-oxide
stained host rock.

Growth: each stalactite grew outward from its drip canal (a tube of calcite-group carbonate
thickening ring by ring). The canals form at slightly different times (a random start each) and
their fronts advance at one speed; unlike malachite's impinging spherulites (sharp grain seams),
dripstone layers drape over neighbours, so later layers follow a smooth envelope of all the
fronts: arrival = soft-min_i (t_i + d_i / v) (a log-sum-exp blend of the JMAK fronts, blend width
drawn per render). Bands are rhythmic at Liesegang spacing (Jablczynski: x_(n+1) = x_n (1 + p),
p drawn per render), rose, raspberry, pale pink and milky white, some with a serrated lace front.
The cluster stops short of the frame here and there (the host rock shows round it).
Light: the per-render key light L: a satin sheen across the radial fibres (brightest where they
lie across the light's azimuth) and the polish's broad glare on the light's side.
"""

import math

import numpy as np

from art import SS, Canvas, L, hexc, mix, noise
from malachite import background, field_paint, hash_band, host_rock, smooth_up

# rhodochrosite really comes rose-pink, cherry red (Sweet Home) and salmon / orange-pink (Peru)
TURNS = [0, -14, -30]   # rose pink -> cherry red -> salmon orange-pink
LAST_GBUFFER = None
V = 1.0
CANAL = 5.0 * SS

WHITE, PALE, ROSE, RASP, DEEP = hexc("eadcdc"), hexc("eab4bf"), hexc("d4687f"), hexc("a8384f"), hexc("5e1a2a")


def palette(tone):
    """Band tone 0..1 -> colour: deep raspberry, raspberry, rose, pale pink, milky white."""
    stops = np.stack([DEEP, RASP, ROSE, PALE, WHITE])
    x = np.clip(tone, 0, 1) * 4
    i = np.clip(np.floor(x).astype(np.int32), 0, 3)
    f = (x - i)[..., None]
    return stops[i] + (stops[i + 1] - stops[i]) * f


def canals(rng, w, h):
    """3-6 drip canals spread over the slab (Poisson-disk), each with its own start time."""
    n = int(rng.integers(3, 7))
    pts = []
    for _ in range(400):
        x, y = rng.uniform(0.12, 0.88) * w, rng.uniform(0.15, 0.85) * h
        if all(math.hypot(x - a, y - b) > 0.24 * w for a, b, _ in pts):
            pts.append((x, y, float(rng.uniform(0, 0.05) * w)))
        if len(pts) == n:
            break
    return pts


def bands(a, theta, p, seed, wob, sure):
    """Liesegang band index log(a/c)/log(1+p); some bands' fronts serrated (fine teeth in the
    angle); each band eases into the next; under-pixel bands average out."""
    d = np.maximum(a, CANAL)
    ph = np.log(d / CANAL) / np.log1p(p) + 0.6 * (wob - 0.5)
    band = np.floor(ph)
    teeth = np.abs(((theta / (2 * math.pi)) * (70 + 60 * hash_band(band + 7 * seed))) % 1.0 - 0.5)
    ph = ph + (hash_band(band + 3 * seed) > 0.6) * 0.3 * teeth * sure   # no teeth at the saddles
    band = np.floor(ph)
    f = ph - band

    def tone_of(b):
        v = hash_band(b + 31 * seed)
        v2 = hash_band(np.floor(b / 5.0) + 17 * seed)
        return np.clip(0.12 + 0.82 * (0.65 * v + 0.35 * v2), 0, 1)

    ramp = np.clip((f - 0.72) / 0.28, 0, 1)
    ramp = ramp * ramp * (3 - 2 * ramp)
    tone = tone_of(band) * (1 - ramp) + tone_of(band + 1) * ramp
    fine = np.clip((5.0 - d * p) / 3.0, 0, 1)
    return tone * (1 - fine) + 0.5 * fine


def render(seed=1):
    global LAST_GBUFFER
    cv = Canvas(seed)
    rng = cv.rng
    w, h = cv.w, cv.h
    X, Y = cv.grid(0, 0, w, h)
    # host: grey-brown rock stained black-brown by manganese oxides
    rock, ralb, rnrm = host_rock(rng, cv, X, Y, "140e0d", "4e403a", scale=18)
    background(cv, rock, ralb, rnrm, 0.12)

    pts = canals(rng, w, h)
    warp = noise(rng, w, h, 260 * SS)
    wob = noise(rng, w, h, 36 * SS, 3)
    Xw = X + 50 * SS * (warp - 0.5) + 5 * SS * (wob - 0.5)
    Yw = Y + 50 * SS * (noise(rng, w, h, 260 * SS) - 0.5) + 5 * SS * (wob - 0.5)
    k = rng.uniform(25, 60) * SS
    ds = np.stack([t + np.hypot(Xw - x, Yw - y) / V for x, y, t in pts])
    near = ds.argmin(0)
    lo = ds.min(0)
    arrival = lo - k * np.log(np.exp(-(ds - lo) / k).sum(0))
    del ds
    cx = np.array([q[0] for q in pts], np.float32)[near]
    cy = np.array([q[1] for q in pts], np.float32)[near]
    own = np.hypot(Xw - cx, Yw - cy)                    # distance from the stalactite's own canal
    # band phase: the draped front itself (continuous across the cluster: no grain seams)
    a = np.maximum(arrival - float(min(q[2] for q in pts)), CANAL)
    gy, gx = np.gradient(arrival)
    theta = np.arctan2(gy, gx)                           # fibres run across the front (continuous)
    # where two fronts merge (saddles) the front has no direction: no fibre sheen, no lace there
    sure = np.clip((np.hypot(gx, gy) - 0.45) / 0.35, 0, 1)
    sure = smooth_up(sure[::4, ::4], w, h)
    p = rng.uniform(0.03, 0.055)
    tone = bands(a, theta, p, seed, wob, sure)
    alb = palette(tone)
    alb = alb * (0.9 + 0.12 * noise(rng, w, h, 10 * SS, 2))[..., None]
    # translucency: the milky bands are a little deeper (light goes in), rose ones glow a little
    az = math.atan2(L[1], L[0])
    sheen = np.abs(np.sin(theta - az)) ** 4 * (0.5 + 0.5 * L[2])
    sheen = smooth_up(sheen[::4, ::4], w, h) * np.clip((own - 2 * CANAL) / (40 * SS), 0, 1) * sure
    col = alb * (0.78 + 0.32 * sheen)[..., None] + 0.05 * sheen[..., None]
    # the drip canal: a small hollow, dark inside, its lip catching the light on the far side
    canal = np.clip((CANAL * 1.4 - own) / (1.5 * SS), 0, 1)
    lip = np.clip(1 - np.abs(own - CANAL * 1.4) / (2 * SS), 0, 1)
    facing = -((Xw - cx) * L[0] + (Yw - cy) * L[1]) / np.maximum(own, 1)
    col = col * (1 + 0.25 * lip * facing)[..., None]
    col = mix(col, hexc("1e0c10"), canal * 0.9)
    gx, gy = (0.5 + 0.45 * L[0]) * w, (0.5 + 0.45 * L[1]) * h
    glare = np.exp(-(((X - gx) / (0.45 * w)) ** 2 + ((Y - gy) / (0.4 * h)) ** 2)) * (1 - L[2]) * 0.5
    col = col * (0.88 + 0.12 * L[2]) + 0.08 * glare[..., None]

    # the cluster stops short of the slab's edge in places: the outermost arrivals stay rock,
    # with a dark crust (the stalactite's weathered skin) at the boundary
    stop = float(np.percentile(arrival, rng.uniform(88, 95)))
    cover = np.clip((stop - arrival) / (3 * SS), 0, 1)
    crust = np.clip(1 - (stop - arrival) / (9 * SS), 0, 1) * cover
    col = mix(col, hexc("3a1a1c"), crust * 0.7)
    t0 = float(arrival.min())
    t = np.clip((arrival - t0) / (stop - t0 + 1e-6), 0, 1) * 0.97
    t = np.where(canal > 0.5, 0.0, t)
    nrm = np.dstack([0.08 * np.cos(theta), 0.08 * np.sin(theta), np.ones_like(theta)])
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    field_paint(cv, np.clip(col, 0, 1), t, alpha=cover, alb=alb, nrm=nrm, gloss=0.55)
    LAST_GBUFFER = cv.gbuffer()
    cv.glow(5, 0.08, 0.82)
    return cv.finish()
