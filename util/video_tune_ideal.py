#!/usr/bin/env python3
"""video_tune_ideal.py OUT.png: the picture of the video_tune page of testroms as the board shows it, 320x240,
one pixel for each pixel of the screen. A channel is its 5 bit level of the palette times 8.

This is the layout of testroms/pages/video_tune.c done again, so it has to follow that file. The road
strip is where a capture has it. Needs numpy and pillow."""
import sys, os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
R, G, B = 0x001f, 0x03e0, 0x7c00
BACKGROUND = 0x2108
ROAD_COLUMN = 296       # first of the 16 columns of the strip on the board's screen

# palette groups of FG0: pens 1-3
pal = {0: [R | G | B] * 3, 1: [R, G, B], 2: [R | G, G | B, R | B], 3: [R | B, G, 0], 4: [G, 0, 0], 5: [B, 0, 0]}
for level in range(32):
    pal[8 + level] = [level, level << 5, level << 10]
    pal.setdefault(40 + level // 3, [0, 0, 0])[level % 3] = level * 0x421

def frame_char(top, bottom, left, right):
    c = np.zeros((8, 8), int)
    for y in range(8):
        for x in range(8):
            d = 7
            if top: d = min(d, y)
            if bottom: d = min(d, 7 - y)
            if left: d = min(d, x)
            if right: d = min(d, 7 - x)
            c[y, x] = [1, 2, 3, 0, 0, 0, 0, 0][d]
    return c

def rows(f): return np.array([f(y) for y in range(8)])
chars = {
    "solid1": np.full((8, 8), 1), "solid2": np.full((8, 8), 2), "solid3": np.full((8, 8), 3),
    "v1": rows(lambda y: [1, 0] * 4), "h1": rows(lambda y: [(y & 1) ^ 1] * 8),
    "check": rows(lambda y: [1 - (y & 1), y & 1] * 4), "v2": rows(lambda y: [1, 1, 0, 0] * 2),
    "h2": rows(lambda y: [0 if y & 2 else 1] * 8), "v12": rows(lambda y: [1, 2] * 4),
    "vline": rows(lambda y: [0, 0, 0, 1, 0, 0, 0, 0]), "hline": rows(lambda y: [int(y == 3)] * 8),
    "dot": rows(lambda y: [0, 0, 0, int(y == 3), 0, 0, 0, 0]),
    "top": frame_char(1, 0, 0, 0), "bottom": frame_char(0, 1, 0, 0), "left": frame_char(0, 0, 1, 0),
    "right": frame_char(0, 0, 0, 1), "tl": frame_char(1, 0, 1, 0), "tr": frame_char(1, 0, 0, 1),
    "bl": frame_char(0, 1, 1, 0), "br": frame_char(0, 1, 0, 1), "none": np.zeros((8, 8), int),
}
font = np.frombuffer(open(HERE + "/../testroms/font.chr", "rb").read(), ">u2").reshape(-1, 8)
def glyph(ch):
    words = font[ord(ch) - 0x20]
    return np.array([[((int(w) >> (7 - x)) & 1) | ((int(w) >> (14 - x)) & 2) for x in range(8)] for w in words])

def render():
    img = np.full((240, 320), BACKGROUND, int)
    # the road strip, under FG0: screen line r has road RAM line r + 15
    colors = [0x4000, 0x4e73, 0x03ff, 0x03e0, 0x7c1f, 0x7fff, 0x001f]
    for r in range(240):
        l = r + 15; g = 1 if l & 1 else 0
        if l & 7 == 7: g = 2
        g = {14: 5, 15: 3, 254: 4, 255: 6}.get(l, g)
        img[r, ROAD_COLUMN:ROAD_COLUMN + 16] = colors[g]

    def tile(tx, ty, color, ch):
        if not (1 <= tx <= 40 and 1 <= ty <= 30): return
        c = chars[ch] if isinstance(ch, str) else ch
        y, x = (ty - 1) * 8, (tx - 1) * 8
        if isinstance(ch, str) and ch == "none": return
        colors = np.array([0] + pal[color])
        part = img[y:y + 8, x:x + 8]
        part[c > 0] = colors[c][c > 0]
    cleared = set()
    def block(x, y, w, h, color, ch):
        for j in range(h):
            for i in range(w):
                if ch == "none": cleared.add((x + i, y + j))
                elif (x + i, y + j) not in cleared: tile(x + i, y + j, color, ch)
    def text(x, y, s):
        for i, ch in enumerate(s): tile(x + i, y, 0, glyph(ch))

    # the order is not the page's: what it clears for the road is left out here
    block(38, 0, 2, 2, 0, "none"); block(38, 30, 2, 2, 0, "none")
    block(2, 1, 38, 1, 1, "top"); block(2, 30, 38, 1, 1, "bottom")
    block(1, 2, 1, 28, 1, "left"); block(40, 2, 1, 28, 1, "right")
    block(1, 1, 1, 1, 1, "tl"); block(40, 1, 1, 1, 1, "tr"); block(1, 30, 1, 1, 1, "bl"); block(40, 30, 1, 1, 1, "br")
    for x, y, w, h in ((20, 1, 2, 1), (20, 30, 2, 1), (1, 15, 1, 2), (40, 15, 1, 2)):
        img[(y - 1) * 8:(y - 1 + h) * 8, (x - 1) * 8:(x - 1 + w) * 8] = BACKGROUND      # the block replaces the frame
        block(x, y, w, h, 0, "solid1")
    text(12, 2, "VIDEO TUNE 320 240")
    for i, (color, ch) in enumerate(((0, "solid1"), (2, "solid1"), (2, "solid2"), (1, "solid2"), (2, "solid3"), (1, "solid1"), (1, "solid3"))):
        block(5 + i * 4, 3, 4, 2, color, ch)
    for level in range(32):
        for row, ch in ((6, "solid1"), (8, "solid2"), (10, "solid3")):
            # level 0 is drawn, as black
            y, x = (row - 1) * 8, (4 + level) * 8
            img[y:y + 16, x:x + 8] = pal[8 + level][(row - 6) // 2]
        img[88:104, (4 + level) * 8:(5 + level) * 8] = level * 0x421
    text(3, 6, "R"); text(3, 8, "G"); text(3, 10, "B"); text(3, 12, "W")
    text(5, 14, "0"); text(20, 14, "15 16"); text(35, 14, "31")
    for i, ch in enumerate(("v1", "h1", "check", "v2")): block(3 + i * 9, 16, 8, 3, 0, ch)
    for i, (color, ch) in enumerate(((1, "v1"), (4, "v1"), (5, "v1"), (3, "v12"))): block(3 + i * 9, 20, 8, 3, color, ch)
    for i, ch in enumerate(("vline", "hline", "dot", "h2")): block(3 + i * 9, 24, 8, 3, 0, ch)
    text(3, 28, "1 PIXEL LINES AND DOTS")
    return img

if __name__ == "__main__":
    img = render()
    rgb = np.stack([img & 31, (img >> 5) & 31, (img >> 10) & 31], axis=2) * 8
    Image.fromarray(rgb.astype(np.uint8)).save(sys.argv[1])
