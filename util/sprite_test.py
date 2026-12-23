#!/usr/bin/env python3
"""Sprite scenes for the road_test page of testroms, which has a command to write any word.

  sprite_test.py export FILE     write the scenes for util/road_board.py, which captures them on the board

util/sprite_model.py draws the same scenes. A scene has up to SLOTS sprites in the first list, the rest of
the list is empty."""
import json, sys

SPRITES, PALETTE, SLOTS = 0xc00000, 0x800000, 16
TILE = 1654         # any two columns or lines next to each other are different in more than 30 pixels
EVEN = 0x80         # palette group of the sprites, PALETTE entries 800-80f
WHITE = 0x81        # a group that is all white
RED = 0x82          # and one that is all red

# 15 colours that are easy to tell apart in a capture: each channel is 0, 14 or 31
def rgb(r, g, b): return r | g << 5 | b << 10
PENS = [0x7fff, rgb(31, 0, 0), rgb(0, 31, 0), rgb(0, 0, 31), rgb(31, 31, 0), rgb(31, 0, 31), rgb(0, 31, 31), rgb(31, 31, 31),
        rgb(14, 0, 0), rgb(0, 14, 0), rgb(0, 0, 14), rgb(14, 14, 0), rgb(14, 0, 14), rgb(0, 14, 14), rgb(31, 14, 0), rgb(14, 14, 14)]

def sprite(x, y, zoomx=63, zoomy=63, tile=TILE, color=EVEN, flipx=0, flipy=0, behind=0):
    """The four words of an entry. zoomx and zoomy have 7 bits, S.C.I. only uses 6 of them"""
    return [zoomy << 9 | y & 0x1ff, behind << 15 | color << 7 | zoomx, flipy << 15 | flipx << 14 | x & 0x1ff, tile]

def grid(i):
    """places for 12 sprites of 64 x 64 that do not touch"""
    return 12 + i % 4 * 74, 18 + i // 4 * 76

def scenes():
    out = {}
    def add(name, entries): out[name] = entries
    for flip in (0, 1):
        f = "f" if flip else ""
        for part in range(11):
            z = [z for z in range(part * 12, part * 12 + 12) if z < 128]
            add("zx%s_%d" % (f, part), [sprite(*grid(i), zoomx=v, flipx=flip) for i, v in enumerate(z)])
            add("zy%s_%d" % (f, part), [sprite(*grid(i), zoomy=v, flipy=flip) for i, v in enumerate(z)])
    add("zboth", [sprite(*grid(i), zoomx=v, zoomy=w) for i, (v, w) in enumerate(
        ((0, 0), (1, 1), (4, 9), (9, 4), (23, 23), (24, 40), (40, 24), (37, 50), (50, 37), (95, 95), (80, 80), (70, 90)))])
    # the sides of the screen, where a position is taken as less than 0
    for n, xs in enumerate(((0, 1, 2, 3), (0x1c0, 0x1c1, 0x1e0, 0x1ff), (0x100, 0x101, 0x120, 0x13e), (0x13f, 0x140, 0x141, 0x142),
                            (0x180, 0x1be, 0x1bf, 0x160))):
        add("px_%d" % n, [sprite(x, 13 + i * 60, zoomy=55, flipx=f) for i, x in enumerate(xs) for f in (0,)])
    for n, ys in enumerate(((0x1c8, 0x1c9, 0x1ca, 0x1cb), (0x1e0, 0x1ff, 0x000, 0x008), (0xb8, 0xc0, 0xd8, 0xf0), (0xf8, 0xf9, 0xfa, 0xfb),
                            (0x100, 0x140, 0x160, 0x1c0))):
        add("py_%d" % n, [sprite(12 + i * 74, y) for i, y in enumerate(ys)])
    add("pyz", [sprite(12 + i * 74, y, zoomy=z) for i, (y, z) in enumerate(((0x1e0, 20), (0x1f0, 40), (0xf0, 20), (0xd0, 40)))])
    # which one of two is in front, and a sprite with priority bit 1 between two with 0
    add("order", [sprite(40, 40), sprite(70, 60, color=WHITE), sprite(100, 80, color=RED), sprite(130, 100),
                  sprite(200, 40, color=RED, behind=1), sprite(220, 60, color=WHITE), sprite(240, 80, behind=1), sprite(200, 100, color=RED)])
    add("tile0", [sprite(*grid(0), tile=0), sprite(*grid(1), tile=0x1fff), sprite(*grid(2), tile=0x4db), sprite(*grid(3), tile=TILE | 0xe000)])
    # single columns and lines: positions 1 apart
    add("steps", [sprite(12 + i * 21 + i // 4, 20 + i, zoomx=15 + i % 4, zoomy=15 + i // 4) for i in range(12)])
    return out

def palette():
    return {**{0x800 + i: c for i, c in enumerate(PENS)}, **{0x810 + i: 0x7fff for i in range(16)}, **{0x820 + i: 0x001f for i in range(16)}}

def words(entries):
    return sum(entries, []) + [0] * 4 * (SLOTS - len(entries))

def commands(entries):
    w = words(entries)
    return ["M c08000 0"] + ["M %x %s" % (SPRITES + i * 2, " ".join("%x" % v for v in w[i:i + 8])) for i in range(0, len(w), 8)]

def palette_commands():
    p = palette(); cmds = ["P 0 2 0 7fff", "P 2 7fe 0 0", "P c00 400 0 0"]
    for first in sorted(p)[::8]: cmds.append("M %x %s" % (PALETTE + first * 2, " ".join("%x" % p.get(first + i, 0) for i in range(8))))
    return cmds

if __name__ == "__main__":
    data = [dict(name=n, palette_commands=palette_commands(), commands=commands(e), checksum=0) for n, e in scenes().items()]
    json.dump(data, open(sys.argv[2], "w"))
    print(len(data), "scenes")
