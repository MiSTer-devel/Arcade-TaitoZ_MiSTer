#!/usr/bin/env python3
"""Draws the scenes of util/road_test.py in the simulator, with the road_test page of testroms running, and
compares the screen with util/road_model.py. This is for the whole video path. sim/tc0150rod does the same
for the chip on its own, with the CPU interface.

  road_scenes.py [JOBS]     from the directory sim. Needs roms/sci.zip and the page:
                            make -C testroms TARGET=sci_test START_PAGE=road_test

On the screen the road is at the model's column c + 1 and the text at c + 2. The model does not have column
319 of the screen, so that is not compared. Needs numpy and pillow."""
import os, subprocess, sys, tempfile
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../util"))
import road_model, road_test

ROMS = "../testroms/build/sci_test_road_test/sci"
MARKS = ((1, 2), (38, 2), (1, 29), (38, 29), (20, 1), (20, 30))
jobs = int(sys.argv[1]) if len(sys.argv) > 1 else 4

def expected(gfx, scene):
    index = np.full((240, 320), -1)
    index[:, :319] = road_model.render(gfx, scene.road)[:, 1:]
    colors = np.zeros((4097, 3), int)
    for k, v in scene.palette.items(): colors[k] = [v & 31, v >> 5 & 31, v >> 10 & 31]
    colors[4096] = colors[0]        # index -1, no road
    img = colors[index]
    for tx, ty in MARKS: img[ty * 8 - 8:ty * 8, max(0, tx * 8 - 10):tx * 8 - 2] = colors[1]
    return img[:, :319]

gfx = road_model.load_gfx(os.path.join(HERE, "../roms/sci.zip"))
scenes = list(road_test.scenes())
assert os.path.exists(os.path.join(HERE, ROMS)), "the road_test page is not built"

with tempfile.TemporaryDirectory() as tmp:
    running = []
    for job in range(jobs):
        script = "%s/%d.txt" % (tmp, job)
        with open(script, "w") as f:
            f.write("rom-path %s\nload-game sci_test\nreset 100\nrun-frames 20\n" % ROMS)
            for i in range(job, len(scenes), jobs):
                palette = np.zeros(4096, ">u2")
                for k, v in scenes[i].palette.items(): palette[k] = v
                np.array(scenes[i].road, ">u2").tofile("%s/%d.road" % (tmp, i))
                palette.tofile("%s/%d.color" % (tmp, i))
                f.write("load-memory road:%s/%d.road\nload-memory color:%s/%d.color\n" % (tmp, i, tmp, i))
                f.write("run-frames 1\nscreenshot %s/%d.png\n" % (tmp, i))
        running.append(subprocess.Popen(["./sim", "--headless", "--script", script], cwd=HERE, stdout=subprocess.DEVNULL))
    for p in running: assert p.wait() == 0

    bad = 0
    for i, scene in enumerate(scenes):
        img = np.array(Image.open("%s/%d.png" % (tmp, i)).convert("RGB")).astype(int)[:, :319] >> 3
        diff = (img != expected(gfx, scene)).any(axis=2)
        if diff.any():
            bad += 1
            ys, xs = np.nonzero(diff)
            print("%4d %-16s %6d pixels differ, lines %d-%d, columns %d-%d" %
                  (i, scene.name, diff.sum(), ys.min(), ys.max(), xs.min(), xs.max()))
print("%d of %d scenes are the same as the model" % (len(scenes) - bad, len(scenes)))
sys.exit(bad != 0)
