#!/usr/bin/env python3
"""sprite_board.py [--reset] [--shot OUT.png] ["CMD;CMD..."]: send commands to the chasehq_sprite test ROM, print
the answers, and save a frame of util/video_view.py.

The commands are in testroms/sprite/main_chasehq.s. V, Q and D keep running until the next command. --reset
restarts the board first, with the reset pin of the PicoROM in RESET (default cpub_1). Needs pypicorom."""
import argparse, os, sys, time, urllib.request
import pypicorom

SERVER = os.environ.get("VIDEO_VIEW", "http://localhost:8765")

class Board:
    def __init__(self, reset=False):
        self.rom = pypicorom.open("cpua_low0"); self.running = False
        if reset:
            pin = pypicorom.open(os.environ.get("RESET", "cpub_1"))
            pin.set_parameter("reset", "low"); time.sleep(0.2); pin.set_parameter("reset", "z"); time.sleep(2.5)
        self.rom.start_comms(0x1fc00); time.sleep(0.25)
        self.rom.write(b"\n"); time.sleep(0.05)     # ends a V or Q of an earlier session
        while self.rom.read(): pass

    def answer(self, timeout=5):
        out = b""; end = time.time() + timeout
        while not out.endswith(b"OK\n"):
            if time.time() > end: raise TimeoutError("no answer, got %r" % out)
            data = self.rom.read()
            if data: out += bytes(data)
            else: time.sleep(0.002)
        return out[:-3].decode("latin1")

    def send(self, cmd):
        if self.running: self.rom.write(b"\n"); self.answer(); self.running = False
        self.rom.write(cmd.encode() + b"\n")
        if cmd[0] in "VQD": self.running = True; return ""
        return self.answer()

    def close(self): self.rom.end_comms()

def shot(path):
    with open(path, "wb") as f: f.write(urllib.request.urlopen(SERVER + "/image.png?fresh=1", timeout=10).read())

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("commands", nargs="?", default="")
    ap.add_argument("--reset", action="store_true"); ap.add_argument("--shot")
    a = ap.parse_args(); board = Board(a.reset)
    try:
        for cmd in filter(None, (c.strip() for c in a.commands.split(";"))):
            print(cmd); sys.stdout.write(board.send(cmd))
        if a.shot: shot(a.shot)
    finally: board.close()
