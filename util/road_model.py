#!/usr/bin/env python3
"""A model of the TC0150ROD as the S.C.I. board shows it (docs/discoveries.md).

  road_model.py render ROM_ZIP OUT_DIR    the scenes of road_test.py as OUT_DIR/NNNN.png, the same names
                                          and size as the snapshots of MAME, for road_compare.py

Needs numpy and pillow."""
import sys, zipfile
import numpy as np

W, H = 320, 240
X_OFFS = 0xa7          # MAME's value
FIRST_LINE = 15       # the line of the road RAM that is on the first line of the screen
PALETTE_BASE = 0xc0    # first group of 16 colours of the road

def load_gfx(rom_zip, name="c09-07.15"):
    data = zipfile.ZipFile(rom_zip).read(name)
    return np.frombuffer(data, dtype="<u2").astype(np.int32)

def tile_pixels(gfx, tile, index):
    """pen 0-3 of a tile at index 0-7ff of its line: 0-3ff is the edge graphic, 400-7ff the body"""
    index = index & 0x7ff
    word = gfx[(tile << 8) + (index >> 3)]
    bit = 7 - (index & 7)
    return ((word >> (bit + 8)) & 1) * 2 + ((word >> bit) & 1)

PAD = 16        # pixels before the screen that are worked out too, for what is loaded there
LOAD_X = (-25, -21)   # pixel at which the place counter has the value that control bit 14 keeps, road A and B

def road_line(gfx, words, is_b, opts):
    """One line of one road. Returns (colour, key): palette index of each pixel, or -1 if it is not drawn,
    and the value that decides which road is in front (the higher one).

    All of it is arithmetic of 11 bits. A line is 2048 places long and goes round. d is the distance of a
    pixel from the centre of the road, -400 to 3ff: 0 and up is the left half, which word 0 is for.

    The edges are drawn 8 pixels at a time. A word of the left edge starts where (d - left width) & 7 is
    7, one of the right edge where (d + right width) & 7 is 7. A road has one register for both edges,
    and only the words of one of them are loaded into it: the side. The side is not the half that the
    pixel is in. It is looked at once in 8 pixels of the screen, at X & 7 = 0 for road A and 4 for road
    B, and is the half of the pixel 7 further on. So near the centre, and opposite of it, where the
    halves change:

      - the last word of the old side goes on for its 8 pixels, also past the centre, and then there is
        body until the first word of the new side starts
      - the new side starts 0 to 7 pixels before the centre, and a word of it that starts there is drawn
        on the wrong half
      - if a word is edge or body is decided once, where it starts
      - so are its 8 pixels of the graphic, and which of the two graphics: the one of the half that the
        word starts in

    Control bit 14 and 15 are test modes of the counter that gives d, see dist() below."""
    w0, w1, w2, w3 = words
    left_w, right_w = w0 & 0x7ff, w1 & 0x7ff      # bit 10 is part of the width
    tile = w3 & 0x3ff; bank = (w3 >> 12) * 4
    n = W + PAD
    x = np.arange(-PAD, W)
    ctrl = opts.get("ctrl", 0)
    phase = 4 if is_b else 0                  # road B does everything 4 pixels after road A
    def dist(x, edges=False):
        """Place of pixel x, from the centre of the road. edges: as the logic that fetches the edges has it,
        which differs only with control bit 15."""
        v = (X_OFFS - (w2 & 0x7ff) + (W - 1) - x) & 0x7ff        # place along the line, 600 is the centre
        if ctrl & 0x4000:
            # control bit 14: only the low 3 bits count, the rest stays as it was loaded before the line
            v0 = (X_OFFS - (w2 & 0x7ff) + (W - 1) - LOAD_X[is_b]) & 0x7ff
            v = (v0 & ~7) | (v & 7)
        elif ctrl & 0x8000:
            # control bit 15, which does nothing when bit 14 is set: the bits above the low 3 do not count down by one for each 8 pixels. They
            # are the value of the first word of the line, less 88 in every second word and less 100 in
            # every third and fourth, and road B is 40 further. The body gets the next value where the
            # low 3 bits wrap, the edge logic at a fixed pixel: 0 of 8 for road A, 4 of 8 for road B
            k = (x - phase - (0 if edges else 7 - ((w2 + phase) & 7))) >> 3
            v = (v + 8 * k - 0x88 * (k & 1) - 0x100 * (k >> 1 & 1) - 0x40 * is_b) & 0x7ff
        return ((v - 0x600 + 0x400) & 0x7ff) - 0x400
    d = dist(x)
    half = d >= 0
    de = dist(x, True)
    f_left = (de - left_w) & 0x7ff                            # pixels into the left edge, from the road
    f_right = (-de - 1 - right_w) & 0x7ff                     # pixels into the right edge
    # which edge is fetched: looked at once in 8 pixels, for the pixel 7 on
    side_left = dist((((x - phase) & ~7) + phase) + 7, True) >= 0
    start = np.where(side_left, (f_left & 7) == 7, (f_right & 7) == 0)
    idx = np.arange(n)
    last = np.maximum.accumulate(np.where(start, idx, -1))
    loaded = (last >= 0) & (idx - last < 8)
    at = np.maximum(last, 0)
    left = loaded & side_left[at] & (f_left < 0x400)[at]
    right = loaded & ~side_left[at] & (f_right < 0x400)[at]
    # the 8 pixels of a word are those that follow the place where it was loaded
    e_left = (f_left[at] - (idx - at)) & 0x7ff; e_right = (f_right[at] + (idx - at)) & 0x7ff
    if not opts.get("registers", True):       # the edges by the pixel, as MAME has them
        e_left = f_left; e_right = f_right
        left = half & (e_left < 0x400); right = ~half & (e_right < 0x400)
    body = ~left & ~right
    colour = np.full(n, -1, np.int32); key = np.zeros(n, np.int32)
    # body: the second half of the tile's line, 400-7ff. Each half of the road has 512 pixels of it,
    # which repeat
    pen = tile_pixels(gfx, tile, 0x400 | (half.astype(np.int32) << 9) | (d & 0x1ff))
    base = (PALETTE_BASE + bank + ((w2 >> 11) & 3)) << 4
    colour[body] = base + 4 + pen[body]
    key[body] = ((w2 >> 13) & 3) * 4 + 2 + is_b
    # edges: the first half of the tile's line. The two edges touch at 1ff/200, and each is 512 pixels
    # long: after that only the background is left. Which edge's graphic a word shows goes by the half
    # that it starts in, not by the side that it was loaded for (inv_r_l0_b)
    pens = [np.where(e < 0x200, tile_pixels(gfx, tile, index & 0x3ff), 0)
            for e, index in ((e_right, 0x1ff - e_right), (e_left, 0x200 + e_left))]
    pen = np.where((de >= 0)[at] if opts.get("registers", True) else half, pens[1], pens[0])
    for mask, word in ((right, w1), (left, w0)):
        base = (PALETTE_BASE + bank + ((word >> 11) & 3)) << 4
        drawn = mask & ((pen != 0) | bool(word & 0x8000))
        colour[drawn] = base + 4 + pen[drawn]
        key[mask] = ((word >> 13) & 3) * 4 + is_b
    if opts.get("debug") is not None:
        opts["debug"].append("".join("R" if r else "L" if l else "." for l, r in zip(left[PAD:], right[PAD:])))
    return colour[PAD:], key[PAD:]

def render(gfx, ram, **opts):
    """ram: the 0x1000 words of the road RAM. Returns palette indices, -1 where no road is drawn"""
    ctrl = ram[0xfff]
    page_a = ((ctrl >> 8) & 3) * 0x400; page_b = ((ctrl >> 10) & 3) * 0x400
    out = np.full((H, W), -1, np.int32)
    for y in range(H):
        line = (y + FIRST_LINE) & 0xff
        opts["ctrl"] = ctrl
        ca, ka = road_line(gfx, ram[page_a + line * 4:page_a + line * 4 + 4], 0, opts)
        cb, kb = road_line(gfx, ram[page_b + line * 4:page_b + line * 4 + 4], 1, opts)
        out[y] = np.where((cb >= 0) & ((ca < 0) | (kb > ka)), cb, ca)
    return out

def to_rgb(index, palette):
    """palette: dict of index to xBBBBBGGGGGRRRRR. Pixels without a road are colour 0, the marks colour 1"""
    lut = np.zeros((0x1000, 3), np.uint8)
    for i, v in palette.items():
        lut[i] = [(v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31]
    img = lut[np.where(index < 0, 0, index)]
    for tx, ty in ((1, 2), (38, 2), (1, 29), (38, 29), (20, 1), (20, 30)):
        img[ty * 8 - 8:ty * 8, tx * 8 - 8:tx * 8] = lut[1]
    return img

if __name__ == "__main__":
    import os
    from PIL import Image
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import road_test
    gfx = load_gfx(sys.argv[2]); os.makedirs(sys.argv[3], exist_ok=True)
    for i, s in enumerate(road_test.scenes()):
        Image.fromarray(to_rgb(render(gfx, s.road), s.palette)).save("%s/%04d.png" % (sys.argv[3], i))
