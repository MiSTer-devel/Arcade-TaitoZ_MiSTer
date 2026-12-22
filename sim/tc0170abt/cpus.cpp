// Runs cpus.s on two 68000s that are connected to the TC0170ABT. The program checks the data that it
// reads and this checks the same at the pins, along with the number of wait states.

#include "Vabt_cpus.h"
#include "verilated.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>

// Wait states on the board when the RAM is free, for the main and the sub CPU
static const int kFreeWaits[2] = { 1, 2 };

// Wait states on the board by how many clocks the CPU was later than the other one, if the other one
// did not have to wait itself. See "Arbitration and wait states" in docs/discoveries.md
static const int kCollisionWaits[2][5] = { { -1, 5, 4, 3, 2 }, { 6, 5, 4, 3, 2 } };

struct Cpu
{
    int addr, dout, din, ds;
    bool as, rw, cs;

    // The current or last access
    bool active = false;
    long start = 0, end = 0, waits = 0;
    int accessAddr = 0, accessDout = 0, accessDs = 0, accessDin = 0;
    bool accessRw = true;
    bool accessRead = false;    // it started with a read, so it is a TAS if accessRw is false
    int tasDin = 0;

    // The last access that is finished
    long lastStart = -10, lastEnd = -10, lastWaits = 0;
    bool lastTas = false;
    bool done = false;
};

static int sErrors = 0;

#define ERROR(...)                                                                                                     \
    do                                                                                                                 \
    {                                                                                                                  \
        if (sErrors++ < 10)                                                                                            \
            printf(__VA_ARGS__);                                                                                       \
    } while (0)

// The clocks between the edges are only there if they are steady. Otherwise the edges come at random
// times, up to one on every clock, like when the core's CPUs catch up after waiting for SDRAM.
static void Run(bool steady)
{
    Vabt_cpus top;
    Cpu cpus[2];
    static uint8_t memory[0x4000];
    static bool known[0x4000];
    std::fill(known, known + 0x4000, false);

    long period = 0, accesses[2] = { 0, 0 }, waits[2] = { 0, 0 }, seen[2][5] = {};
    bool rise = false;
    int gap = 0;

    top.reset = 1;
    for (long tick = 0; tick < 200000000 && !(cpus[0].done && cpus[1].done) && sErrors < 10; tick++)
    {
        const bool edge = gap-- == 0;
        if (edge)
        {
            rise = !rise;
            gap = steady ? 1 : rand() % 4 == 0 ? rand() % 12 : 0;
            if (!rise)
                period++;
        }
        top.ce_cpu = edge && rise;
        top.ce_cpu_180 = edge && !rise;
        if (period == 20)
            top.reset = 0;

        // What the CPUs see at this clock
        top.clk = 0;
        top.eval();
        const int dins[2] = { top.m_din, top.s_din };
        top.clk = 1;
        top.eval();

        auto Get = [](Cpu &c, int addr, int dout, int ds, bool as, bool rw, bool cs)
        {
            c.addr = addr, c.dout = dout, c.ds = ds, c.as = as, c.rw = rw, c.cs = cs;
        };
        Get(cpus[0], top.m_addr, top.m_dout, ~top.m_ds_n & 3, !top.m_as_n, top.m_rw, !top.m_cs_n);
        Get(cpus[1], top.s_addr, top.s_dout, ~top.s_ds_n & 3, !top.s_as_n, top.s_rw, !top.s_cs_n);

        if (top.reset)
            continue;

        for (int i = 0; i < 2; i++)
        {
            Cpu &c = cpus[i], &other = cpus[!i];

            if (c.as && !c.rw && !c.cs && c.ds && !c.done)
            {
                if (c.addr == 0)
                    c.done = true;
                else
                    ERROR("%s CPU found an error, or crashed. Write of %04x to %06x\n", i ? "sub" : "main", c.dout,
                          c.addr);
                if (c.addr != 0)
                    return;
            }

            if (c.cs && !c.active)
            {
                c.active = true;
                c.start = period;
                c.accessRead = false;
            }
            if (c.active && c.cs)
            {
                c.accessAddr = c.addr & 0x3fff;
                c.accessDout = c.dout;
                c.accessDs |= c.ds;
                c.accessRw = c.rw;
                if (c.rw && c.ds)
                {
                    c.accessRead = true;
                    c.tasDin = dins[i];
                }
            }
            if (c.active && !c.cs)
            {
                c.active = false;
                c.end = period;
                c.accessDin = dins[i];

                // The select is low for 2.5 clocks without wait states
                // A TAS is a read and a write with six clocks more, which are not wait states
                const bool tas = c.accessRead && !c.accessRw;
                c.waits = c.end - c.start - 3 - (tas ? 6 : 0);
                accesses[i]++;
                waits[i] += c.waits;

                for (int lane = 0; lane < 2; lane++)
                {
                    const int addr = c.accessAddr | !lane;
                    const int shift = lane * 8;
                    if (!(c.accessDs & (1 << lane)))
                        continue;
                    if (tas && known[addr] && memory[addr] != ((c.tasDin >> shift) & 0xff))
                        ERROR("%s CPU read %02x from %04x with TAS, should be %02x\n", i ? "sub" : "main",
                              (c.tasDin >> shift) & 0xff, addr, memory[addr]);
                    if (tas && (c.accessDout >> shift & 0xff) != ((c.tasDin >> shift & 0xff) | 0x80))
                        ERROR("%s CPU wrote %02x with TAS after it read %02x\n", i ? "sub" : "main",
                              (c.accessDout >> shift) & 0xff, (c.tasDin >> shift) & 0xff);
                    if (!c.accessRw)
                    {
                        memory[addr] = c.accessDout >> shift;
                        known[addr] = true;
                    }
                    else if (known[addr] && memory[addr] != ((c.accessDin >> shift) & 0xff))
                        ERROR("%s CPU read %02x from %04x, should be %02x\n", i ? "sub" : "main",
                              (c.accessDin >> shift) & 0xff, addr, memory[addr]);
                }
                c.accessDs = 0;

                // The rule that was measured. An access of the other CPU that is not finished yet is
                // after this one
                const long want = std::max(c.start, other.lastEnd) + 1 + i - c.start;
                if (c.waits != want)
                    ERROR("%s CPU had %ld wait states, should be %ld\n", i ? "sub" : "main", c.waits, want);

                // First come first served, and the main CPU if they were at the same time
                const long late = c.start - other.lastStart;
                if (other.lastEnd > c.start && (late < 0 || (late == 0 && i == 0)))
                    ERROR("%s CPU should have been first\n", i ? "sub" : "main");

                // The wait states in the documentation, for when the first one had none from a collision
                if (late >= 0 && late < 5 && other.lastWaits == kFreeWaits[!i] && !other.lastTas)
                {
                    seen[i][late]++;
                    if (c.waits != kCollisionWaits[i][late])
                        ERROR("%s CPU had %ld wait states %ld clocks after the other, should be %d\n",
                              i ? "sub" : "main", c.waits, late, kCollisionWaits[i][late]);
                }
                c.lastStart = c.start, c.lastEnd = c.end, c.lastWaits = c.waits, c.lastTas = tas;
            }
        }
    }

    if (!cpus[0].done || !cpus[1].done)
        ERROR("the program did not finish\n");
    printf("cpus, %s clock: %ld and %ld accesses, average wait states %.2f and %.2f\n",
           steady ? "steady" : "random", accesses[0], accesses[1], double(waits[0]) / accesses[0],
           double(waits[1]) / accesses[1]);
    for (int i = 0; i < 2; i++)
    {
        printf("  %-4s after the other by 0-4 clocks:", i ? "sub" : "main");
        for (int late = 0; late < 5; late++)
        {
            printf(" %ld", seen[i][late]);
            if (!seen[i][late] && !(i == 0 && late == 0))
                ERROR("\nnot every collision was tested\n");
        }
        printf("\n");
    }
}

int main()
{
    Run(true);
    Run(false);
    Run(false);
    printf("cpus: %d errors\n", sErrors);
    return sErrors != 0;
}
