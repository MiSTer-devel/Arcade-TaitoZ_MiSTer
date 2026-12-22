#!/usr/bin/env python3
"""Scenes for the road_test page of testroms, to compare the TC0150ROD of the board with MAME.

  road_test.py export DIR     write DIR/scenes.json and DIR/scenes.lua
  road_test.py list           names of the scenes

A scene is a list of the page's commands. This file also does what the commands do, so that MAME
gets the same road RAM and palette by writing its memory (util/road_mame.lua), and the page's
checksum of the road RAM can be compared (util/road_board.py)."""
import json, sys

ROAD = 0xa00000
PALETTE = 0x800000
# Colours that still can be told apart when the video is overdriven: every channel is off or full
SAT = [0x001f, 0x03e0, 0x7c00, 0x03ff, 0x7c1f, 0x7fe0, 0x7fff]   # red green blue yellow magenta cyan white
# The first 16 colours: black where nothing is drawn, and white for the marks of FG0 (pen 1)
BASE = [0, 0x7fff] + [0] * 14
GAME_LINE = (0x8132, 0x80cc, 0x8bac, 0x0139)    # a line of the game: words 0 to 3


class Scene:
    def __init__(self, name, note=""):
        self.name, self.note = name, note
        self.commands = []
        self.road = [0] * 0x1000
        self.palette = {}
        self.hash_palette()

    # --- what the commands of the page do
    def lines(self, first, count, words=GAME_LINE, step=(0, 0, 0, 0), road=0, page=0):
        """count road lines from line first of a page of road A (0) or B (1)"""
        addr = ROAD + road * 0x1000 + page * 0x800 + first * 8
        self.commands.append("R %x %x %s %s" % (addr, count, " ".join("%x" % (w & 0xffff) for w in words),
                                                " ".join("%x" % (d & 0xffff) for d in step)))
        for i in range(count):
            for w in range(4):
                self.road[(addr - ROAD) // 2 + i * 4 + w] = (words[w] + i * step[w]) & 0xffff
        return self

    def word(self, addr, *data):
        self.commands.append("S %x %s" % (addr, " ".join("%x" % d for d in data)))
        for i, d in enumerate(data):
            self.road[(addr - ROAD) // 2 + i] = d
        return self

    def sprites(self, entries):
        """The same sprites in all four lists. Each entry is (x, y, behind): full size, half of the player's
        car, all white. behind is the priority bit of the sprite"""
        for base in range(0, 0x4000, 0x1000):
            for i in range(8):
                x, y, behind = entries[i] if i < len(entries) else (0, 0, 0)
                words = (0x7e00 | y, (behind << 15) | 0x403f, x, 0x04db) if i < len(entries) else (0, 0, 0, 0)
                self.commands.append("M %x %s" % (0xc00000 + base + i * 8, " ".join("%x" % w for w in words)))
        self.commands.append("M c08000 0")
        return self.colours(0x800, [0x7fff] * 16)

    def control(self, value):
        return self.word(ROAD + 0x1ffe, value)

    def colours(self, index, values):
        for i in range(0, len(values), 10):
            part = values[i:i + 10]
            self.commands.append("M %x %s" % (PALETTE + (index + i) * 2, " ".join("%x" % v for v in part)))
        for i, v in enumerate(values):
            self.palette[index + i] = v
        return self

    # --- palettes
    def hash_palette(self):
        """Every group of 16 colours of the road, and every pen in it, has another colour than the ones next
        to it. Entries that MAME does not use for the road are grey, which is no other entry's colour."""
        values = []
        for group in range(64):
            for pen in range(16):
                values.append(SAT[(group * 3 + pen) % 7] if 4 <= pen < 8 else 0x2108)
        self.palette_all = values
        for i, v in enumerate(values):
            self.palette[0xc00 + i] = v
        for i in range(16): self.palette[i] = BASE[i]

    def element_palette(self):
        """For two roads: colour bank 1 is road A and bank 2 is road B, with bit 12 set in the edges' words
        and bits 11-12 clear in the body's. Then every part has one colour:
        A body red, A edge yellow, A background magenta, B body green, B edge cyan, B background blue"""
        values = [0] * 0x400
        def group(g, colours):
            for pen in range(4): values[g * 16 + 4 + pen] = colours[pen]
        group(4, [0x001f] * 4); group(6, [0x7c1f, 0x03ff, 0x03ff, 0x03ff])
        group(8, [0x03e0] * 4); group(10, [0x7c00, 0x7fe0, 0x7fe0, 0x7fe0])
        self.palette_all = values
        for i, v in enumerate(values): self.palette[0xc00 + i] = v
        return self

    def region_palette(self):
        """For one road with palette offset 0 in word 0, 3 in word 1 and 1 in word 2, colour bank 0: the left
        edge is cyan on magenta, the right edge blue on white, the body yellow with pen 1 (lane lines) green
        and pen 0 red"""
        values = [0] * 0x400
        values[4:8] = [0x7c1f, 0x7fe0, 0x7fe0, 0x7fe0]
        values[0x34:0x38] = [0x7fff, 0x7c00, 0x7c00, 0x7c00]
        values[0x14:0x18] = [0x001f, 0x03e0, 0x03ff, 0x03ff]
        self.palette_all = values
        for i, v in enumerate(values): self.palette[0xc00 + i] = v
        return self

    def pen_palette(self, pen):
        """Only one pen is white, in the three colour groups that region_palette uses. A pixel that is next to
        another colour is not reliable in the captures, but where a white run starts is"""
        values = [0] * 0x400
        for group in (0, 1, 3): values[group * 16 + 4 + pen] = 0x7fff
        self.palette_all = values
        for i, v in enumerate(values): self.palette[0xc00 + i] = v
        return self

    def ramp(self, colours, height, first_row=8):
        """Bands of full lines, one for each colour, from screen row first_row down: every line is all
        background of the left edge, with its own group of 16 colours"""
        values = [0] * 0x400
        for i, c in enumerate(colours):
            values[i * 16 + 4] = c
            self.lines(first_row + 15 + i * height, height, (0x8050 | (i & 3) << 11, 0x9850, 0x8800, (i >> 2) << 12 | 0x0139))
        self.palette_all = values
        for i, v in enumerate(values): self.palette[0xc00 + i] = v
        return self

    def checksum(self):
        return sum(w * (i + 1) for i, w in enumerate(self.road)) & 0xffffffff


def scenes():
    out = []
    def add(name, note=""):
        s = Scene(name, note); out.append(s); return s

    add("marks", "nothing in the road RAM: only the marks of FG0, to find the pixels in a capture")
    add("base", "the game's line on every line").lines(0, 256)
    add("x_offset", "X offset 000 to 7f8, 8 more on each line").lines(0, 256, (0x8132, 0x80cc, 0x8800, 0x0139), (0, 0, 8, 0))
    add("x_offset_fine", "X offset 3a0 to 49f, 1 more on each line").lines(0, 256, (0x8132, 0x80cc, 0x8ba0, 0x0139), (0, 0, 1, 0))
    add("left_edge", "word 0 bits 0-9: 000 to 3fc, 4 more on each line").lines(0, 256, (0x8000, 0x80cc, 0x8bac, 0x0139), (4, 0, 0, 0))
    add("right_edge", "word 1 bits 0-9: 000 to 3fc, 4 more on each line").lines(0, 256, (0x8132, 0x8000, 0x8bac, 0x0139), (0, 4, 0, 0))
    add("edges_fine", "both edges 000 to 0ff, 1 more on each line").lines(0, 256, (0x8000, 0x8000, 0x8bac, 0x0139), (1, 1, 0, 0))
    for n in range(4):
        add("tiles_%x00" % n, "tile %x00 to %xff, one for each line" % (n, n)).lines(0, 256, (0x8132, 0x80cc, 0x8bac, n << 8), (0, 0, 0, 1))
    s = add("colour_bank", "word 3 bits 12-15: 16 lines for each value")
    for b in range(16): s.lines(b * 16, 16, (0x8132, 0x80cc, 0x8bac, 0x0139 | b << 12))
    s = add("body_palette", "word 2 bits 11-12: 32 lines for each value, then with the edges' bit 12")
    for b in range(4): s.lines(b * 32, 32, (0x8132, 0x80cc, 0x83ac | b << 11, 0x0139))
    for b in range(4): s.lines(128 + b * 32, 32, (0x8132 | (b & 1) << 12, 0x80cc | (b >> 1) << 12, 0x83ac, 0x0139))
    s = add("background", "bit 15 of words 0, 1 and 2: 32 lines for each of the 8 values")
    for b in range(8):
        s.lines(b * 32, 32, (0x0132 | (b & 1) << 15, 0x00cc | (b >> 1 & 1) << 15, 0x0bac | (b >> 2) << 15, 0x0139))
    s = add("line_number", "the left edge is as wide as the number of the line in road RAM")
    s.lines(0, 256, (0x8000, 0x8040, 0x8bac, 0x0139), (1, 0, 0, 0))
    s = add("empty_lines", "only every 16th line has a road, to see which line of the RAM is on which line of the screen")
    for y in range(0, 256, 16): s.lines(y, 1, (0x8100 + y, 0x80cc, 0x8bac, 0x0139))
    # --- the 4 pages and the control word. Every page has its own road: 16 pixels more to the right and
    # another colour bank for each
    def pages(s):
        for p in range(4):
            s.lines(0, 255 if p == 3 else 256, (0x8040, 0x8040, 0x8b60 + 0x30 * p, 0x0139 | (p * 5 + 1) << 12), page=p)
        return s
    for ctrl in (0x000, 0x100, 0x200, 0x300, 0x400, 0x800, 0x900, 0xc00, 0xe00, 0xb00, 0xf000, 0x00ff):
        pages(add("control_%04x" % ctrl, "control word %04x, with another road in each of the 4 pages" % ctrl)).control(ctrl)

    # --- road B alone, in page 2
    s = add("b_x_offset", "road B only: X offset 000 to 7f8, 8 more on each line")
    s.lines(0, 256, (0x8132, 0x80cc, 0x8800, 0x0139), (0, 0, 8, 0), page=2).control(0x800)
    s = add("b_edges", "road B only: both edges 000 to 3fc, 4 more on each line")
    s.lines(0, 256, (0x8000, 0x8000, 0x8bac, 0x0139), (4, 4, 0, 0), page=2).control(0x800)
    s = add("b_background", "road B only: bit 15 of words 0, 1 and 2, 32 lines for each of the 8 values")
    for b in range(8):
        s.lines(b * 32, 32, (0x0132 | (b & 1) << 15, 0x00cc | (b >> 1 & 1) << 15, 0x0bac | (b >> 2) << 15, 0x0139), page=2)
    s.control(0x800)

    # --- tile 0
    s = add("tile_zero", "tile 0 in the upper half and the game's tile in the lower half, road A")
    s.lines(0, 120, (0x8132, 0x80cc, 0x8bac, 0x0000)).lines(120, 136)
    s = add("b_tile_zero", "the same in road B")
    s.lines(0, 120, (0x8132, 0x80cc, 0x8bac, 0x0000), page=2).lines(120, 136, page=2).control(0x800)

    # --- priority of the two roads. A in page 0, B in page 2 and 0x50 to the right, so that the edges and
    # the body of one are over each part of the other. 4 lines for each value of the 6 bits
    def both(name, bit, note):
        s = add(name, note)
        for v in range(64):
            a = [0x8060 | (v & 1) << bit, 0x8060 | (v >> 1 & 1) << bit, 0x8b70 | (v >> 2 & 1) << bit, 0x1139]
            b = [0x8060 | (v >> 3 & 1) << bit, 0x8060 | (v >> 4 & 1) << bit, 0x8bc0 | (v >> 5 & 1) << bit, 0x6139]
            s.lines(v * 4, 4, a, page=0).lines(v * 4, 3 if v == 63 else 4, b, page=2)
        s.control(0x800)
    both("priority_13", 13, "both roads, bit 13 of words 0, 1, 2 of A and then of B: 4 lines for each of the 64 values")
    both("priority_14", 14, "the same with bit 14")
    s = add("both_no_bg", "both roads without the background bits, B 0x50 to the right")
    s.lines(0, 256, (0x0060, 0x0060, 0x0b70, 0x1139)).lines(0, 255, (0x0060, 0x0060, 0x0bc0, 0x6139), page=2).control(0x800)
    # --- which road is in front. A is in page 0 and stays where it is, B is in page 2 and moves one pixel
    # on each line, so every part of one is over every part of the other somewhere. Page 3 is empty.
    # B is selected with bit 11 set, because MAME only draws it then.
    # Each has three scenes with the same road RAM but for the control word: both, A alone, B alone
    def two_roads(name, note, a=(0, 0, 0), b=(0, 0, 0), ctrl_bits=0):
        for suffix, ctrl in (("", 0x0800), ("_a", 0x0c00), ("_b", 0x0b00)):
            s = add("two_%s%s" % (name, suffix), note).element_palette()
            s.lines(0, 256, (0x9030 ^ a[0], 0x9030 ^ a[1], 0x8379 ^ a[2], 0x1139), page=0)
            s.lines(0, 256, (0x9030 ^ b[0], 0x9030 ^ b[1], 0x83ab ^ b[2], 0x2139), (0, 0, -1, 0), page=2)
            s.control(ctrl | ctrl_bits)
    two_roads("plain", "two roads, no priority bits")
    for road in "ab":
        for word in range(3):
            for bit in (13, 14):
                flags = [0, 0, 0]; flags[word] = 1 << bit
                two_roads("%s%d_%d" % (road, word, bit), "bit %d of word %d of road %s" % (bit, word, road.upper()),
                          **{road: tuple(flags)})
        two_roads("%s_nobg" % road, "road %s without bit 15 in words 0-2" % road.upper(), **{road: (0x8000, 0x8000, 0x8000)})
        two_roads("%s2_nobg" % road, "road %s without bit 15 in word 2" % road.upper(), **{road: (0, 0, 0x8000)})
        two_roads("%s01_nobg" % road, "road %s without bit 15 in words 0 and 1" % road.upper(), **{road: (0x8000, 0x8000, 0)})
    # all values of bits 13 and 14, the same in words 0-2 of a road: 4 x 4 scenes
    for i in range(4):
        for j in range(4):
            wa = (i << 13,) * 3; wb = (j << 13,) * 3
            two_roads("pri_%d%d" % (i, j), "bits 14-13 of words 0-2: %d in road A and %d in road B" % (i, j), a=wa, b=wb)
    for ctrl in (0x1000, 0x2000, 0x4000, 0x8000, 0xc000):
        s = add("base_ctrl_%04x" % ctrl, "the base scene with control word %04x" % ctrl)
        s.lines(0, 256).control(ctrl)
    for bit in (12, 13, 14, 15):
        two_roads("ctrl_%d" % bit, "bit %d of the control word" % bit, ctrl_bits=1 << bit)
    # --- every bit of every word, one at a time: 14 lines for each bit, bit 0 first. Lines 15-30 of the RAM
    # are the first on the screen and are left as they are
    for road, page, ctrl in (("a", 0, 0), ("b", 2, 0x800)):
        for w in range(4):
            s = add("bits_%s%d" % (road, w), "road %s: each bit of word %d changed, 14 lines for each from bit 0" % (road.upper(), w))
            s.lines(0, 256, page=page)
            for bit in range(16):
                words = list(GAME_LINE); words[w] ^= 1 << bit
                s.lines(31 + bit * 14, 14, words, page=page)
            s.control(ctrl)

    # --- lines with nothing in the edges' words. MAME does not draw a line if words 0 and 1 are both 0
    s = add("empty_rule", "24 lines each: edges 0000/0000, 8000/0000, 0000/8000, 8000/8000, 1000/0000, 0000/1000, "
            "2000/0000, 0001/0000, 0000/0001; the body has its background bit")
    for i, (w0, w1) in enumerate(((0, 0), (0x8000, 0), (0, 0x8000), (0x8000, 0x8000), (0x1000, 0), (0, 0x1000),
                                  (0x2000, 0), (1, 0), (0, 1))):
        s.lines(15 + i * 24, 24, (w0, w1, 0x8bac, 0x0139))
    s = add("empty_rule_nobody", "the same without bit 15 of word 2")
    for i, (w0, w1) in enumerate(((0, 0), (0x8000, 0), (0, 0x8000), (0x8000, 0x8000), (0x1000, 0), (0, 0x1000),
                                  (0x2000, 0), (1, 0), (0, 1))):
        s.lines(15 + i * 24, 24, (w0, w1, 0x0bac, 0x0139))

    # --- which lines of the RAM are on the screen: another colour bank for lines 0-14, 15, 16, 253, 254, 255
    s = add("ram_lines", "bank 0 on all lines but: 0-14 bank 1, 15 bank 2, 16 bank 3, 253 bank 4, 254 bank 5, 255 bank 6")
    s.lines(0, 256)
    for first, count, bank in ((0, 15, 1), (15, 1, 2), (16, 1, 3), (253, 1, 4), (254, 1, 5), (255, 1, 6)):
        s.lines(first, count, (0x8132, 0x80cc, 0x8bac, 0x0139 | bank << 12))

    # --- wide edges at every X offset: where does the line wrap?
    for width in (0x000, 0x100, 0x200, 0x300, 0x3ff):
        add("wrap_%03x" % width, "both edges %03x, X offset 000 to 7f8, 8 more on each line" % width).lines(
            0, 256, (0x8000 | width, 0x8000 | width, 0x8800, 0x0139), (0, 0, 8, 0))
    add("wrap_l300", "left edge 300, right edge 040, X offset 8 more on each line").lines(0, 256, (0x8300, 0x8040, 0x8800, 0x0139), (0, 0, 8, 0))
    add("wrap_r300", "left edge 040, right edge 300, X offset 8 more on each line").lines(0, 256, (0x8040, 0x8300, 0x8800, 0x0139), (0, 0, 8, 0))
    add("wrap_nobg", "both edges 100 without background, X offset 8 more on each line").lines(0, 256, (0x0100, 0x0100, 0x0800, 0x0139), (0, 0, 8, 0))
    s = add("wrap_b_200", "road B: both edges 200, X offset 8 more on each line")
    s.lines(0, 256, (0x8200, 0x8200, 0x8800, 0x0139), (0, 0, 8, 0), page=2).control(0x800)

    # --- small and large edge widths with the centre of the road at pixel 160. Word 0 has palette offset 0,
    # word 1 has 2 and the body 1, so the three parts have other colours
    def widths(name, note, w0, w1, step, **kw):
        add(name, note + ", centre at 160").lines(0, 256, (0x8000 | w0, 0x9000 | w1, 0x8b46, 0x0139), step, **kw)
    widths("w_l_r0", "left edge 0 to ff, right edge 0", 0, 0, (1, 0, 0, 0))
    widths("w_r_l0", "right edge 0 to ff, left edge 0", 0, 0, (0, 1, 0, 0))
    widths("w_l_r1", "left edge 0 to ff, right edge 1", 0, 1, (1, 0, 0, 0))
    widths("w_r_l1", "right edge 0 to ff, left edge 1", 1, 0, (0, 1, 0, 0))
    widths("w_l_r20", "left edge 0 to ff, right edge 20", 0, 0x20, (1, 0, 0, 0))
    widths("w_r_l20", "right edge 0 to ff, left edge 20", 0x20, 0, (0, 1, 0, 0))
    widths("w_both", "both edges 0 to ff", 0, 0, (1, 1, 0, 0))
    widths("w11_l", "left edge 000 to 7f8 in steps of 8 (bits 0-10), right edge 40", 0, 0x40, (8, 0, 0, 0))
    widths("w11_r", "right edge 000 to 7f8 in steps of 8 (bits 0-10), left edge 40", 0x40, 0, (0, 8, 0, 0))
    widths("w11_l_fine", "left edge 400 to 4ff, right edge 40", 0x400, 0x40, (1, 0, 0, 0))
    widths("w11_r_fine", "right edge 400 to 4ff, left edge 40", 0x40, 0x400, (0, 1, 0, 0))
    s = add("edge_palette", "bits 11-12 of words 0 and 1: 15 lines for each of the 16 values, centre at 160")
    for v in range(16):
        s.lines(15 + v * 15, 15, (0x8040 | (v & 3) << 11, 0x8040 | (v >> 2) << 11, 0x8346, 0x0139))

    # --- the same with the right edge's palette offset 3, so that its background is not the body's colour,
    # and from line 23 of the RAM, which is line 8 of the screen, under the marks
    def grid(name, note, xoff):
        s = add(name, note)
        for lw in range(16):
            s.lines(23 + lw * 14, 14, (0x8000 | lw, 0x9800, 0x8b46 + xoff, 0x0139), (0, 1, 0, 0))
        return s.region_palette()
    for k in (0, 1, 2, 3, 4, 5, 6, 7):
        grid("small_%d" % k, "left edge 0-15 in bands of 14 lines, right edge 0-13 in each band, X offset 346+%d" % k, k)
    def inverse(name, note, w0, w1, step, xoff=0):
        add(name, note).lines(23, 233, (0x8000 | w0, 0x9800 | w1, 0x8b46 + xoff, 0x0139), step).region_palette()
    inverse("inv_l", "left edge 400 and up, 1 more on each line from line 23, right edge 40", 0x400, 0x40, (1, 0, 0, 0))
    inverse("inv_r", "right edge 400 and up, left edge 40", 0x40, 0x400, (0, 1, 0, 0))
    inverse("inv_l_3", "left edge 400 and up, right edge 40, X offset 3 more", 0x400, 0x40, (1, 0, 0, 0), 3)
    inverse("inv_r_3", "right edge 400 and up, left edge 40, X offset 3 more", 0x40, 0x400, (0, 1, 0, 0), 3)
    inverse("inv_l_wide", "left edge 400 and up, 4 more on each line, right edge 40", 0x400, 0x40, (4, 0, 0, 0))
    inverse("inv_r_wide", "right edge 400 and up, 4 more on each line, left edge 40", 0x40, 0x400, (0, 4, 0, 0))
    inverse("inv_both", "both edges 400 and up", 0x400, 0x400, (1, 1, 0, 0))
    inverse("inv_l_r0", "left edge 400 and up, right edge 0", 0x400, 0, (1, 0, 0, 0))
    inverse("inv_r_l0", "right edge 400 and up, left edge 0", 0, 0x400, (0, 1, 0, 0))

    # --- all of the 2048 places along a line, with the colours of region_palette: where does the left
    # of the line end and the right begin?
    for lw, rw in ((0x40, 0x40), (0, 0), (0x100, 0x100), (0x200, 0x200), (0x300, 0x40), (0x40, 0x300), (0x3ff, 0x3ff),
                   (0x1ff, 0x1ff), (0x201, 0x201), (0x3ff, 0), (0, 0x3ff)):
        add("far_%03x_%03x" % (lw, rw), "left edge %03x, right edge %03x, X offset 8 more on each line" % (lw, rw)).lines(
            0, 256, (0x8000 | lw, 0x9800 | rw, 0x8800, 0x0139), (0, 0, 8, 0)).region_palette()

    # --- bits 14 and 15 of the control word with a narrow road of which each part has its own colour, at
    # every X offset
    for bit in (14, 15):
        for name, first, step in (("step8", 0x000, 8), ("fine3", 0x300, 1), ("fine4", 0x400, 1), ("fine7", 0x700, 1)):
            s = add("c%d_%s" % (bit, name), "control bit %d: edges 10, X offset from %03x, %d more on each line" % (bit, first, step))
            s.lines(0, 256, (0x8010, 0x9810, 0x8800 | first, 0x0139), (0, 0, step, 0)).region_palette().control(1 << bit)
    for name, first, step in (("step8", 0x000, 8), ("fine3", 0x300, 1), ("fine4", 0x400, 1), ("fine7", 0x700, 1)):
        add("c0_%s" % name, "the same with control word 0").lines(0, 256, (0x8010, 0x9810, 0x8800 | first, 0x0139), (0, 0, step, 0)).region_palette()

    # --- to read the place along the line of every pixel with control bit 15: both edges get one wider on
    # each line, so a pixel changes from edge to body on the line where the width passes its distance from
    # the centre. 5 scenes for the widths 0 to 1199, for a few X offsets, and once without the bit
    for ctrl, xoffs in ((0x8000, (0x346, 0x347, 0x34e, 0x366, 0x3c6, 0x546)), (0, (0x346,))):
        for xoff in xoffs:
            for part in range(5):
                s = add("d%d_%03x_%d" % (15 if ctrl else 0, xoff, part), "control %04x, X offset %03x: both edges %d and up, 1 more on each line"
                        % (ctrl, xoff, part * 240))
                s.lines(15, 240, (0x8000 | (part * 240) & 0x7ff, 0x9800 | (part * 240) & 0x7ff, 0x8800 | xoff, 0x0139), (1, 1, 0, 0))
                s.region_palette().control(ctrl)

    # --- the pixels of a tile one pen at a time, at all of the 2048 places: with both edges 200 a line
    # shows all of the body's graphic and all of both edges
    for tile in (0x139, 0x000, 0x250, 0x3ff):
        for pen in range(4):
            add("pen_%03x_%d" % (tile, pen), "tile %03x, only pen %d is white, edges 200, X offset 8 more on each line" % (tile, pen)).lines(
                0, 256, (0x8200, 0x9a00, 0x8800, tile), (0, 0, 8, 0)).pen_palette(pen)

    # --- sprites in front of and behind the road, with each value of bits 14-13 of the road's words
    for behind in (0, 1):
        for value in range(4):
            s = add("spr_%d_%d" % (behind, value), "sprites with priority bit %d over the left edge and the body, road with value %d in all words"
                    % (behind, value))
            p = value << 13
            s.lines(0, 256, (0x8050 | p, 0x9850 | p, 0x8b46 | p, 0x0139)).region_palette()
            s.sprites([(x, y, behind) for y in (40, 120) for x in (30, 70, 110)])
    add("spr_clear", "no sprites").lines(0, 256, (0x8050, 0x9850, 0x8b46, 0x0139)).region_palette().sprites([])

    # --- colour ramps, to measure the video and the capture: each channel and grey
    for name, shift in (("r", (0,)), ("g", (5,)), ("b", (10,)), ("w", (0, 5, 10))):
        add("rgb_" + name, "all 32 levels of %s, 0 at the top, 7 lines each" % name).ramp(
            [sum(level << sh for sh in shift) for level in range(32)], 7)
    add("rgb_ramps", "16 levels (0, 2, 4, ... 28, 31) of red, green, blue and grey, 3 lines each").ramp(
        [sum(min(31, level * 2 + (level == 15)) << sh for sh in shift) for shift in ((0,), (5,), (10,), (0, 5, 10)) for level in range(16)], 3, 24)

    # --- a road that is not drawn at a pixel, with a higher value in bits 14-13 than the other road
    two_roads("a_nobg_high", "road A without bit 15 and with 3 in bits 14-13 of words 0-2", a=(0xe000, 0xe000, 0xe000))
    two_roads("b_nobg_high", "road B without bit 15 and with 3 in bits 14-13 of words 0-2", b=(0xe000, 0xe000, 0xe000))

    # --- the centre of the road when both edges come up to it (widths of 400 and up), and the place
    # opposite of the centre, 400 pixels away, where the right edge ends and the left one starts: every
    # pair of the low 3 bits of the two widths, 3 lines each, at 8 X offsets
    for n in range(8):
        s = add("ctr_%d" % n, "left edge 408-40f in bands of 24 lines, right edge 408-40f in 3 lines each, X offset 346+%d" % n)
        t = add("actr_%d" % n, "left edge 200-207 in bands of 24 lines, right edge 200-207 in 3 lines each, X offset 746+%d" % n)
        for i in range(8):
            for j in range(8):
                s.lines(23 + (i * 8 + j) * 3, 3, (0x8408 + i, 0x9c08 + j, 0x8b46 + n, 0x0139))
                t.lines(23 + (i * 8 + j) * 3, 3, (0x8200 + i, 0x9a00 + j, 0x8f46 + n, 0x0139))
        s.region_palette(); t.region_palette()
    # --- the same for road B alone, in page 2
    for n in range(8):
        s = add("ctrb_%d" % n, "road B only: left edge 408-40f in bands of 24 lines, right edge 408-40f in 3 lines each, X offset 346+%d" % n)
        t = add("actrb_%d" % n, "road B only: left edge 200-207 in bands of 24 lines, right edge 200-207 in 3 lines each, X offset 746+%d" % n)
        for i in range(8):
            for j in range(8):
                s.lines(23 + (i * 8 + j) * 3, 3, (0x8408 + i, 0x9c08 + j, 0x8b46 + n, 0x0139), page=2)
                t.lines(23 + (i * 8 + j) * 3, 3, (0x8200 + i, 0x9a00 + j, 0x8f46 + n, 0x0139), page=2)
        s.control(0x800).region_palette(); t.control(0x800).region_palette()
    # --- only one of the edges comes up to the centre: its 8 widths at 8 X offsets, 3 lines each
    for road, page, ctrl in (("a", 0, 0), ("b", 2, 0x800)):
        for side, base in (("l", (0x8408, 0x9840)), ("r", (0x8040, 0x9c08))):
            s = add("one%s_%s" % (side, road), "road %s only: %s edge 408-40f in bands of 24 lines, the other one 40, "
                    "X offset 346-34d in 3 lines each" % (road.upper(), "left" if side == "l" else "right"))
            for i in range(8):
                for n in range(8):
                    s.lines(23 + (i * 8 + n) * 3, 3, (base[0] + i * (side == "l"), base[1] + i * (side == "r"), 0x8b46 + n, 0x0139), page=page)
            s.control(ctrl).region_palette()
    # --- road A alone (road B is on page 1, which is empty), to compare with road B alone
    for n in (0, 2, 5):
        s = add("ctra_%d" % n, "road A only: left edge 408-40f in bands of 24 lines, right edge 408-40f in 3 lines each, X offset 346+%d" % n)
        t = add("actra_%d" % n, "road A only: left edge 200-207 in bands of 24 lines, right edge 200-207 in 3 lines each, X offset 746+%d" % n)
        for i in range(8):
            for j in range(8):
                s.lines(23 + (i * 8 + j) * 3, 3, (0x8408 + i, 0x9c08 + j, 0x8b46 + n, 0x0139))
                t.lines(23 + (i * 8 + j) * 3, 3, (0x8200 + i, 0x9a00 + j, 0x8f46 + n, 0x0139))
        s.control(0x400).region_palette(); t.control(0x400).region_palette()
    # --- control bits 14 and 15 with one road alone: the narrow road at every 8th X offset, from 0 and from 3
    for road, page, ctrl in (("a", 0, 0x400), ("b", 2, 0x800)):
        for bit in (14, 15):
            for first in (0, 3):
                add("c%d%s_step8_%d" % (bit, road, first), "road %s only, control bit %d: edges 10, X offset from %03x, 8 more on each line"
                    % (road.upper(), bit, first)).lines(0, 256, (0x8010, 0x9810, 0x8800 | first, 0x0139), (0, 0, 8, 0),
                                                        page=page).region_palette().control(ctrl | 1 << bit)
    # --- control bit 15, one road alone, X offset 1 more on each line
    for road, page, ctrl in (("a", 0, 0x400), ("b", 2, 0x800)):
        for first in (0x300, 0x700):
            add("c15%s_fine%x" % (road, first >> 8), "road %s only, control bit 15: edges 10, X offset from %03x, 1 more on each line" % (road.upper(), first)).lines(
                0, 256, (0x8010, 0x9810, 0x8800 | first, 0x0139), (0, 0, 1, 0), page=page).region_palette().control(0x8000 | ctrl)
    # --- control bit 15, one road alone, both edges one wider on each line
    for road, page, ctrl in (("a", 0, 0x400), ("b", 2, 0x800)):
        for xoff in (0x346, 0x34e, 0x3c6, 0x347, 0x340, 0x343):
            for part in range(5):
                add("d15%s_%03x_%d" % (road, xoff, part), "road %s only, control bit 15, X offset %03x: both edges %d and up, 1 more on each line"
                    % (road.upper(), xoff, part * 240)).lines(
                    15, 240, (0x8000 | (part * 240) & 0x7ff, 0x9800 | (part * 240) & 0x7ff, 0x8800 | xoff, 0x0139), (1, 1, 0, 0),
                    page=page).region_palette().control(0x8000 | ctrl)
    # --- control bit 15, road A alone: the place of every word of a line. Both edges get 8 wider on each
    # line, so a word changes from edge to body where the width passes its distance from the centre
    for xoff in [0x3d8 + 8 * i for i in range(16)] + [0x58 + 0x80 * i for i in range(16) if i != 7]:
        add("t15a_%03x" % (xoff & 0x7ff), "road A only, control bit 15, X offset %03x: both edges 0 to 3f8, 8 more on each line" % (xoff & 0x7ff)).lines(
            23, 128, (0x8000, 0x9800, 0x8800 | (xoff & 0x7ff), 0x0139), (8, 8, 0, 0)).region_palette().control(0x8400)
    for road, page, ctrl in (("a", 0, 0x400), ("b", 2, 0x800)):
        add("inv_l_r0_" + road, "road %s only: left edge 400 and up, right edge 0" % road.upper()).lines(
            23, 233, (0x8400, 0x9800, 0x8b46, 0x0139), (1, 0, 0, 0), page=page).control(ctrl).region_palette()
        add("inv_r_l0_" + road, "road %s only: right edge 400 and up, left edge 0" % road.upper()).lines(
            23, 233, (0x8000, 0x9c00, 0x8b46, 0x0139), (0, 1, 0, 0), page=page).control(ctrl).region_palette()
    return out


def export(directory):
    all_scenes = scenes()
    data = []
    for s in all_scenes:
        pal_cmds = Scene("x").colours(0xc00, s.palette_all).colours(0, BASE).commands
        data.append({"name": s.name, "note": s.note, "commands": s.commands, "palette_commands": pal_cmds,
                     "checksum": s.checksum()})
    json.dump(data, open(directory + "/scenes.json", "w"), indent=1)
    with open(directory + "/scenes.lua", "w") as f:
        f.write("return {\n")
        for s in all_scenes:
            road = ",".join("{%d,%d}" % (ROAD + i * 2, w) for i, w in enumerate(s.road))
            pal = ",".join("{%d,%d}" % (PALETTE + i * 2, v) for i, v in sorted(s.palette.items()))
            f.write('{name="%s",sub={%s},main={%s}},\n' % (s.name, road, pal))
        f.write("}\n")
    print(len(all_scenes), "scenes")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "export": export(sys.argv[2])
    else:
        for s in scenes(): print("%-16s %s" % (s.name, s.note))
