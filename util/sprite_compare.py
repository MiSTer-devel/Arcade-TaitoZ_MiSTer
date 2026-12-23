#!/usr/bin/env python3
"""sprite_compare.py DIR [NAME...]: compare captures of the scenes of sprite_test.py (DIR/NAME.png, from
road_board.py) with sprite_model.py. A pixel is wrong if it is not near the model's colour, nor between it
and the model's pixel to the left or right."""
import os, sys
import numpy as np
from PIL import Image
import sprite_model, sprite_test

roms = sprite_model.Roms(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../roms/sci.zip"))
pal = np.zeros((4096, 3))
for k, v in sprite_test.palette().items(): pal[k] = [(v >> s & 31) * 255 / 31 for s in (0, 5, 10)]
total = 0
for name, entries in sprite_test.scenes().items():
    path = "%s/%s.png" % (sys.argv[1], name)
    if sys.argv[2:] and name not in sys.argv[2:] or not os.path.exists(path): continue
    cap = np.asarray(Image.open(path).convert("RGB")).astype(float)
    img = pal[sprite_model.render(roms, sprite_test.words(entries))[0]]
    for tx, ty in ((1, 2), (38, 2), (1, 29), (38, 29), (20, 1), (20, 30)): img[ty * 8 - 8:ty * 8, max(0, tx * 8 - 10):tx * 8 - 2] = 255
    near = np.stack([np.roll(img, d, 1) for d in (0, 1, -1)])
    low, high = near.min(0) - 60, near.max(0) + 60
    bad = ((cap < low) | (cap > high)).any(2); bad[239] = False; bad[:, [0, 319]] = False
    total += bad.sum()
    drawn = (img > 0).any(2)
    print("%-8s %5d pixels drawn, %4d wrong%s" % (name, drawn.sum(), bad.sum(),
          "  lines %d-%d columns %d-%d" % (*np.where(bad.any(1))[0][[0, -1]], *np.where(bad.any(0))[0][[0, -1]]) if bad.any() else ""))
print("total", total)
