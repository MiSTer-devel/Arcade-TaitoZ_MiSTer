#!/usr/bin/env python3
"""A model of the Chase H.Q. sprite hardware: the palette index of each pixel that a sprite list draws. See "Chase H.Q."
in docs/discoveries.md. util/chasehq_sprites.py compares it with the board.

The time that a list takes is not in it, see cost()."""
import zipfile
import numpy as np

# width of the sprite: (first word of its map, chunks in a row, ROMs of pen bits 3 to 0)
SIZES = {128: (0x00000, 8, ("b52-34.5", "b52-35.7", "b52-36.9", "b52-37.11")),
         64:  (0x20000, 4, ("b52-30.4", "b52-31.6", "b52-32.8", "b52-33.10")),
         32:  (0x30000, 2, ("b52-30.4", "b52-31.6", "b52-32.8", "b52-33.10"))}
BUDGET = 43 * 128 * 128     # pixels in a frame

def width(zoomx): return 128 if zoomx & 64 else 64 if zoomx & 32 else 32

def cost(words):
    """pixels of drawing time of one entry"""
    return width(words[1] & 127) * max(4, (words[0] >> 9) + 1)

class Roms:
    def __init__(self, path, a2_low=False):
        """a2_low: address line A2 of b52-49 is stuck at 0, as on the board that was measured"""
        z = zipfile.ZipFile(path); self.a2_low = a2_low; self.cache = {}
        self.map = np.frombuffer(z.read("b52-38.34"), "<u2")
        self.hzoom = np.frombuffer(z.read("b52-49.68"), "u1")
        self.vzoom = np.frombuffer(z.read("b52-50.66"), "u1")
        self.gfx = {n: np.frombuffer(z.read(n), "<u2") for s in (128, 32) for n in SIZES[s][2]}

    def tile(self, size, number):
        """the 128 lines of pens of a tile"""
        if (size, number) not in self.cache:
            base, row, names = SIZES[size]; out = np.zeros((128, size), int)
            for i in range(8 * row):
                chunk = int(self.map[base + number * 8 * row + i]) & 0x3fff; y, x = i // row * 16, i % row * 16
                for n, name in enumerate(names):
                    lines = self.gfx[name][chunk * 16:chunk * 16 + 16].astype(int)
                    out[y:y + 16, x:x + 16] |= (lines[:, None] >> (15 - np.arange(16)) & 1) << (3 - n)
            self.cache[size, number] = out
        return self.cache[size, number]

    def columns(self, zoomx):
        """the source columns that are drawn"""
        size = width(zoomx); groups = size // 32; out = []
        for c in range(size):
            group = (c // 32 + 1) % groups      # inferred, the board only showed bit 1 of it
            if self.a2_low: group &= ~1
            if not self.hzoom[zoomx * 16 + group * 4 + c % 32 // 8] >> (c & 7) & 1: out.append(c)
        return out

    def lines(self, zoomy, flip):
        """[(line of the 128, source line)]. ff is not always an empty line, see the docs"""
        row = self.vzoom[flip * 0x4000 + zoomy * 128:][:128]
        return [(i, int(row[i]) & 127) for i in range(127 - zoomy, 128)]

def render(roms, words):
    """the palette index of the 240 x 320 pixels for a list of 4 words for each sprite, 0 is no sprite"""
    out = np.zeros((240, 320), int)
    for n in range(0, len(words), 4):
        w = words[n:n + 4]; zoomx = w[1] & 127; tile = roms.tile(width(zoomx), w[3] & 0x7ff)
        if w[2] >> 14 & 1: tile = tile[:, ::-1]     # before the zoom, which always leaves out the same columns
        cols = roms.columns(zoomx); xs = (w[2] + np.arange(len(cols))) & 0x1ff
        for i, line in roms.lines(w[0] >> 9, w[2] >> 15):
            y = (w[0] - 9 + i) & 0x1ff
            if y >= 240: continue
            pens = tile[line, cols]; ok = (xs < 320) & (pens > 0)
            out[y, xs[ok]] = (w[1] >> 7 & 0xff) << 4 | pens[ok]
    return out
