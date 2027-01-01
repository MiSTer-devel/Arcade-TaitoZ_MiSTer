#!/usr/bin/env python3
"""A model of the S.C.I. sprite hardware: the palette index and the priority of each pixel that a sprite
list draws. See "Drawing a sprite" in docs/discoveries.md. sim/sprite_scenes.py compares the simulator with it and
util/sprite_compare.py the board.

ChaseRoms has the sprites of Chase H.Q., as they were measured on its board."""
import zipfile
import numpy as np

class Roms:
    def __init__(self, path):
        z = zipfile.ZipFile(path)
        # A row of 16 pixels is one word of each of the four ROMs, the leftmost pixel is bit 15
        self.planes = [np.frombuffer(z.read(n), "<u2") for n in ("c09-04.52", "c09-02.54", "c09-03.53", "c09-01.55")]
        self.map = np.frombuffer(z.read("c09-06.37"), "<u2")
        self.vzoom = np.frombuffer(z.read("c09-16.17"), "u1")
        self.hzoom = np.frombuffer(z.read("c09-17.24"), "u1")
        self.hzoom2 = np.frombuffer(z.read("c09-18.25"), "u1")

    def tile(self, number):
        """the 64 x 64 pens of a sprite"""
        out = np.zeros((64, 64), int)
        for row in range(8):
            for col in range(4):
                chunk = int(self.map[number * 32 + row * 4 + col]) & 0x7fff
                for y in range(8):
                    words = [int(p[chunk * 8 + y]) for p in self.planes]
                    for x in range(16):
                        out[row * 8 + y, col * 16 + x] = sum((w >> (15 - x) & 1) << (3 - i) for i, w in enumerate(words))
        return out

class ChaseRoms:
    def __init__(self, path):
        z = zipfile.ZipFile(path)
        self.banks = [[np.frombuffer(z.read(n), "<u2") for n in names] for names in (
            ("b52-34.5", "b52-35.7", "b52-36.9", "b52-37.11"), ("b52-30.4", "b52-31.6", "b52-32.8", "b52-33.10"))]
        self.map = np.frombuffer(z.read("b52-38.34"), "<u2")
        self.vzoom = np.frombuffer(z.read("b52-50.66"), "u1")
        self.hzoom = np.frombuffer(z.read("b52-49.68"), "u1")
        self.tiles = {}

    def tile(self, number, width):
        """the 128 lines of width pens of a sprite"""
        if (number, width) not in self.tiles:
            planes, start = self.banks[width != 128], {128: number << 6, 64: 0x20000 + (number << 5), 32: 0x30000 + (number << 4)}[width]
            chunks = (self.map[start:start + width // 2].astype(int) & 0x3fff).reshape(8, width // 16)
            words = [p[(chunks[:, :, None] * 16 + np.arange(16))] for p in planes]             # row, column, line
            pens = sum((w[..., None] >> np.arange(15, -1, -1) & 1).astype(int) << (3 - i) for i, w in enumerate(words))
            self.tiles[number, width] = pens.transpose(0, 2, 1, 3).reshape(128, width)
        return self.tiles[number, width]

    def render(self, words):
        """like render below"""
        index, behind = np.zeros((240, 320), int), np.zeros((240, 320), int)
        for n in range(0, len(words), 4):
            w = [int(i) for i in words[n:n + 4]]
            zoomx, zoomy, flipx, flipy = w[1] & 127, w[0] >> 9, w[2] >> 14 & 1, w[2] >> 15
            width = 128 if zoomx & 64 else 64 if zoomx & 32 else 32
            pens = self.tile(w[3] & 0x7ff, width)
            # The groups of 4 bytes start with the second one
            columns = [i for i in range(width) if not self.hzoom[zoomx * 16 + (i // 8 + 4) % (width // 8)] >> (i & 7) & 1]
            for i in range(127 - zoomy, 128):
                line = ((w[0] & 0x1ff) - 9 + i) & 0x1ff
                if line >= 240: continue
                row = pens[int(self.vzoom[flipy << 14 | zoomy << 7 | i]) & 127]
                for j, source in enumerate(columns):
                    col, pen = ((w[2] & 0x1ff) + j) & 0x1ff, row[width - 1 - source if flipx else source]
                    if col < 320 and pen: index[line, col], behind[line, col] = (w[1] >> 3 & 0xff0) | pen, w[1] >> 15
        return index, behind

# The pixels that are drawn of a slice of 8, for the number that the zoom PROMs give
SLICE = {0: (), 1: (2,), 2: (2, 6), 3: (0, 2, 6), 4: (0, 2, 4, 6), 5: (0, 2, 3, 4, 6), 6: (0, 2, 3, 4, 6, 7),
         7: (0, 1, 2, 3, 4, 6, 7), 8: (0, 1, 2, 3, 4, 5, 6, 7)}

def columns(roms, zoomx, flip):
    """[(offset from X, source column)] in the order they are drawn"""
    out, x = [], 0
    for s in range(4 if zoomx & 64 else 8):
        a = zoomx * 8 + (s if zoomx & 64 else s ^ 4)
        for i, p in enumerate(SLICE[8 - int(roms.hzoom2[a])]):
            out.append((x + i, (s * 8 + p) ^ (63 if flip else 0)))
        x += int(roms.hzoom[a])
    return out

def lines(roms, zoomy, flip):
    """[(line of the 64, source line)]"""
    row = roms.vzoom[flip * 0x2000 + zoomy * 64:][:64]
    return [(i, int(row[i]) & 63) for i in range(64) if row[i] != 0xff and i >= 63 - (zoomy & 63)]

def render(roms, words):
    """(index, behind) of the 240 x 320 pixels for a list of 4 words for each sprite. Index 0 is no sprite"""
    index, behind = np.zeros((240, 320), int), np.zeros((240, 320), int)
    for n in range(0, len(words), 4):
        w = words[n:n + 4]
        if not any(w): continue
        x, y, tile = w[2] & 0x1ff, w[0] & 0x1ff, roms.tile(w[3] & 0x1fff)
        color, prio = w[1] >> 7 & 0xff, w[1] >> 15
        for i, sy in lines(roms, w[0] >> 9, w[2] >> 15):
            line = (y - 9 + i) & 0x1ff
            if line >= 240: continue
            for j, sx in columns(roms, w[1] & 0x7f, w[2] >> 14 & 1):
                col = (x + j) & 0x1ff
                if col < 320 and tile[sy, sx]: index[line, col], behind[line, col] = color << 4 | tile[sy, sx], prio
    return index, behind
