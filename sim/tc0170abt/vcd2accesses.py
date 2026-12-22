#!/usr/bin/env python3
"""Converts captures of the TC0170ABT's signals to the input of the replay test.

    vcd2accesses.py COUNT FILE... > captures.txt

COUNT is the number of accesses to use from each file, 0 for all of them. The files are from the
logic analyzer, see "Measuring the timing" in docs/discoveries.md. They need these names:
CLK, mSEL, mDTACK, sSEL, sDTACK, WE19 and WE20.
"""
import bisect
import os
import sys

PERIOD = 1000 / 12


def load(path):
    names, events, time = {}, [], 0
    for line in open(path):
        line = line.strip()
        if line.startswith("$var"):
            parts = line.split()
            names[parts[3]] = parts[4]
        elif line.startswith("#"):
            time = int(line[1:]) / 1000  # dsl-capture writes ps, whatever the timescale is
        elif line and line[0] in "01" and line[1:] in names:
            events.append((time, names[line[1:]], int(line[0])))
    return events


def low_pulses(events, name, gap, shortest):
    """(fall, rise) of each time that a signal is low, without glitches"""
    pulses, fall = [], None
    for time, signal, value in events:
        if signal != name:
            continue
        if value == 0:
            fall = time
        elif fall is not None:
            if pulses and fall - pulses[-1][1] < gap:
                pulses[-1][1] = time
            else:
                pulses.append([fall, time])
            fall = None
    return [p for p in pulses if p[1] - p[0] >= shortest]


def fit_clock(events):
    """Time of a falling edge and the period"""
    rise, falls = 0, []
    for time, signal, value in events:
        if signal != "CLK":
            continue
        if value:
            if not falls or time - falls[-1] > 15:
                rise = time
        elif time - rise > 20:
            falls.append(time)
    index = [0]
    for a, b in zip(falls, falls[1:]):
        index.append(index[-1] + round((b - a) / PERIOD))
    period = (falls[-1] - falls[0]) / index[-1]
    offsets = sorted(f - falls[0] - i * period for f, i in zip(falls, index))
    return falls[0] + offsets[len(offsets) // 2], period


def accesses(path):
    events = load(path)
    start, period = fit_clock(events)
    number = lambda time: int((time - start) // period)
    writes = {n: low_pulses(events, n, 5, 16) for n in ("WE19", "WE20")}
    falls = {n: [p[0] for p in w] for n, w in writes.items()}

    def write_enable(name, after, before):
        i = bisect.bisect_left(falls[name], after)
        return falls[name][i] if i < len(falls[name]) and falls[name][i] < before else None

    result = []
    for cpu in "ms":
        dtacks = [p[0] for p in low_pulses(events, cpu + "DTACK", 80, 20)]
        for fall, rise in low_pulses(events, cpu + "SEL", 80, 100):
            i = bisect.bisect_left(dtacks, fall)
            if i == len(dtacks) or dtacks[i] >= rise:
                continue
            even, odd = (write_enable(n, dtacks[i], rise) for n in ("WE19", "WE20"))
            kind = "w" if even and odd else "e" if even else "o" if odd else "r"
            we = number(even or odd) if even or odd else -1
            if kind == "e" and we - number(dtacks[i]) > 4:
                kind = "t"  # the write of a TAS is much later
            result.append((fall, rise, cpu, kind, number(fall), number(rise), number(dtacks[i]), we))
    result.sort()
    # Leave out the ends, the accesses of the other CPU could be missing there. The first one must not
    # be waiting for one that was left out
    first = next(i for i in range(4, len(result)) if result[i][0] > max(r[1] for r in result[:i]))
    return result[first:-4]


def main():
    count = int(sys.argv[1])
    print("# Captured on an S.C.I. board and converted with vcd2accesses.py, see replay.cpp")
    for path in sys.argv[2:]:
        found = accesses(path)
        if count:
            found = found[:count]
        first = found[0][4]
        print(f"[{os.path.splitext(os.path.basename(path))[0]}]")
        for _, _, cpu, kind, *times in found:
            print(cpu, kind, *(t - first if t >= 0 else -1 for t in times))


if __name__ == "__main__":
    main()
