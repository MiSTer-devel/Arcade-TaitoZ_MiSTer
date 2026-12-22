#!/usr/bin/env python3
"""Run the bus_scan page of sci_test. The main CPU hangs on addresses without a DTACK, this
resets the board when that happens until the scan is finished.

It takes about 10 minutes for S.C.I.

bus_scan.py LOG [--name cpua_low0] [--addr 1fc00] [--quiet 1.0]"""
import argparse, time
import pypicorom

ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--name", default="cpua_low0")
ap.add_argument("--addr", type=lambda x: int(x, 16), default=0x1fc00)
ap.add_argument("--quiet", type=float, default=1.0, help="seconds without output before a reset")
a = ap.parse_args()

rom = pypicorom.open(a.name)
def reset():
    # The link has to be opened again, or the output after the second reset does not arrive
    rom.end_comms()
    rom.set_parameter("reset", "low")
    time.sleep(0.05)
    rom.start_comms(a.addr)
    rom.set_parameter("reset", "z")

text = ""
resets = 0
booted = False
rom.start_comms(a.addr)
try:
    reset()
    last = start = time.time()
    while not text.endswith("\nEND\n") and time.time() - start < 1500:
        data = rom.read()
        if data:
            text += bytes(data).decode("latin1")
            last = time.time()
            booted = booted or "FROM" in text[-30:]
        elif "\nSUB\n" not in text and time.time() - last > (a.quiet if booted else 4):
            reset()
            booted = False
            resets += 1
            last = time.time()
        else:
            time.sleep(0.002)
finally:
    rom.end_comms()
    rom.set_parameter("reset", "z")
open(a.log, "w").write(text)
print(f"{resets} resets, {time.time() - start:.0f} seconds")
print(text[text.find("\nSUB\n"):])
