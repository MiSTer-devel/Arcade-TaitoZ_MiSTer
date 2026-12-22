#!/usr/bin/env python3
"""capture_frame.py OUT.png "CMD[;CMD...]" [FRAMES]: send the commands to the page of testroms that runs on
the board (debug_link) and save a frame of the screen. With FRAMES, save that many frames in a row as
OUT_nn.png. Run it where the PicoROMs are.

The frames come from util/video_view.py (VIDEO_VIEW, default http://localhost:8765), as the capture card
gives them. For the board's own 320x240 pixels use its /board.png. Needs numpy and opencv for FRAMES."""
import sys, time, os, io, urllib.request
import pypicorom

SERVER = os.environ.get("VIDEO_VIEW", "http://localhost:8765")
out, cmd = sys.argv[1], sys.argv[2]; frames = int(sys.argv[3]) if len(sys.argv) > 3 else 1
rom = pypicorom.open("cpua_low0"); rom.start_comms(0x1fc00); time.sleep(0.25)
for c in cmd.split(";"):
    if not c: continue
    rom.write((c + "\n").encode()); o = b""; end = time.time() + 4
    while time.time() < end and b"\n" not in o: o += bytes(rom.read() or b"")
    print(c, o)
rom.end_comms()
time.sleep(0.15)
if frames == 1:
    open(out, "wb").write(urllib.request.urlopen(SERVER + "/image.png?fresh=1&skip=3", timeout=30).read())
else:
    import numpy as np, cv2
    data = np.load(io.BytesIO(urllib.request.urlopen(SERVER + "/record.npz?fresh=1&skip=3&frames=%d" % frames, timeout=120).read()))
    for i, f in enumerate(data["frames"]): cv2.imwrite(out.replace(".png", "_%02d.png" % i), f[..., ::-1])
print("saved", frames)
