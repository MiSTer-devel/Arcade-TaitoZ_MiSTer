// Gives the TC0170ABT the same selects as were captured on an S.C.I. board, and checks that DTACK and
// the write enables go low in the same clock periods as they did there.
//
// Each line of a capture file is one access:
//
//   m|s  r|w|e|o|t  select low  select high  DTACK low  write enable low
//
// The numbers are periods of the CPU clock, from one falling edge to the next. A select always goes
// low in the second half of a period and high in the first half. The second column is read, write
// word, write even byte, write odd byte or TAS of an even byte.

#include "Vabt_replay.h"
#include "verilated.h"
#include <cstdio>
#include <cstring>
#include <vector>

struct Access
{
    bool sub;
    char kind;
    long start, end, dtack, we;
};

static int Replay(const char *name, const std::vector<Access> &accesses)
{
    Vabt_replay top;
    size_t next[2] = { 0, 0 };
    const Access *active[2] = { nullptr, nullptr };
    long dtackAt[2] = { -1, -1 }, weAt[2] = { -1, -1 };
    char lanes = 0;
    int errors = 0;

    auto Find = [&](int cpu)
    {
        while (next[cpu] < accesses.size() && accesses[next[cpu]].sub != cpu)
            next[cpu]++;
        return next[cpu] < accesses.size() ? &accesses[next[cpu]] : nullptr;
    };

    auto Clock = [&](bool rise, bool fall)
    {
        top.ce_cpu = rise;
        top.ce_cpu_180 = fall;
        top.clk = 1;
        top.eval();
        top.clk = 0;
        top.eval();
    };

    top.m_cs_n = top.s_cs_n = 1;
    top.eval();

    const long end = accesses.back().end + 4;
    for (long period = accesses.front().start - 4; period < end; period++)
    {
        for (int half = 0; half < 2; half++)
        {
            Clock(half == 1, half == 0);

            for (int cpu = 0; cpu < 2; cpu++)
            {
                const Access *a = Find(cpu);
                if (half == 0 && active[cpu] && active[cpu]->end == period)
                {
                    a = active[cpu];
                    const char wanted = a->kind == 'r' ? 0 : a->kind == 'w' ? 3 : a->kind == 'e' || a->kind == 't' ? 2 : 1;
                    // The write enable of a TAS follows the data strobe, and the delays on the board put it
                    // right at the end of the period
                    const bool late = a->kind == 't' && weAt[cpu] + 1 == a->we;
                    if (dtackAt[cpu] != a->dtack || (weAt[cpu] != a->we && !late) || lanes != wanted)
                    {
                        if (errors++ < 5)
                            printf("%s: %c %c at %ld: DTACK %ld, board %ld. WE %ld, board %ld\n", name,
                                   cpu ? 's' : 'm', a->kind, a->start, dtackAt[cpu], a->dtack, weAt[cpu], a->we);
                    }
                    active[cpu] = nullptr;
                    lanes = 0;
                    next[cpu]++;
                }
                if (half == 1 && !active[cpu] && a && a->start == period)
                {
                    active[cpu] = a;
                    dtackAt[cpu] = weAt[cpu] = -1;
                }
            }

            auto Drive = [&](int cpu, CData &cs, CData &rw, CData &uds, CData &lds)
            {
                const Access *a = active[cpu];
                cs = !a;
                rw = !a || a->kind == 'r';
                uds = !a || a->kind == 'o';
                lds = !a || a->kind == 'e' || a->kind == 't';
                if (a && a->kind == 't')
                {
                    // Six clocks before the end the read is done. Then come the idle clocks and the write,
                    // in halves of a period before the end
                    const long left = (a->end - period) * 2 - half;
                    rw = left > 5;
                    uds = left <= 12 && left > 3;
                }
            };
            Drive(0, top.m_cs_n, top.m_rw, top.m_uds_n, top.m_lds_n);
            Drive(1, top.s_cs_n, top.s_rw, top.s_uds_n, top.s_lds_n);

            Clock(false, false);

            // DTACK is always low without a select, so that the chips can be ORed together
            if ((top.m_cs_n && top.m_dtack_n) || (top.s_cs_n && top.s_dtack_n))
                errors++, printf("%s: DTACK is high without a select at %ld\n", name, period);
            const bool dtack[2] = { !top.m_cs_n && !top.m_dtack_n, !top.s_cs_n && !top.s_dtack_n };
            if (dtack[0] && dtack[1])
                errors++, printf("%s: both DTACKs at %ld\n", name, period);
            for (int cpu = 0; cpu < 2; cpu++)
            {
                if (dtack[cpu] && dtackAt[cpu] < 0)
                    dtackAt[cpu] = period;
            }
            if (!top.we_l_n || !top.we_h_n)
            {
                const int cpu = top.ra != 0;
                if (!dtack[cpu])
                    errors++, printf("%s: write enable without DTACK at %ld\n", name, period);
                if (weAt[cpu] < 0)
                    weAt[cpu] = period;
                lanes |= !top.we_l_n | (!top.we_h_n << 1);
            }
        }
    }
    return errors;
}

int main(int argc, char **argv)
{
    int errors = 0;
    size_t total = 0;
    for (int i = 1; i < argc; i++)
    {
        FILE *fp = fopen(argv[i], "r");
        if (!fp)
        {
            perror(argv[i]);
            return 1;
        }
        char line[128], name[128] = "";
        std::vector<Access> accesses;
        auto Run = [&]()
        {
            if (accesses.empty())
                return;
            errors += Replay(name, accesses);
            total += accesses.size();
            accesses.clear();
        };
        while (fgets(line, sizeof(line), fp))
        {
            char cpu;
            Access a;
            if (line[0] == '#')
                continue;
            if (line[0] == '[')
            {
                Run();
                line[strcspn(line, "\n")] = 0;
                strcpy(name, line);
            }
            else if (sscanf(line, "%c %c %ld %ld %ld %ld", &cpu, &a.kind, &a.start, &a.end, &a.dtack, &a.we) == 6)
            {
                a.sub = cpu == 's';
                accesses.push_back(a);
            }
        }
        Run();
        fclose(fp);
    }
    printf("replay: %zu accesses, %d different from the board\n", total, errors);
    return errors != 0 || total == 0;
}
