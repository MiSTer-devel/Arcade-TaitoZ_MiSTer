#!/usr/bin/env python3
"""road_priority.py SCENES.json BOARD_DIR [MAME_SNAP_DIR]: for the two_* scenes of road_test.py, which
road shows where a part of road A is over a part of road B. The parts are read from the scenes with one
road, by their colours. Needs numpy and pillow."""
import sys, json, importlib.util, os
import numpy as np
from PIL import Image
here = os.path.dirname(os.path.abspath(__file__))
scenes = json.load(open(sys.argv[1])); board = sys.argv[2]; mame = sys.argv[3] if len(sys.argv) > 3 else None
src = open(here + "/road_compare.py").read()
ns = {}; exec(src[src.index("NAMES ="):src.index("def boxes")], {"np": np}, ns)
classify, BOARD_BLACK = ns["classify"], ns["BOARD_BLACK"]
names = [s["name"] for s in scenes]

# geometry from the marks, as road_compare.py does
b0 = np.array(Image.open("%s/marks.png" % board).convert("RGB")); mask = b0.min(axis=2) > 200
ys, xs = np.nonzero(mask); cx = (xs.min() + xs.max()) / 2; cy = (ys.min() + ys.max()) / 2; third = (xs.max() - xs.min()) / 3
def corner(right, bottom):
    m = ((xs > cx) == right) & ((ys > cy) == bottom) & (abs(xs - cx) > third / 2)
    return (xs[m].min() + xs[m].max() + 1) / 2, (ys[m].min() + ys[m].max() + 1) / 2
tl, tr, bl = corner(False, False), corner(True, False), corner(False, True)
sx = (tr[0] - tl[0]) / 296; sy = (bl[1] - tl[1]) / 216; ox = tl[0] - 4 * sx; oy = tl[1] - 12 * sy
px = np.clip(np.round((np.arange(320) + 0.5) * sx + ox - 0.5).astype(int), 0, 1279)
py = np.clip(np.round((np.arange(240) + 0.5) * sy + oy - 0.5).astype(int), 0, 719)

PART = {0: "none", 1: "A body", 3: "A edge", 5: "A bg", 2: "B body", 6: "B edge", 4: "B bg"}
def load(name, where):
    if where == "board": return classify(np.array(Image.open("%s/%s.png" % (board, name)).convert("RGB"))[py][:, px], BOARD_BLACK)
    return classify(np.array(Image.open("%s/%04d.png" % (mame, names.index(name))).convert("RGB")))

def steady(c):
    """pixels with the same class to the left and right, so not blurred"""
    ok = np.zeros(c.shape, bool); ok[:, 1:-1] = (c[:, 1:-1] == c[:, :-2]) & (c[:, 1:-1] == c[:, 2:]); return ok

SIDED = {1: "body", 3: "edge", 5: "bg", 2: "body", 6: "edge", 4: "bg"}

def parts(img, body, road):
    """names of the parts of one road in a picture of it alone: its edge and background are left (word 0)
    or right (word 1) of its body on each line"""
    out = np.full(img.shape, "", dtype=object)
    for y in range(img.shape[0]):
        xs = np.nonzero(img[y] == body)[0]
        centre = xs.mean() if len(xs) else None
        for x in range(img.shape[1]):
            c = int(img[y, x])
            if c == 0: out[y, x] = "none"
            elif c == body: out[y, x] = road + " body"
            elif c in SIDED and centre is not None: out[y, x] = "%s %s %s" % (road, "L" if x < centre else "R", SIDED[c])
    return out

def table(base, where):
    both, a, b = load(base, where), load(base + "_a", where), load(base + "_b", where)
    ok = steady(both) & steady(a) & steady(b); ok[:24] = False; ok[216:] = False     # not the marks
    pa, pb = parts(a, 1, "A"), parts(b, 2, "B")
    # the winner as a part: the name that the pixel has in the picture of that road alone
    res = {}
    for ka in np.unique(pa[ok]):
        for kb in np.unique(pb[ok]):
            if ka == "" or kb == "": continue
            m = ok & (pa == ka) & (pb == kb)
            if m.sum() < 40: continue
            isa = (both[m] == a[m]) & (a[m] != 0); isb = (both[m] == b[m]) & (b[m] != 0); n = m.sum()
            if isa.sum() > 0.97 * n: w = "A"
            elif isb.sum() > 0.97 * n: w = "B"
            elif (both[m] == 0).sum() > 0.97 * n: w = "nothing"
            else: w = "A %d%%, B %d%%, other %d%% of %d" % (isa.sum() * 100 // n, isb.sum() * 100 // n, (n - isa.sum() - isb.sum()) * 100 // n, n)
            res[(ka, kb)] = w
    return res

bases = [n[:-2] for n in names if n.startswith("two_") and n.endswith("_a")]
ref = {}
for where in (["board"] + (["mame"] if mame else [])):
    print("=====", where)
    for base in bases:
        res = table(base, where)
        if base == "two_plain": ref[where] = res
        note = scenes[names.index(base)]["note"]
        show = res if base == "two_plain" else {k: v for k, v in res.items() if ref[where].get(k) != v}
        gone = [k for k in ref[where] if k not in res]
        print("%-10s %s" % (base[4:], note) + ("" if show or gone else ": the same as plain"))
        for (ka, kb), w in sorted(show.items()): print("      %-9s over %-9s -> %s" % (ka, kb, w))
        if gone and len(gone) < 12: print("      not on the screen any more:", ", ".join("%s/%s" % k for k in gone))
        elif gone: print("      %d of the pairs are not on the screen any more" % len(gone))
