#!/usr/bin/env python3
"""road_compare.py SCENES.json MAME_SNAP_DIR BOARD_DIR OUT_DIR: compare the snapshots of MAME with the
captures of the board for the scenes of road_test.py.

The captures are the 320x240 pixels of the board with black at 0 and white at 255 (util/road_board.py).
The board shows the columns 2 to 321 of MAME, so the first 318 columns of a capture are compared with
the columns 2 to 319 of MAME. The last line, 239, is not compared: the capture chain does not have it.
Every pixel is one of 9 classes, by which of its channels are on: the colours of the scenes are all off
or full. Writes OUT_DIR/NAME.png for each
scene, MAME, board and the pixels that differ, and prints the counts.

Needs numpy and pillow."""
import sys, json, os
import numpy as np
from PIL import Image

scenes = json.load(open(sys.argv[1])); mame_dir, board_dir, out = sys.argv[2:5]
os.makedirs(out, exist_ok=True)
NAMES = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white", "grey"]
RGB = np.array([(0, 0, 0), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255),
                (255, 255, 255), (110, 110, 110)], dtype=np.uint8)

BOARD_BLACK = 60
# White is 255 when little of the screen is lit, and goes down to 195 when all of it is white
BOARD_WHITE = 150
SHIFT = 2       # column 0 of the board is column 2 of MAME

def classify(img, black=45, white=200):
    """0-7: bit 0 red, bit 1 green, bit 2 blue. 8: grey"""
    a = img.astype(np.int32); hi = a.max(axis=2); lo = a.min(axis=2); span = hi - lo
    bits = (a - lo[..., None]) * 2 > span[..., None]
    c = bits[..., 0] * 1 + bits[..., 1] * 2 + bits[..., 2] * 4
    flat = span < 70
    return np.where(flat, np.where(hi > white, 7, np.where(hi < black, 0, 8)), c).astype(np.uint8)

def load_mame(i): return np.array(Image.open("%s/%04d.png" % (mame_dir, i)).convert("RGB"))
def load_board(name):
    """a capture at the pixels of MAME"""
    b = np.array(Image.open("%s/%s.png" % (board_dir, name)).convert("RGB"))
    assert b.shape == (240, 320, 3), "%s is not a capture of the board's pixels" % name
    out = np.zeros_like(b); out[:, SHIFT:] = b[:, :320 - SHIFT]
    return out

m0 = load_mame(0); b0 = load_board(scenes[0]["name"])
# The marks are at tiles (1, 2), (38, 2), (1, 29) and (38, 29) of FG0, which MAME has at these pixels.
# MAME also draws a sprite from the empty list at the bottom right, so they are not searched for.
mm = [(4.0, 12.0), (300.0, 12.0), (4.0, 228.0), (300.0, 228.0)]
for x, y in mm: assert (m0[int(y) - 4:int(y) + 4, int(x) - 4:int(x) + 4].max(axis=2) > 60).all(), "no mark in MAME"
H, W = m0.shape[:2]
ignore = np.zeros((H, W), bool)
for x, y in mm: ignore[int(y) - 6:int(y) + 6, int(x) - 6:int(x) + 6] = True
ignore |= classify(m0) != 0     # also what else MAME draws without a road
ignore[:, :SHIFT] = True; ignore[239] = True

for i, s in enumerate(scenes):
    m = load_mame(i); b = load_board(s["name"])
    bs = b; cm = classify(m); cb = classify(bs, BOARD_BLACK, BOARD_WHITE)
    diff = (cm != cb) & ~ignore
    # not counted as a difference of the picture: the same class one pixel to the left or right
    near = np.zeros_like(diff)
    near[:, 1:] |= cm[:, 1:] == cb[:, :-1]; near[:, :-1] |= cm[:, :-1] == cb[:, 1:]
    hard = diff & ~near
    rows = np.nonzero(hard.any(axis=1))[0]
    pairs = {}
    for a, c in zip(cm[hard], cb[hard]): pairs[(a, c)] = pairs.get((a, c), 0) + 1
    top = sorted(pairs.items(), key=lambda kv: -kv[1])[:3]
    print("%-16s differ %6d, more than one pixel off %6d in %3d lines%s" % (
        s["name"], diff.sum(), hard.sum(), len(rows),
        "   " + ", ".join("%s->%s %d" % (NAMES[a], NAMES[c], n) for (a, c), n in top) if top else ""))
    if "-v" in sys.argv:
        r = rows.tolist(); runs = []
        for y in r:
            if runs and runs[-1][1] == y - 1: runs[-1][1] = y
            else: runs.append([y, y])
        print("      lines with differences:", ", ".join("%d-%d (%d px)" % (a, b, hard[a:b + 1].sum()) if a != b else "%d (%d px)" % (a, hard[a].sum()) for a, b in runs[:14]))
    d = np.zeros((H, W, 3), np.uint8); d[diff] = (90, 90, 90); d[hard] = (255, 255, 255)
    Image.fromarray(np.hstack([RGB[cm], RGB[cb], d])).resize((W * 6, H * 2), Image.NEAREST).save("%s/%s.png" % (out, s["name"]))
