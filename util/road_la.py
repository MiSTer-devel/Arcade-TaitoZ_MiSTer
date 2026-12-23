#!/usr/bin/env python3
"""road_la.py SCENES.json OUTDIR NAME...: show each scene on the board (road_test page) and capture the
logic analyser (dslogic-cli) to OUTDIR/NAME.vcd.gz.

road_la.py --probe OUTDIR NAME COMMAND [NAME COMMAND...]: the same for commands of the bus_probe page, like
"s b" for the sub CPU reading the road RAM all the time.

Channels 0-7 are A7-A0 of the road ROM (pins 2-9 of c09-07). 8-13 are on one of the road RAM chips: /OE, /WE,
A0, A1, A10, A11. 14 is the road's select (IC2 pin 19), 15 was meant to be its DTACK (it never moves), 16
VSYNC and 17 HSYNC. Run it where the PicoROMs and the analyser are. util/road_fetch.py and util/road_ram.py
read the files."""
import sys, time, json, os, subprocess
import pypicorom
D = os.path.expanduser("~/opt/dslogic-cli-linux-x86_64/dslogic-cli")
NAMES = "0=A7,1=A6,2=A5,3=A4,4=A3,5=A2,6=A1,7=A0,8=OE,9=WE,10=RA0,11=RA1,12=RA10,13=RA11,14=ROAD,15=DTACK,16=VB,17=HS"
probe = sys.argv[1] == "--probe"
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
rom = pypicorom.open("cpua_low0"); rom.start_comms(0x1fc00); time.sleep(0.25)
def send(cmd, timeout=6):
    rom.write((cmd + "\n").encode()); o = b""; end = time.time() + timeout
    while time.time() < end and b"\n" not in o: o += bytes(rom.read() or b"")
    return o.decode(errors="replace").strip()
def capture(name, samples):
    f = "%s/%s.vcd" % (out, name)
    p = subprocess.run([D, "-d", "0", "-c", "0-17", "--name", NAMES, "-r", os.environ.get("RATE", "100M"),
                        "-n", os.environ.get("N", samples), "--threshold", "1.5", "-f", "vcd", "-o", f],
                       capture_output=True, text=True)
    subprocess.run(["gzip", "-f", f])
    return "%d %s" % (p.returncode, p.stderr.strip()[-200:])
if probe:
    for name, cmd in zip(sys.argv[3::2], sys.argv[4::2]):
        a = send(cmd); time.sleep(0.3)
        print(name, cmd, a, capture(name, "8M"), flush=True)
else:
    scenes = json.load(open(sys.argv[1])); only = sys.argv[3:]
    for s in scenes:
        if s["name"] not in only: continue
        cmds = ["Z"] + s["palette_commands"] + s["commands"]
        bad = [c for c in cmds if send(c) != "OK"]
        a = send("C"); ok = a == "OK %08X" % s["checksum"]
        time.sleep(0.2)
        print(s["name"], "checksum", "ok" if ok else "WRONG " + a, "bad" if bad else "", capture(s["name"], "4M"), flush=True)
rom.end_comms()
