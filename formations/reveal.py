"""Offline reveal check: how out/<id> looks part-way through growing, as the player shows it.
Usage: reveal.py sheet_name id:p [id:p ...]  (p = growth progress 0..1)."""
import sys
import numpy as np
from PIL import Image


def img(n, suf):
    return np.asarray(Image.open(f"out/{n}{suf}").convert("RGB")).astype(np.float32)


def times(ch):
    return np.where(ch == 0, 9, (255 - ch) / 254)


tiles = []
for arg in sys.argv[2:]:
    n, _, p = arg.partition(":")
    p = float(p)
    ta, tu, tm = img(n, "_ta.png"), img(n, "_tu.png"), img(n, "_tm.png")
    t, tb = times(ta[..., 0]), times(ta[..., 1])
    tus = [times(ta[..., 2]), times(tu[..., 0]), times(tu[..., 1]), times(tu[..., 2]), times(tm[..., 1])]
    layers = [(t, img(n, "_rgb.jpg"))] + [(tus[k], img(n, f"_u{k}.jpg")) for k in range(5)] + [(tb, img(n, "_base.jpg"))]
    out = np.zeros((600, 1024, 3), np.float32)
    done = np.zeros((600, 1024), bool)
    for tt, im in layers:
        take = (tt <= p) & ~done
        out[take] = im[take]
        done |= take
    tiles.append(Image.fromarray(out.astype(np.uint8)))
cols = 2 if len(tiles) > 1 else 1
rows = (len(tiles) + 1) // cols
s = Image.new("RGB", (1024 * cols, 600 * rows))
for i, im in enumerate(tiles):
    s.paste(im, ((i % cols) * 1024, (i // cols) * 600))
s.save(f"out/{sys.argv[1]}.reveal.png")
