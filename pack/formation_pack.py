## @file formation_pack.py
## @brief Host tool: pack painted formations into the clock's formation streams (.fms).
## @version 1
"""Pack painted formations into formation streams (.fms) for the clock's player.

A formation is painted offline (the look-dev renderer writes, per render: the final image, the
background, five under-layers and their reveal times). The clock cannot hold all of that, so
this replays the reveal on the host at each of the 255 painted time levels and keeps only the
pixels whose colour changes, sorted by time: the clock streams those events from SD and writes
just what changes (format: components/display_fsm/include/formation_stream.h). The finished
formation is also stored in each of its colour variants (the hue turns a burst sweeps in).

Usage: formation_pack.py SRC_DIR OUT_DIR [--seed N] [--only key,key]
SRC_DIR holds <key>_<seed>_*.{jpg,png} and formations.json ([{key, label, turns}]).
"""

import argparse
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

BUCKETS = 255
NEVER = 10_000
LAYERS = 5


## @brief One render file as an int array.
## @version 1
## @utility
def load(src, tag, suffix):
    return np.asarray(Image.open(src / f"{tag}{suffix}").convert("RGB"), np.int32)


## @brief Stored time bytes (255 first .. 1 last, 0 never) as bucket numbers (0 first .. 254 last).
## @version 1
## @utility
def buckets(v):
    return np.where(v == 0, NEVER, 255 - v)


## @brief RGB888 array -> RGB565 uint16.
## @version 1
## @utility
def to565(rgb):
    r, g, b = rgb[..., 0] >> 3, rgb[..., 1] >> 2, rgb[..., 2] >> 3
    return ((r << 11) | (g << 5) | b).astype(np.uint16)


## @brief The layers (RGB565, flat) and their bucket times, in the player's priority order:
## final, under-layers 0..4, background. Plus the colour-shift weight and the final RGB.
## @version 1
## @utility
def read_render(src, tag):
    final, base = load(src, tag, "_rgb.jpg"), load(src, tag, "_base.jpg")
    ta, tu, tm = (
        load(src, tag, "_ta.png"),
        load(src, tag, "_tu.png"),
        load(src, tag, "_tm.png"),
    )
    under = [load(src, tag, f"_u{k}.jpg") for k in range(LAYERS)]
    times = [
        ta[..., 0],
        ta[..., 2],
        tu[..., 0],
        tu[..., 1],
        tu[..., 2],
        tm[..., 1],
        ta[..., 1],
    ]
    cols = [final] + under + [base]
    return (
        [to565(c).ravel() for c in cols],
        [buckets(t).ravel() for t in times],
        tm[..., 0].ravel() / 255.0,
        final,
    )


## @brief Replay the reveal at every bucket: a pixel shows the first layer (in priority order) that
## has arrived, else black. Returns (pixel index, colour) arrays sorted by bucket, and the
## bucket start table.
## @version 1
## @utility
def events(cols, times):
    shown = np.zeros_like(cols[0])
    idx_parts, col_parts, start = [], [], [0]
    for b in range(BUCKETS):
        now = np.zeros_like(shown)
        decided = np.zeros(shown.shape, bool)
        for col, t in zip(cols, times):
            take = ~decided & (t <= b)
            now[take] = col[take]
            decided |= take
        changed = np.nonzero(now != shown)[0]
        idx_parts.append(changed.astype(np.uint32))
        col_parts.append(now[changed])
        shown = now
        start.append(start[-1] + len(changed))
    return np.concatenate(idx_parts), np.concatenate(col_parts), start


## @brief Hue rotation in YIQ (luma kept), weighted by the shift map: the player's colour variant.
## @version 1
## @utility
def turn(rgb, weight, deg):
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    r, g, b = (rgb[..., k].astype(np.float32) for k in range(3))
    y = 0.299 * r + 0.587 * g + 0.114 * b
    i = 0.596 * r - 0.274 * g - 0.322 * b
    q = 0.211 * r - 0.523 * g + 0.312 * b
    i2, q2 = (i * c - q * s) * 1.08, (i * s + q * c) * 1.08
    w = weight.reshape(rgb.shape[:2])
    out = np.stack(
        [
            r + w * (y + 0.956 * i2 + 0.621 * q2 - r),
            g + w * (y - 0.272 * i2 - 0.647 * q2 - g),
            b + w * (y - 1.106 * i2 + 1.703 * q2 - b),
        ],
        axis=-1,
    )
    return np.clip(out, 0, 255).astype(np.int32)


#: Where the clock draws the caption (formation_player.c: bottom-left, 18 px in, 14 px up,
#: Montserrat 24): the strip behind it, and its width per character (generous).
CAPTION_X, CAPTION_BOTTOM, CAPTION_H, CAPTION_CHAR_W = 18, 14, 30, 14
LUMA = np.array([0.299, 0.587, 0.114], np.float32)


## @brief The caption's colour: the crystal's own hue (chroma-weighted mean of crystal pixels),
## made light over a dark strip behind the text, else dark.
## @version 1
## @utility
def label_colour(rgb, weight, label):
    px, w = rgb.reshape(-1, 3).astype(np.float32), weight.ravel()
    chroma = px.max(axis=1) - px.min(axis=1)
    k = (w > 0.6) * chroma**2 + 1e-3
    hue = (px * k[:, None]).sum(axis=0) / k.sum()
    y1 = rgb.shape[0] - CAPTION_BOTTOM
    strip = rgb[
        y1 - CAPTION_H : y1, CAPTION_X : CAPTION_X + CAPTION_CHAR_W * len(label)
    ]
    behind = float((strip.reshape(-1, 3) @ LUMA).mean())
    target = 228.0 if behind < 128 else 50.0
    lum = max(1.0, float(hue @ LUMA))
    return np.clip(hue * target / lum, 0, 255).astype(np.uint8)


## @brief The 64-byte header and the bucket table.
## @version 1
## @utility
def header(w, h, n_events, n_variants, rgb, label, start):
    name = label.encode("utf-8")[:40].ljust(40, b"\0")
    head = (
        b"FMS1"
        + struct.pack("<HHIB3B", w, h, n_events, n_variants, *rgb)
        + name
        + bytes(8)
    )
    return head + struct.pack(f"<{BUCKETS + 1}I", *start)


## @brief Write OUT_DIR/<key>.fms for one render; returns its size in bytes.
## @version 1
## @req REQ-ANIM-007
def pack(src, form, seed, out_dir):
    tag = f"{form['key']}_{seed}"
    cols, times, weight, final = read_render(src, tag)
    idx, col, start = events(cols, times)
    turns = form.get("turns") or [0]
    variants = [final if d == 0 else turn(final, weight, d) for d in turns]
    h, w = final.shape[:2]
    ev = np.zeros((len(idx), 5), np.uint8)
    ev[:, 0], ev[:, 1], ev[:, 2] = idx & 0xFF, (idx >> 8) & 0xFF, (idx >> 16) & 0xFF
    ev[:, 3], ev[:, 4] = col & 0xFF, col >> 8
    rgb = label_colour(final, weight, form["label"])
    path = out_dir / f"{form['key']}.fms"
    with path.open("wb") as f:
        f.write(header(w, h, len(idx), len(variants), rgb, form["label"], start))
        f.write(ev.tobytes())
        for v in variants:
            f.write(to565(v).astype("<u2").tobytes())
    return path.stat().st_size


## @brief Pack every formation listed in SRC_DIR/formations.json (or --only those).
## @version 1
## @req REQ-ANIM-007
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = {k for k in args.only.split(",") if k}
    args.out.mkdir(parents=True, exist_ok=True)
    forms = json.loads((args.src / "formations.json").read_text())
    for form in forms:
        if only and form["key"] not in only:
            continue
        size = pack(args.src, form, args.seed, args.out)
        print(f"{form['key']}: {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
