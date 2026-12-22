#!/usr/bin/env python3
"""What the board shows at each of the 2048 places along a road line, from captures of scenes of
road_test.py in which only the X offset changes (8 more on each line).

  road_profile.py DIR ROM_ZIP runs NAME...   colour runs along the line, board and model (road_model.py)
  road_profile.py DIR ROM_ZIP pens TILE...   the pen_TILE_0..3 scenes: where the runs of each pen start,
                                             against the tile's data. This is exact to the pixel, which
                                             the colours of a capture are not

DIR has scenes.json and board/NAME.png (util/road_board.py: the board's 320x240 pixels). Needs numpy and pillow."""
import sys, os, json
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import road_model, road_test

LETTER = "krgybmcw?"
BOARD_BLACK = 60
# White is 255 when little of the screen is lit, and goes down to 195 when all of it is white
BOARD_WHITE = 150
SHIFT = 2       # column 0 of the board is column 2 of MAME

def classify(img, black, white=200):
    a = img.astype(np.int32); hi = a.max(axis=2); lo = a.min(axis=2); span = hi - lo
    bits = (a - lo[..., None]) * 2 > span[..., None]
    c = bits[..., 0] * 1 + bits[..., 1] * 2 + bits[..., 2] * 4
    return np.where(span < 70, np.where(hi > white, 7, np.where(hi < black, 0, 8)), c).astype(np.uint8)

class Board:
    """the captures, at the pixels of MAME (the first two columns are not on the board's screen)"""
    def __init__(self, directory): self.dir = directory

    def classes(self, name):
        img = np.array(Image.open("%s/board/%s.png" % (self.dir, name)).convert("RGB"))
        out = np.zeros_like(img); out[:, SHIFT:] = img[:, :320 - SHIFT]
        return classify(out, BOARD_BLACK, BOARD_WHITE)

def along(img, scene, test):
    """share of the pixels at each place v for which test(class) holds, and the most common class there"""
    count = np.zeros((0x800, 9)); r = scene.road
    for y in range(10, 230):
        v0 = (road_model.X_OFFS + 319 - (r[(y + road_model.FIRST_LINE) * 4 + 2] & 0x7ff)) & 0x7ff
        for x in range(3, 317): count[(v0 - x) & 0x7ff, img[y, x]] += 1
    return count.argmax(axis=1), np.array([sum(c[k] for k in range(9) if test(k)) / max(1, c.sum()) for c in count])

def runs(p):
    out = []; s = 0
    for i in range(1, 0x801):
        if i == 0x800 or p[i] != p[s]: out.append("%s %03x-%03x" % (LETTER[p[s]], s, i - 1)); s = i
    return " ".join(out)

if __name__ == "__main__":
    directory, rom, what = sys.argv[1:4]
    board = Board(directory); gfx = road_model.load_gfx(rom)
    scenes = {s.name: s for s in road_test.scenes()}
    if what == "runs":
        for name in sys.argv[4:]:
            s = scenes[name]
            model = classify(road_model.to_rgb(road_model.render(gfx, s.road), s.palette), 45)
            print(name, s.note)
            print("  board:", runs(along(board.classes(name), s, bool)[0]))
            print("  model:", runs(along(model, s, bool)[0]))
    else:
        for tile in sys.argv[4:]:
            t = int(tile, 16); v = np.arange(0x800); d = ((v - 0x600 + 0x400) & 0x7ff) - 0x400
            # with both edges 200: the body from -200 to 1ff, the edges outside
            index = np.where(d >= 0x200, d, np.where(d < -0x200, 0x400 + d, 0x400 | ((d >= 0) << 9) | (d & 0x1ff)))
            pen = road_model.tile_pixels(gfx, t, index)
            white = [along(board.classes("pen_%03x_%d" % (t, k)), scenes["pen_%03x_%d" % (t, k)], lambda c: c == 7)[1] > 0.5
                     for k in range(4)]
            # the picture is drawn from high v to low v. A run of pen k starts where its scene turns white
            seen = {(int(i), k) for k in range(4) for i in v if white[k][i] and not white[k][(i + 1) & 0x7ff]}
            data = {(int(i), int(pen[i])) for i in v if pen[i] != pen[(i + 1) & 0x7ff]}
            print("tile %03x: %d runs in the data, %d of them start at the same place on the board, %d do not; "
                  "%d starts on the board are not in the data" % (t, len(data), len(seen & data), len(data - seen), len(seen - data)))
            print("   not seen:", " ".join("%03x:%d" % p for p in sorted(data - seen)[:30]))
            print("   not in the data:", " ".join("%03x:%d" % p for p in sorted(seen - data)[:30]))
