#!/usr/bin/env python3
"""road_la.py SCENES.json OUTDIR NAME...: show each scene on the board (road_test page) and capture the
logic analyser (dslogic-cli) to OUTDIR/NAME.vcd.gz: channels 0-7 are A7-A0 of the road ROM (pins 2-9 of
c09-07), 8 HSYNC, 9 VSYNC. Run it where the PicoROMs and the analyser are. util/road_fetch.py reads the files."""
import sys, time, json, os, subprocess
import pypicorom
D = os.path.expanduser("~/opt/dslogic-cli-linux-x86_64/dslogic-cli")
scenes = json.load(open(sys.argv[1])); out = sys.argv[2]; only = sys.argv[3:]
os.makedirs(out, exist_ok=True)
rom = pypicorom.open("cpua_low0"); rom.start_comms(0x1fc00); time.sleep(0.25)
def send(cmd, timeout=6):
    rom.write((cmd + "\n").encode()); o = b""; end = time.time() + timeout
    while time.time() < end and b"\n" not in o: o += bytes(rom.read() or b"")
    return o.decode(errors="replace").strip()
palette = None
for s in scenes:
    if s["name"] not in only: continue
    cmds = ["Z"] + s["palette_commands"] + s["commands"]
    bad = [c for c in cmds if send(c) != "OK"]
    a = send("C"); ok = a == "OK %08X" % s["checksum"]
    time.sleep(0.2)
    f = "%s/%s.vcd" % (out, s["name"])
    p = subprocess.run([D, "-d", "0", "-c", "0-9", "--name", "0=A7,1=A6,2=A5,3=A4,4=A3,5=A2,6=A1,7=A0,8=HS,9=VB",
                        "-r", os.environ.get("RATE", "100M"), "-n", os.environ.get("N", "4M"), "--threshold", "1.5", "-f", "vcd", "-o", f],
                       capture_output=True, text=True)
    subprocess.run(["gzip", "-f", f])
    print(s["name"], "checksum", "ok" if ok else "WRONG " + a, "bad" if bad else "", p.returncode, p.stderr.strip()[-200:], flush=True)
rom.end_comms()
