#!/usr/bin/env python3
"""road_board.py SCENES.json OUTDIR [NAME...]: show the scenes of road_test.py on the board, which has to
run the road_test page, and save a capture of each as OUTDIR/NAME.png. Run it where the PicoROMs are.
The picture comes from util/video_view.py, which has to run there too (VIDEO_VIEW, default
http://localhost:8765): the 320x240 pixels of the board, the mean of 4 frames, black at 0 and white at 255."""
import sys, time, json, os, urllib.request
import pypicorom

SERVER = os.environ.get("VIDEO_VIEW", "http://localhost:8765")

scenes = json.load(open(sys.argv[1])); out = sys.argv[2]; only = sys.argv[3:]
os.makedirs(out, exist_ok=True)
rom = pypicorom.open("cpua_low0"); rom.start_comms(0x1fc00); time.sleep(0.25)

def send(cmd, timeout=6):
    rom.write((cmd + "\n").encode()); o = b""; end = time.time() + timeout
    while time.time() < end and b"\n" not in o: o += bytes(rom.read() or b"")
    return o.decode(errors="replace").strip()

def shot():
    """the board's pixels as PNG, from frames that the card gave after now"""
    return urllib.request.urlopen(SERVER + "/board.png?fresh=1&skip=3&mean=4&full=1", timeout=30).read()

palette = None; start = time.time()
for s in scenes:
    if only and s["name"] not in only: continue
    bad = []
    cmds = ["Z"] + (s["palette_commands"] if s["palette_commands"] != palette else []) + s["commands"]
    palette = s["palette_commands"]
    for c in cmds:
        a = send(c)
        if a != "OK": bad.append((c, a))
    a = send("C")
    ok = a == "OK %08X" % s["checksum"]
    time.sleep(0.15)       # the board takes a frame or two, and the scaler one more
    open("%s/%s.png" % (out, s["name"]), "wb").write(shot())
    print("%-16s %3d commands, checksum %s%s" % (s["name"], len(cmds), "ok" if ok else "WRONG: " + a,
                                                  " failed: %s" % bad[:3] if bad else ""), flush=True)
rom.end_comms()
print("%.0f s" % (time.time() - start))
