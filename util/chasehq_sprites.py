#!/usr/bin/env python3
"""chasehq_sprites.py [compare] [flip] [interrupt] [reads] [cost] [stop] [access]: measure the sprites of a Chase H.Q.
board that runs the chasehq_sprite test ROM, all of them without an argument. See "Chase H.Q." in docs/discoveries.md.

  compare     pixels that are different from util/chasehq_sprite_model.py. --good-board if A2 of b52-49 works
  flip        the line where the picture goes to the next sprite frame
  interrupt   the line of the level 4 interrupt, and the lines for a delay loop
  reads       when an entry is read, with a number of full-size sprites before it
  cost        the time that a sprite takes, from when the entry after many of them is read
  stop        how many sprites are drawn in a frame
  access      clocks that the main CPU takes to read a word

Needs util/video_view.py to be running, chasehq.zip in roms, pypicorom, numpy and pillow. The whole picture has to be
visible. Only green is used, and only colors that also work on a board with faults around the palette."""
import argparse, io, os, sys, time, urllib.request
import numpy as np
from PIL import Image
import sprite_board
from chasehq_sprite_model import Roms, render, width

HERE = os.path.dirname(os.path.abspath(__file__))
LIST, PAL_DATA, SCN, GREEN = 0xd00000, 0xa00002, 0xc20000, "3e0"
SHOW, BLACK = 0x81, 0x82        # color groups: SHOW is lit, BLACK is not
SOLID = 291                     # a tile of 32 pixels without holes
CLOCKS = 34                     # clocks for one count of the A command
LIT = 90                        # green above black that counts as lit, about half of the way for sharp edges
SETTLE = 0.2                    # seconds until a change is in the picture

def entry(x, y, zoomx=127, zoomy=127, tile=27, flipx=0, flipy=0, color=SHOW):
    return [zoomy << 9 | y & 0x1ff, color << 7 | zoomx, flipy << 15 | flipx << 14 | x & 0x1ff, tile]

def filler(zoomx=127, zoomy=127): return entry(0xb0, 0x40, zoomx, zoomy, SOLID if zoomx < 32 else 15, color=BLACK)

class Bench:
    def __init__(self, a2_low):
        self.roms = Roms(os.path.join(HERE, "../roms/chasehq.zip"), a2_low); self.board = sprite_board.Board(); self.send = self.board.send
        self.send("L"); self.send("W %x 7" % (SCN + 12)); self.send("K 0"); time.sleep(0.4); self.black = self.raw(3)
        self.find_group(); self.calibrate(); self.slope = self.zero = None

    def raw(self, mean=1, skip=1):
        url = sprite_board.SERVER + "/image.png?fresh=1&skip=%d&mean=%d" % (skip, mean)
        return np.asarray(Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=15).read())).convert("RGB")).astype(int)[..., 1]

    def lit(self, mean=1, skip=1): return self.raw(mean, skip) - self.black > LIT

    def find_group(self):
        """the group to write for the colors of SHOW. On the board that was measured, bits 2 and 3 of it do not always
        arrive at the palette"""
        self.put([entry(0x90, 0x40, 31, tile=SOLID)])
        for self.group in (SHOW, SHOW | 4, SHOW | 8, SHOW | 12):
            self.send("K 0"); self.colors("1" * 15); time.sleep(SETTLE)
            if self.lit(2).sum() > 1000: break
        else: sys.exit("no sprite in the picture")
        if self.group != SHOW: print("the palette has a fault: the colors of group %x are written to %x" % (SHOW, self.group))

    def colors(self, pens):
        self.send("C %x " % (self.group * 16 + 1) + " ".join(GREEN if p == "1" else "0" for p in pens))

    def put(self, entries):
        self.send("L"); w = sum(entries, [])
        for i in range(0, len(w), 8): self.send("W %x " % (LIST + i * 2) + " ".join("%x" % v for v in w[i:i + 8]))

    def calibrate(self):
        """capture pixels for a pixel of the board, and where its first one is"""
        box = []
        for x, y in ((0x20, 0x30), (0xe0, 0x60)):
            self.put([entry(x, y, 31, tile=SOLID)]); time.sleep(SETTLE); m = self.lit(2)
            box.append((np.where(m.any(0))[0].min(), np.where(m.any(1))[0].min()))
        self.sx = (box[1][0] - box[0][0]) / 0xc0; self.sy = (box[1][1] - box[0][1]) / 0x30
        self.ox = box[0][0] - 0x20 * self.sx; self.oy = box[0][1] - (0x30 - 9) * self.sy
        self.rows = (self.oy + (np.arange(240) + 0.5) * self.sy).astype(int); self.cols = (self.ox + (np.arange(320) + 0.5) * self.sx).astype(int)
        h, w = self.black.shape; self.seen = np.zeros((240, 320), bool)
        self.seen[np.ix_((self.rows >= 0) & (self.rows < h), (self.cols >= 0) & (self.cols < w))] = True
        self.rows = self.rows.clip(0, h - 1); self.cols = self.cols.clip(0, w - 1)
        self.send("L"); self.send("K " + GREEN); time.sleep(SETTLE); self.seen &= self.pixels(self.lit(2)); self.send("K 0"); self.colors("1" * 15)
        r, c = np.where(self.seen); print("%.3f x %.3f capture pixels, lines %d-%d and columns %d-%d are visible" % (self.sx, self.sy, r.min(), r.max(), c.min(), c.max()))

    def pixels(self, picture): return picture[np.ix_(self.rows, self.cols)]

    def pens(self):
        """the pens of the picture, one bit of them at a time"""
        out = np.zeros((240, 320), int)
        for bit in range(4):
            self.colors("".join(str(p >> bit & 1) for p in range(1, 16))); time.sleep(SETTLE); out |= self.pixels(self.lit()).astype(int) << bit
        self.colors("1" * 15)
        return out

    def compare(self):
        scenes = {"sizes": [entry(4, 0x40), entry(140, 0x40, 63, tile=15), entry(210, 0x40, 31, tile=SOLID)],
                  "flips": [entry(4, 0x40, flipx=1), entry(140, 0x40, 63, tile=15, flipy=1), entry(210, 0x40, 31, tile=SOLID, flipx=1, flipy=1)],
                  "vertical zoom": [entry(8 + i * 36, 0x40, 31, z, SOLID) for i, z in enumerate((0, 1, 3, 20, 50, 77, 100, 126))],
                  "vertical zoom, flipped": [entry(8 + i * 36, 0x40, 31, z, SOLID, flipy=1) for i, z in enumerate((0, 3, 50, 77, 100, 117, 122, 127))],
                  "32 wide": [entry(8 + i * 34, 0x40, z, tile=SOLID, flipx=i & 1) for i, z in enumerate((0, 1, 2, 7, 12, 19, 25, 30))],
                  "64 wide": [entry(4 + i * 62, 0x50, z, tile=15, flipx=i & 1) for i, z in enumerate((32, 37, 44, 52, 58))],
                  "128 wide": [entry(4, 0x50, 85), entry(100, 0x50, 111)],
                  "left and top": [entry(0x1c0, 0x1e0), entry(0x1f0, 0x60, 31, tile=SOLID), entry(100, 0x1f8, 31, tile=SOLID)],
                  "right and bottom": [entry(0x100, 0xb0), entry(0x130, 0x20, 31, tile=SOLID), entry(100, 0xe0, 31, tile=SOLID)],
                  "order": [entry(40, 0x40), entry(60, 0x48, 63, tile=15), entry(90, 0x50, 31, tile=SOLID)]}
        for name, entries in scenes.items():
            self.put(entries); time.sleep(SETTLE); got = self.pens(); want = render(self.roms, sum(entries, [])) & 15
            print("%-24s %4d of %5d pixels are different" % (name, (got != want)[self.seen].sum(), (want > 0)[self.seen].sum()), flush=True)

    def flip(self):
        self.put([entry(8, 2, 31, tile=SOLID)]); self.send("V %x 8 40 1 0" % (LIST + 4)); time.sleep(SETTLE); found = []
        for _ in range(12):
            p = self.pixels(self.lit(skip=0)); left = p[:40, 10:38].mean(1) > 0.5; change = np.where(left[1:] != left[:-1])[0] + 1
            found.append(tuple(int(v) for v in change))
        print("a sprite that moves every frame changes its place at lines", sorted(set(found)))

    def interrupt(self, show=True):
        self.send("L"); self.send("C 0 0"); points = []
        for delay in (1100, 2000, 3000, 4500, 6000, 7000):
            self.send("V %x %s 0 1 %x" % (PAL_DATA, GREEN, delay)); time.sleep(SETTLE); found = []
            for _ in range(5):
                on = self.lit(skip=0)[:, self.cols[160]:self.cols[200]].mean(1) > 0.5
                found += [r for r in np.where(on[1:] != on[:-1])[0] + 1 if self.rows[1] < r < self.rows[237]]
            if found: points.append((delay, (np.median(found) - self.oy) / self.sy))
        self.send("C 0 0"); self.slope, self.zero = np.polyfit(*zip(*points), 1)
        if show: print("level 4 is at line %.1f, a delay loop is %.5f lines" % (self.zero, self.slope))

    def line(self, delay):
        if self.slope is None: self.interrupt(False)
        return self.zero + self.slope * delay

    def read_delay(self, fill, count, low, high, rising=False):
        """the delay after level 4 where a write to the X of the entry after count of fill is too late (or, for an entry
        that is read after the next interrupt, where it is no longer for the frame before)"""
        tile = self.roms.tile(32, SOLID); pen = int(np.bincount(tile.ravel(), minlength=16)[1:].argmax()) + 1
        self.put([fill] * count + [entry(8, 0x40, 31, tile=SOLID)]); self.colors("0" * 15); self.send("C %x 0" % (self.group * 16 + pen))
        area = np.zeros((240, 320), bool); area[55:183, 8:40] = tile == pen
        def shown(delay):
            self.send("D %x 8 60 2 1 %s %x" % (LIST + count * 8 + 4, GREEN, delay)); time.sleep(SETTLE)
            # it is only lit in every second frame, so a few pictures could all miss it
            return any(self.pixels(self.lit(skip=0))[area].mean() > 0.5 for _ in range(12))
        found = shown(low) != shown(high)
        while found and high - low > 2:
            mid = (low + high) // 2
            if shown(mid) == rising: high = mid
            else: low = mid
        self.send("K 0"); self.colors("1" * 15)
        return high if found else None

    def reads(self):
        for count in (0, 20, 40, 42):
            d = self.read_delay(filler(), count, *((600, 7000, False) if count < 30 else (0, 1000, True)))
            print("entry after %2d full-size sprites: read %s" % (count, "not found" if d is None else "at line %.1f" % self.line(d)), flush=True)

    def cost(self):
        first = self.read_delay(filler(), 0, 600, 1500); full = (self.read_delay(filler(), 20, 4000, 5000) - first) / 20
        print("a full-size sprite takes %.2f lines" % (full * self.slope if self.slope else full * (self.line(1) - self.line(0))))
        for zx, zy in ((31, 0), (31, 3), (31, 7), (63, 0), (127, 1), (127, 3)):
            d = self.read_delay(filler(zx, zy), 200, first - 20, 2600)
            print("%3d wide, %d lines: %s" % (width(zx), zy + 1, "not found" if d is None else "%.0f pixels" % ((d - first) / 200 / full * 16384)), flush=True)

    def stop(self):
        for zx, counts in ((127, (42, 43)), (63, (85, 86)), (31, (171, 172))):
            for n in counts:
                self.put([filler(zx)] * n + [entry(8, 0x40, 31, tile=SOLID)]); time.sleep(SETTLE)
                print("%3d sprites %3d wide, then one more: %3d of its 128 lines are drawn" % (n, width(zx), self.pixels(self.lit())[55:183, 8:40].all(1).sum()), flush=True)

    def access(self):
        self.send("L")
        def left(n, addr): h = self.send("A %x 0 %x" % (addr, n)).split(); return int(h[0] + h[1], 16)
        for name, addr in (("ROM", 0x1000), ("main RAM", 0x100000), ("palette", PAL_DATA), ("TC0100SCN", 0xc00000), ("sprite RAM", LIST)):
            print("%-10s %.1f clocks" % (name, ((left(0x200, addr) - left(0, addr)) * CLOCKS - 0x200 * 10) / 0x2000))

ALL = ("compare", "flip", "interrupt", "reads", "cost", "stop", "access")
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="*", metavar="what"); ap.add_argument("--good-board", action="store_true"); a = ap.parse_args()
    if set(a.what) - set(ALL): ap.error("unknown: " + " ".join(set(a.what) - set(ALL)))
    bench = Bench(not a.good_board)
    try:
        for name in a.what or ALL: print("--- " + name); getattr(bench, name)()
    finally: bench.send("K 0"); bench.send("L"); bench.board.close()
