#!/usr/bin/env python3
"""Compares the addresses the TC0150ROD puts on the road ROM with what its model expects.

    uv run --no-project --with numpy util/road_fetch.py DIR [NAME...]

DIR has NAME.vcd.gz of util/road_la.py: a capture of A7-A0 of the road ROM, HSYNC and VSYNC for each scene
of road_test.py. See "What the chip fetches" in docs/discoveries.md for what the rules below are.

The chip reads the ROM mirrored: where the model reads word a of a tile, the pins A0-A6 have a ^ 7f. Every
tile is its own mirror image, so the picture is the same. The pins are inverted here first, to compare in
the model's terms."""
import gzip, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import road_test

LINE = 6355.5            # samples of 10 ns in a line of 424 pixels
PIXEL = LINE / 424
X_OFFS, W = 0xa7, 320
LOAD = (-25, -21)        # the pixel of the first fetch of road A and B
BITS = {"A%d" % i: i for i in range(8)}
BITS.update(HS=8, VB=9, OE=10, WE=11, RA0=12, RA1=13, RA10=14, RA11=15, ROAD=16, DTACK=17)

def load(path):
    """-> times, values: at times[i] (in samples) the pins become values[i]: bits 0-7 A0-A7, 8 HS, 9 VS,
    and from 10 the probes on the road RAM, see BITS"""
    bit = BITS
    ids, cur, t, T, V, dirty = {}, 0, 0, [], [], False
    for line in gzip.open(path, "rt"):
        c = line[0]
        if c == "#":
            if dirty: T.append(t); V.append(cur); dirty = False
            t = int(line[1:])
        elif c in "01":
            b = ids.get(line[1:].strip())
            if b is not None: cur = (cur & ~(1 << b)) | (int(c) << b); dirty = True
        elif line.startswith("$var"):
            p = line.split(); ids[p[3]] = bit[p[4]]
    if dirty: T.append(t); V.append(cur)
    return np.array(T, np.int64), np.array(V, np.int32)

def phase(t, v):
    """-> where the chip's slots of 2 pixels start, in samples after HSYNC rises. A reset of the board leaves
    the pixel clock half a pixel early or late against HSYNC: 0 or -7.5"""
    x = v & 0xff; e = t[np.nonzero(x[1:] != x[:-1])[0] + 1]; h = rises(t, v, 8)
    k = np.searchsorted(h, e, side="right") - 1; a = (e[k >= 0] - h[k[k >= 0]]) * np.pi / PIXEL
    return np.angle(np.exp(1j * a).mean()) * PIXEL / np.pi

def rises(t, v, b):
    x = (v >> b) & 1
    return t[np.nonzero((x[1:] != x[:-1]) & (x[1:] == 1))[0] + 1]

def frame(path):
    """-> {n: the address in each of the 212 slots of 2 pixels of line n}. Line n is the n-th after the
    end of the vertical sync pulse, and slot 0 starts where HSYNC rises."""
    t, v = load(path); out = {}
    first = rises(t, v, 9)[0]; start = phase(t, v)
    for h in rises(t, v, 8):
        n = int(round((h - first) / LINE))
        if h < first or n >= 262 or h + LINE > t[-1]: continue
        when = h + start + (np.arange(212) * 2 + 1) * PIXEL + 7
        out[n] = (v[np.searchsorted(t, when, side="right") - 1] & 0xff) ^ 0x7f
    return out

def place(x, xoff, ctrl, is_b, edges=False):
    """the 11-bit place counter for pixel x, as road_model.py has it"""
    v = (X_OFFS - xoff + W - 1 - x) & 0x7ff
    phase = 4 * is_b
    if ctrl & 0x4000:
        v0 = (X_OFFS - xoff + W - 1 - LOAD[is_b]) & 0x7ff; v = (v0 & ~7) | (v & 7)
    elif ctrl & 0x8000:
        k = (x - phase - (0 if edges else 7 - ((xoff + phase) & 7))) >> 3
        v = (v + 8 * k - 0x88 * (k & 1) - 0x100 * (k >> 1 & 1) - 0x40 * is_b) & 0x7ff
    return v

def dist(v): return ((v - 0x600 + 0x400) & 0x7ff) - 0x400

def body_address(v):
    d = dist(v); return 0x80 | (int(d >= 0) << 6) | ((d & 0x1ff) >> 3)

def edge_address(v, left_width, right_width):
    d = dist(v)
    if d >= 0:
        e = (d - left_width) & 0x7ff; return (0x40 if e < 0x400 else 0) | ((e >> 3) & 0x3f)
    e = (-d - 1 - right_width) & 0x7ff; return (0x40 if e >= 0x400 else 0) | (~(e >> 3) & 0x3f)

if __name__ == "__main__":
    folder = sys.argv[1]; scenes = {s.name: s for s in road_test.scenes()}
    names = sys.argv[2:] or sorted(f[:-7] for f in os.listdir(folder) if f.endswith(".vcd.gz"))
    for name in names:
        got = frame("%s/%s.vcd.gz" % (folder, name)); ram = scenes[name].road; ctrl = ram[0xfff]
        count = 0; wrong = {"A body": 0, "A edge": 0, "B body": 0, "B edge": 0}
        for n in range(3, 255):
            line = (n + 1) & 0xff
            for is_b in (0, 1):
                page = ((ctrl >> (10 if is_b else 8)) & 3) * 0x400
                w0, w1, w2, w3 = ram[page + line * 4: page + line * 4 + 4]
                for slot in range(10 + 2 * is_b, 211, 4):
                    x = 2 * slot - 45
                    count += 2
                    if body_address(place(x, w2 & 0x7ff, ctrl, is_b)) != got[n][slot]:
                        wrong["AB"[is_b] + " body"] += 1
                    if edge_address(place(x, w2 & 0x7ff, ctrl, is_b, True), w0 & 0x7ff, w1 & 0x7ff) != got[n][slot + 1]:
                        wrong["AB"[is_b] + " edge"] += 1
        print("%-16s control %04x  %d fetches, wrong: %s" % (name, ctrl, count, ", ".join("%s %d" % i for i in wrong.items())), flush=True)
