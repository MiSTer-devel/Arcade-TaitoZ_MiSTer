#!/usr/bin/env python3
"""Writes the scenes of util/road_test.py and how util/road_model.py draws them, for rod_test.

  scenes.py ROM_ZIP OUT_ROM OUT_SCENES

Needs numpy."""
import os, sys, zipfile
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../util"))
import road_model, road_test

open(sys.argv[2], "wb").write(zipfile.ZipFile(sys.argv[1]).read("c09-07.15"))
gfx = road_model.load_gfx(sys.argv[1])
with open(sys.argv[3], "wb") as f:
    for s in road_test.scenes():
        f.write(s.name.encode().ljust(32, b"\0"))
        f.write(np.array(s.road, "<u2").tobytes())
        f.write((road_model.render(gfx, s.road) & 0xffff).astype("<u2").tobytes())
