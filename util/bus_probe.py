#!/usr/bin/env python3
"""Shows wait states from logic analyzer captures of the bus_probe page in testroms.

    uv run --no-project --with numpy util/bus_probe.py m|s FILE.vcd...

m is for captures of the page's m command, where the main CPU repeats an access, and s for the sub
CPU. The files need mSEL, sSEL and WE19, see "Measuring the timing" in docs/discoveries.md. 100 MS/s
for 0.3 seconds is enough.

For each file this prints how often each number of wait states was seen. If there are any, it also
prints when DTACK came along a line: the pixels, counted from the vblank interrupt, where the CPU
saw it. A chip that only lets the CPU in at fixed times has gaps there.
"""
import bisect
import collections
import sys

import numpy as np

CLOCK = 1000 / 12  # ns
PIXEL = 4000 / 26.686
LINE, FRAME = 424, 424 * 262


def load(path):
    names, events, time = {}, collections.defaultdict(list), 0
    for line in open(path):
        if line.startswith("$var"):
            parts = line.split()
            names[parts[3]] = parts[4]
        elif line[0] == "#":
            time = int(line[1:]) / 1000  # dsl-capture writes ps
        elif line[0] in "01" and line[1:].strip() in names:
            events[names[line[1:].strip()]].append((time, line[0] == "1"))
    return events


def low_pulses(events, gap, shortest):
    pulses, fall = [], None
    for time, value in events:
        if not value:
            fall = time
        elif fall is not None:
            if pulses and fall - pulses[-1][1] < gap:
                pulses[-1][1] = time
            else:
                pulses.append([fall, time])
            fall = None
    return [p for p in pulses if p[1] - p[0] >= shortest]


def probes(events, cpu):
    """Time and wait states of every access, and the times of the other CPU's interrupts"""
    writes = [p[0] for p in low_pulses(events["WE19"], 5, 16)]
    selects = low_pulses(events[cpu + "SEL"], 30, 40)
    even = []
    for fall, rise in selects:
        i = bisect.bisect_left(writes, fall)
        even.append(i < len(writes) and writes[i] < rise)

    interrupts, last = [], -1e9
    for fall, _ in low_pulses(events["sSEL" if cpu == "m" else "mSEL"], 30, 40):
        if fall - last > 20000:
            interrupts.append(fall)
        last = fall

    # Between the two markers there are 13.5 clocks if the access takes 8, with its fetch. An interrupt
    # in between takes far longer
    result = []
    for i in range(len(selects) - 1):
        clocks = (selects[i + 1][0] - selects[i][1]) / CLOCK
        if even[i] and not even[i + 1] and clocks < 60:
            result.append((selects[i][1], round(clocks - 13.56)))
    return np.array(result), np.array(interrupts)


def fit_pixel(times, waits):
    """The two crystals are not exact. With the right pixel clock the waits only depend on the position
    in a block of 8 pixels"""
    best = None
    for ppm in np.arange(-40, 40, 0.1):
        pixel = PIXEL * (1 + ppm * 1e-6)
        k = (times / pixel % 8 * 8).astype(int)
        count = np.maximum(np.bincount(k, minlength=64), 1)
        error = (waits**2).sum() - (np.bincount(k, waits, 64) ** 2 / count).sum()
        if best is None or error < best[0]:
            best = error, pixel
    return best[1]


def main():
    cpu = sys.argv[1]
    for path in sys.argv[2:]:
        result, interrupts = probes(load(path), cpu)
        times, waits = result[:, 0], result[:, 1]
        counts = collections.Counter(waits.astype(int))
        print(f"{path}: {len(waits)} accesses, average {waits.mean():.2f} wait states")
        print("  " + "  ".join(f"{w}: {100 * n / len(waits):.1f}%" for w, n in sorted(counts.items())))
        if waits.std() < 0.1 or not len(interrupts):
            continue
        pixel = fit_pixel(times, waits)
        frames = interrupts / pixel
        start = frames[0] + ((frames - frames[0] + FRAME / 2) % FRAME - FRAME / 2).min()
        # The access starts 5.5 clocks after the marker and DTACK is sampled 1.5 clocks later
        position = (times + (5.5 + 1.5 + waits) * CLOCK) / pixel - start
        columns = np.bincount((position % LINE).astype(int), minlength=LINE)
        for i in range(0, LINE, 32):
            print(f"  {i:3d} " + " ".join(f"{n:4d}" for n in columns[i : i + 32]))


if __name__ == "__main__":
    main()
