#!/usr/bin/env python3
"""Checks how the TC0150ROD and the sub CPU use the road RAM, from captures of util/road_la.py.

    uv run --no-project --with numpy util/road_ram.py DIR [NAME...]

For a capture of a scene of road_test.py it compares the RAM address of every pixel with the rule that is in
"How the road RAM is read and shared" in docs/discoveries.md. For any capture it lists the accesses of the
sub CPU: in which pixels of the line they are and how they sit against the select.

Pixels are the chip's, 424 in a line. Pixel 0 is the one that starts where HSYNC rises, or half a pixel
before: a reset of the board leaves the pixel clock in one of the two places."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import road_test
from road_fetch import load, rises, phase, place, dist, BITS, LINE, PIXEL

def bit(v, name): return (v >> BITS[name]) & 1
def falls(t, v, name):
    x = bit(v, name); return t[np.nonzero((x[1:] != x[:-1]) & (x[1:] == 0))[0] + 1]
def address(v): return bit(v, "RA11") << 3 | bit(v, "RA10") << 2 | bit(v, "RA1") << 1 | bit(v, "RA0")

def lines(t, v):
    """-> start, n: the time that pixel 0 of each whole line starts, and the number of the line after the
    end of VSYNC (as road_fetch.py counts them)"""
    h = rises(t, v, BITS["HS"]); h = h[(h > t[0] + 2 * PIXEL) & (h + LINE + 2 * PIXEL < t[-1])]
    first = rises(t, v, BITS["VB"])
    if not len(first): return h + phase(t, v), np.full(len(h), -1)      # too short to have a VSYNC
    return h + phase(t, v), np.round((h - first[0]) / LINE).astype(int) % 262

def expected(ram, n):
    """the low 2 and the upper 2 bits of the RAM address in each pixel of line n, without the CPU"""
    ctrl = ram[0xfff]; out = np.zeros(424, int); line = (n + 1) & 0xff
    for p in range(424):
        road = 0 if p < 17 else ((p - 16) >> 2) & 1
        page = (ctrl >> (10 if road else 8)) & 3; word = (19 - p) & 3 if p > 16 else 3
        if word == 0:
            # the left width is only read in the left half: by the pixel that the next fetch is for
            xoff = ram[page * 0x400 + line * 4 + 2] & 0x7ff
            if dist(place(p - 44, xoff, ctrl, road)) < 0: word = 3
        out[p] = page << 2 | word
    return out

def cpu_slots(t, v, start):
    """the accesses of the CPU: (pixel of the line, pixels from the select to the slot, from the slot to the
    end of the select, is a write)"""
    sel = falls(t, v, "ROAD"); end = rises(t, v, BITS["ROAD"]); we = falls(t, v, "WE"); out = []
    for f in sel:
        k = np.searchsorted(end, f)
        if k >= len(end) or f < start[0] or end[k] > start[-1] + LINE: continue
        # The select ends 1.7 to 2.4 pixels after the slot starts. A write has /WE low in the slot's 2nd half
        row = np.searchsorted(start, end[k]) - 1
        p = int(np.floor((end[k] - start[row]) / PIXEL - 1.55)); s = start[row] + p * PIXEL
        w = np.searchsorted(we, f); write = w < len(we) and we[w] < end[k]
        if write and not 0.3 < (we[w] - s) / PIXEL < 0.7: p = -1
        out.append((p % 424, (s - f) / PIXEL, (end[k] - s) / PIXEL, write))
    return out

if __name__ == "__main__":
    folder = sys.argv[1]; scenes = {s.name: s for s in road_test.scenes()}
    names = sys.argv[2:] or sorted(f[:-7] for f in os.listdir(folder) if f.endswith(".vcd.gz"))
    for name in names:
        t, v = load("%s/%s.vcd.gz" % (folder, name)); start, n = lines(t, v)
        print("%-14s pixel 0 starts %+.1f samples from HSYNC." % (name, phase(t, v)), end=" ")
        when = start[:, None] + (np.arange(424)[None, :] + 0.5) * PIXEL
        got = address(v[np.searchsorted(t, when.astype(np.int64), side="right") - 1])
        slots = cpu_slots(t, v, start)
        if name in scenes and not slots:
            ram = scenes[name].road; wrong = 0
            for row in range(len(start)):
                if 3 <= n[row] < 255: wrong += int((got[row] != expected(ram, n[row])).sum())
            print("%d lines, %d addresses wrong" % (len(start), wrong))
        elif slots:
            p = np.array([s[0] for s in slots]); pre = np.array([s[1] for s in slots]); post = np.array([s[2] for s in slots])
            wr = np.array([s[3] for s in slots]); pix = sorted(set(p.tolist()))
            other = [x for x in pix if x > 16 and (x % 4 or x > 420)]
            print("%d accesses of the CPU, %d writes. In pixels 0-16: %d, in every 4th pixel from 20 to 420: %d, others: %s" % (
                len(p), wr.sum(), (p <= 16).sum(), ((p > 16) & (p % 4 == 0)).sum(), other))
            print("               select falls %.2f to %.2f pixels before the slot and rises %.2f to %.2f after its start" % (
                pre.min(), pre.max(), post.min(), post.max()))
        else:
            print("no accesses of the CPU")
