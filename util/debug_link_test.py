#!/usr/bin/env python3
"""Test testroms/debug_link.c on a real board, through a PicoROM (pypicorom).

The board has to be running a testrom built with START_PAGE=debug_link."""
import argparse
import random
import re
import sys
import time

import pypicorom

ADDR = 0x1fc00          # DEBUG_LINK_DEVICE_ADDR

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--name", default="cpua_low0", help="PicoROM in the even byte socket")
ap.add_argument("--repeat", type=int, default=1, help="repeat the echo tests")
ap.add_argument("--reconnects", type=int, default=300)
a = ap.parse_args()

rnd = random.Random(1)
fails = 0


def result(name, ok, info=""):
    global fails
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {info}", flush=True)
    if not ok:
        reconnect(0.1)


def reconnect(delay):
    rom.end_comms()
    time.sleep(delay)
    rom.start_comms(ADDR)


def read_until(done, timeout=2.0):
    """Read until done(data) or nothing has arrived for timeout seconds"""
    got = bytearray()
    end = time.time() + timeout
    while not done(got) and time.time() < end:
        d = rom.read()
        if d:
            got += bytes(d)
            end = time.time() + timeout
    return bytes(got)


def drain(t=0.05):
    return read_until(lambda g: False, t)


def command(text, timeout=2.0):
    rom.write(text.encode() + b"\n")
    return read_until(lambda g: g.endswith(b"\n"), timeout).decode("latin1").rstrip("\n")


def echo(cmd, data, chunk, window):
    rom.write(f"{cmd} {len(data)}\n".encode())
    got = bytearray()
    sent = 0
    end = time.time() + 2
    while len(got) < len(data) and time.time() < end:
        if sent < len(data) and sent - len(got) + chunk <= window:
            rom.write(data[sent:sent + chunk])
            sent = min(sent + chunk, len(data))
        d = rom.read()
        if d:
            got += bytes(d)
            end = time.time() + 2
    return bytes(got) + drain(0.02)


def compare(want, got):
    if want == got:
        return f"{len(got)} bytes"
    n = next((i for i, (x, y) in enumerate(zip(want, got)) if x != y), min(len(want), len(got)))
    return f"got {len(got)} of {len(want)} bytes, first difference at {n}"


rom = pypicorom.open(a.name)
rom.set_parameter("reset", "low")
time.sleep(0.3)
rom.set_parameter("reset", "z")     # start without a link so that the inactive test runs
time.sleep(4)
rom.start_comms(ADDR)

r = command("ping 1", 5)
result("first command", r == "pong 1", r)
print("      FIFOs:", command("info"))

r = command("inactive")
result("nothing waits without a link", r == "getc -1 putc -1 read 0 write 0 readline -1 flush 0 ok", r)

for n in (1, 255, 256, 257, 5000):
    want = bytes(i & 0xff for i in range(n))
    rom.write(f"source {n}\n".encode())
    g = read_until(lambda g: len(g) >= n) + drain()
    result(f"putc {n}", g == want, compare(want, g))

data = bytes(range(256)) + bytes(rnd.randrange(256) for _ in range(7936))
for cmd in ("echo", "getc") * a.repeat:
    for chunk, window in ((1, 1), (1, 32), (7, 28), (16, 48), (64, 64)):
        if cmd == "echo" and window < 16:
            continue    # it reads 16 bytes before it writes
        d = data[:512] if window == 1 else data
        t = time.time()
        g = echo(cmd, d, chunk, window)
        result(f"{cmd}, writes of {chunk}, {window} in flight", g == d,
               f"{compare(d, g)}, {len(g) / (time.time() - t):.0f} bytes/s")

for n in (64, 1000, 8192):
    rom.write(f"sink {n}\n".encode())
    rom.write(data[:n])
    g = read_until(lambda g: g.endswith(b"\n")).decode("latin1").strip()
    result(f"sink, one write of {n}", g == f"sum {sum(data[:n])}", g)

for size, text, want in ((64, "hello world\n", "11:hello world"), (64, "hello\r\n", "5:hello"), (64, "\n", "0:"),
                         (64, "a\rb\n", "3:a\rb"), (6, "abcde\nping 5\n", None)):
    rom.write(f"line {size}\n{text}".encode())
    g = read_until(lambda g: g.endswith(b"\n")).decode("latin1").rstrip("\n")
    if want is None:
        # full before the newline is seen, so the next line is empty
        want = "5:abcde"
        g2 = read_until(lambda g: b"pong" in g and g.endswith(b"\n")).decode("latin1")
        result("readline, line as long as the buffer", g == want and "pong 5" in g2, repr(g) + " " + repr(g2))
    else:
        result(f"readline {text!r}", g == want, repr(g))

# What arrives while the program is busy has to wait in the PicoROM and in the FIFO
rom.write(b"stall 30\necho 40\n" + data[:40])
g = read_until(lambda g: len(g) >= 40) + drain()
result("data sent while the program is busy", g == data[:40], compare(data[:40], g))

# The host does not read for a while, so both FIFOs are full
rom.write(b"source 3000\n")
time.sleep(1)
want = bytes(i & 0xff for i in range(3000))
g = read_until(lambda g: len(g) >= 3000) + drain()
result("host is slow to read", g == want, compare(want, g))

# Leave the program blocked in each of the functions, then disconnect
for name, cmd in (("read", b"echo 100\nabc"), ("getc", b"getc 100\nabc"), ("readline", b"line 60\nabc"),
                  ("half a command", b"pin"), ("putc", b"source 30000\n")):
    ok = 0
    for delay in (0.3, 0.05, 0.02, 0.005, 0):
        rom.write(cmd)
        time.sleep(0.05)
        reconnect(delay)
        drain(0.05)
        n = rnd.randrange(1000)
        r = command(f"ping {n}")
        if r == f"pong {n}":
            ok += 1
        else:
            print("     ", name, delay, repr(r))
            reconnect(0.1)
    result(f"disconnect during {name}", ok == 5, f"{ok}/5")

ok = 0
bad = []
for i in range(a.reconnects):
    cmd = rnd.choice((b"", b"p", b"ping 3\n", b"echo 50\nabcdefg", b"getc 9\nabcdefghi", b"source 700\n", b"line 20\nxyz"))
    if cmd:
        rom.write(cmd)
    time.sleep(rnd.choice((0, 0, 0.001, 0.003, 0.02)))
    reconnect(rnd.choice((0, 0, 0.001, 0.005, 0.03)))
    drain(0.05)     # what is left from before can still arrive
    r = command(f"ping {i}", 1)
    if r == f"pong {i}":
        ok += 1
    else:
        bad.append((i, cmd, r))
        reconnect(0.1)
        drain()
result("random reconnects", not bad, f"{ok}/{a.reconnects} {bad[:4]}")

rom.end_comms()
print("ALL PASSED" if not fails else f"{fails} FAILED")
sys.exit(fails != 0)
