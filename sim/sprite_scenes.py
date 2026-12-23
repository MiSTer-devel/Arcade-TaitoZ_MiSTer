#!/usr/bin/env python3
"""Draws the scenes of util/sprite_test.py in the simulator, with the road_test page of testroms running, and
compares the screen with util/sprite_model.py, which matches an S.C.I. board.

  sprite_scenes.py [JOBS [DIR [NAME...]]]
                            from the directory sim, DIR gets the pictures. Needs roms/sci.zip and the page:
                            make -C testroms TARGET=sci_test START_PAGE=road_test

Vertical zoom above 95 is not compared, the board does odd things there that the model does not have. Also
not compared are the numbers that the page writes. Needs numpy and pillow."""
import os, subprocess, sys, tempfile
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../util"))
import sprite_model, sprite_test
from sprite_test import sprite, WHITE, RED

ROMS = "../testroms/build/sci_test_road_test/sci"
MARKS = ((1, 2), (38, 2), (1, 29), (38, 29), (20, 1), (20, 30))
SLOTS = 518 * 172           # that a list has, 4 for each line of a sprite and at least 16 for a sprite
jobs = int(sys.argv[1]) if len(sys.argv) > 1 else 4

def limit(first, height, empty=0):
    """first sprites of the full height and then one with height lines, for the end of the list's time"""
    return [sprite(0, 0x100, zoomy=0)] * empty + [sprite(0, 0x100)] * first + [sprite(40, 60, zoomy=height - 1), sprite(120, 60)]

def limited(words):
    """The list with what is left of it at the end of the time, as {sprite: lines}"""
    slots, out = SLOTS, {}
    for n in range(512):
        height = (words[n * 4] >> 9 & 63) + 1
        out[n] = min(height, max(0, slots // 4))
        slots -= 4 * max(4, height)
    return out

scenes = {n: sprite_test.words(e) for n, e in sprite_test.scenes().items() if n not in
          ("zy_8", "zy_9", "zy_10", "zyf_8", "zyf_9", "zyf_10")}
for name, args in (("end_a", (347, 64)), ("end_b", (346, 64)), ("end_c", (347, 20)), ("end_d", (340, 33, 30)), ("end_e", (345, 7, 11))):
    scenes[name] = sum(limit(*args), [])
scenes["many"] = sum([sprite(i * 37 % 330, i * 53 % 240, zoomx=i % 64, zoomy=i % 64, tile=(1654, 1200, 900)[i % 3], behind=i & 1,
                             color=(0x80, WHITE, RED)[i % 7 % 3], flipx=i >> 2 & 1, flipy=i >> 3 & 1) for i in range(512)], [])

roms = sprite_model.Roms(os.path.join(HERE, "../roms/sci.zip"))
render_lines = sprite_model.lines

def expected(words):
    words = (words + [0] * 2048)[:2048]
    left = limited(words)
    # The model draws whole sprites, so give it one at a time and only the last lines of it
    index = np.zeros((240, 320), int)
    for n in range(512):
        w = words[n * 4:n * 4 + 4]
        if not any(w): continue
        sprite_model.lines = lambda r, z, f: [l for l in render_lines(r, z, f) if l[0] >= 64 - left[n]]
        one = sprite_model.render(roms, w)[0]
        index = np.where(one > 0, one, index)
    sprite_model.lines = render_lines
    colors = np.zeros((4096, 3), int)
    for k, v in sprite_test.palette().items(): colors[k] = [v & 31, v >> 5 & 31, v >> 10 & 31]
    return colors[index]

assert os.path.exists(os.path.join(HERE, ROMS)), "the road_test page is not built"
names = [n for n in scenes if not sys.argv[3:] or n in sys.argv[3:]]
palette = np.zeros(4096, ">u2")
for k, v in sprite_test.palette().items(): palette[k] = v
palette[1] = 0x7fff

with tempfile.TemporaryDirectory() as tmp:
    palette.tofile(tmp + "/color")
    running = []
    for job in range(jobs):
        script = "%s/%d.txt" % (tmp, job)
        with open(script, "w") as f:
            f.write("rom-path %s\nload-game sci_test\nreset 100\nrun-frames 20\n" % ROMS)
            for name in names[job::jobs]:
                np.array((scenes[name] + [0] * 8192)[:8192], ">u2").tofile("%s/%s.obj" % (tmp, name))
                f.write("load-memory obj:%s/%s.obj\nload-memory color:%s/color\n" % (tmp, name, tmp))
                f.write("run-frames 5\nscreenshot %s/%s.png\n" % (tmp, name))
        running.append(subprocess.Popen(["./sim", "--headless", "--script", script], cwd=HERE, stdout=subprocess.DEVNULL))
    for p in running: assert p.wait() == 0

    bad = 0
    for name in names:
        img = np.array(Image.open("%s/%s.png" % (tmp, name)).convert("RGB")).astype(int) >> 3
        want = expected(scenes[name])
        diff = (img != want).any(axis=2)
        for tx, ty in MARKS: diff[ty * 8 - 8:ty * 8, max(0, tx * 8 - 10):tx * 8 - 2] = False
        if diff.any():
            bad += 1
            ys, xs = np.nonzero(diff)
            print("%-8s %6d of %d pixels differ, lines %d-%d, columns %d-%d" %
                  (name, diff.sum(), want.any(axis=2).sum(), ys.min(), ys.max(), xs.min(), xs.max()))
        if len(sys.argv) > 2: Image.fromarray(np.vstack([img, want]).astype("u1") << 3).save("%s/%s.png" % (sys.argv[2], name))
print("%d of %d scenes are the same as the model" % (len(names) - bad, len(names)))
sys.exit(bad != 0)
