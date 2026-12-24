#include "../system.h"

#if HAS_SUB_CPU

#include "../page.h"
#include "../util.h"
#include "../report.h"
#include "../sub_cpu.h"
#include "../printf/printf.h"

// Finds out what is at the addresses where RAM could be mirrored, for both CPUs.
//
//   MIRROR    the same RAM
//   SEPARATE  other RAM
//   NOTHING   no RAM, with the last value that was read
//   HANG      the access never finished, there is no DTACK
//   MIXED     something else, with the data bits that are mirrored
//
// If the main CPU hangs then the watchdog, or the user, has to reset the board. What it was doing
// is kept in RAM that is not cleared, so the test continues with the next one.

typedef enum { MAIN, SUB } Cpu;

typedef struct
{
    Cpu cpu;
    const char *name;
    uint32_t base;
    uint32_t other;
} Probe;

// The base addresses are parts of the RAM that are not being used. On the main CPU only addresses
// that the PALs decode are used, others would not get a DTACK.
static const Probe probes[] =
{
#if GAME_DBLAXLE
    { MAIN, "RAM",    0x203700, 0x207700 },
    { MAIN, "SHARED", 0x211000, 0x215000 },
    { MAIN, "SHARED", 0x211000, 0x219000 },
    { MAIN, "SPRITE", 0xc03000, 0xc07000 },
    { MAIN, "SPRITE", 0xc03000, 0xc0f000 },
    { MAIN, "PALETT", 0x801800, 0x803800 },
    { MAIN, "PALETT", 0x801800, 0x805800 },
    { MAIN, "PALETT", 0x801800, 0x811800 },
    { MAIN, "PALETT", 0x801800, 0x821800 },
    { MAIN, "SCN",    0xa0f000, 0xa1f000 },
    { MAIN, "SCN",    0xa0f000, 0x90f000 },
    { SUB,  "RAM",    0x101000, 0x105000 },
    { SUB,  "RAM",    0x101000, 0x109000 },
    { SUB,  "SHARED", 0x111000, 0x115000 },
    { SUB,  "SHARED", 0x111000, 0x119000 },
    { SUB,  "ROAD",   0x301000, 0x303000 },
    { SUB,  "ROAD",   0x301000, 0x305000 },
    { SUB,  "ROAD",   0x301000, 0x309000 },
    { SUB,  "ROAD",   0x301000, 0x311000 },
    { SUB,  "NET",    0x501000, 0x503000 },
#else
    { MAIN, "RAM",    0x103400, 0x107400 },
    { MAIN, "SHARED", 0x109000, 0x10d000 },
    { MAIN, "SPRITE", 0xc03000, 0xc07000 },
    { MAIN, "SPRITE", 0xc03000, 0xc0f000 },
    { MAIN, "PALETT", 0x801800, 0x803800 },
    { MAIN, "PALETT", 0x801800, 0x805800 },
    { MAIN, "PALETT", 0x801800, 0x811800 },
    { MAIN, "PALETT", 0x801800, 0x821800 },
    { MAIN, "SCN",    0xa0f000, 0xa1f000 },
    { SUB,  "RAM",    0x201000, 0x205000 },
    { SUB,  "RAM",    0x201000, 0x211000 },
    { SUB,  "RAM",    0x201000, 0x221000 },
    { SUB,  "RAM",    0x201000, 0x241000 },
    { SUB,  "RAM",    0x201000, 0x281000 },
    { SUB,  "RAM",    0x201000, 0x301000 },
    { SUB,  "SHARED", 0x209000, 0x20d000 },
    { SUB,  "SHARED", 0x209000, 0x229000 },
    { SUB,  "ROAD",   0xa01000, 0xa03000 },
    { SUB,  "ROAD",   0xa01000, 0xa05000 },
    { SUB,  "ROAD",   0xa01000, 0xa09000 },
    { SUB,  "ROAD",   0xa01000, 0xa11000 },
    { SUB,  "ROAD",   0xa01000, 0xa21000 },
#endif
};
#define PROBE_COUNT (sizeof(probes) / sizeof(probes[0]))

// For checking that both CPUs see the same RAM: the main CPU writes at SEEN_MAIN, and something else at
// SEEN_OTHER before that, and the sub CPU reads at SEEN_SUB
#if GAME_DBLAXLE
#define PROGRESS_ADDR 0x203f00
#define SEEN_OTHER 0x211000
#define SEEN_MAIN 0x219000
#define SEEN_SUB 0x119000
#define SUB_ROMS 0x040000, 0x080000
#else
#define PROGRESS_ADDR 0x103f00
#define SEEN_OTHER 0x109000
#define SEEN_MAIN 0x10d000
#define SEEN_SUB 0x209000
#define SUB_ROMS 0x020000, 0x040000
#endif

typedef enum { NONE, MIRROR, SEPARATE, NOTHING, HANG, MIXED, BASE_HANG } Kind;

typedef struct
{
    uint16_t kind;
    uint16_t value;
    uint16_t bad;       // data bits that did not work at the base address, these are ignored
} Result;

#define PROGRESS_MAGIC 0x4d495252

// Past the end of the stack
static volatile struct
{
    uint32_t magic;
    uint16_t running;
    Result results[PROBE_COUNT];
} *const progress = (void *)PROGRESS_ADDR;

static bool hung;

static uint16_t peek(Cpu cpu, uint32_t addr)
{
    uint16_t data = 0;
    if (cpu == MAIN) return *(volatile uint16_t *)addr;
    if (!hung) hung = !sub_command(SUB_READ, addr, &data);
    return data;
}

static void poke(Cpu cpu, uint32_t addr, uint16_t data)
{
    if (cpu == MAIN) *(volatile uint16_t *)addr = data;
    else if (!hung) hung = !sub_command(SUB_WRITE, addr, &data);
}

static Result run_probe(const Probe *p)
{
    static const uint16_t patterns[] = { 0x0000, 0xffff, 0x5aa5, 0xa55a };
    Result result = { NONE, 0, 0 };

    uint16_t mirror = 0xffff;       // data bits that have always behaved like a mirror,
    uint16_t separate = 0xffff;     // like other RAM
    uint16_t unchanged = 0xffff;    // and that were not changed at the base address

    hung = false;

    // The offsets cover all of the lower address lines, and stay clear of the progress
    for( uint16_t offset = 0; offset < 0x7c0; offset += 0x3e )
    {
        const uint32_t base = p->base + offset;
        const uint32_t other = p->other + offset;
        const uint16_t saved = peek(p->cpu, base);
        const uint16_t saved_next = peek(p->cpu, base + 2);

        for( int i = 0; i < 4; i++ )
        {
            const uint16_t v = patterns[i];
            const uint16_t n = ~v;

            poke(p->cpu, base, v);
            poke(p->cpu, base + 2, n);
            result.bad |= peek(p->cpu, base) ^ v;
        }
        if (hung)
        {
            result.kind = BASE_HANG;
            return result;
        }

        const uint16_t saved_other = peek(p->cpu, other);

        for( int i = 0; i < 4; i++ )
        {
            const uint16_t v = patterns[i];
            const uint16_t n = ~v;

            poke(p->cpu, base, v);
            poke(p->cpu, other, n);
            poke(p->cpu, base + 2, v);      // so that a value left on the bus is not n
            const uint16_t other1 = peek(p->cpu, other);
            const uint16_t base1 = peek(p->cpu, base);
            poke(p->cpu, base, v);
            const uint16_t other2 = peek(p->cpu, other);

            mirror &= ~(base1 ^ n) & ~(other1 ^ n) & ~(other2 ^ v);
            separate &= ~(base1 ^ v) & ~(other1 ^ n) & ~(other2 ^ n);
            unchanged &= ~(base1 ^ v);
            result.value = other1;
        }

        poke(p->cpu, other, saved_other);
        poke(p->cpu, base, saved);
        poke(p->cpu, base + 2, saved_next);

        if (hung)
        {
            result.kind = HANG;
            return result;
        }
    }

    if ((mirror | result.bad) == 0xffff) result.kind = MIRROR;
    else if ((separate | result.bad) == 0xffff) result.kind = SEPARATE;
    else if ((unchanged | result.bad) == 0xffff) result.kind = NOTHING;
    else
    {
        result.kind = MIXED;
        result.value = mirror;
    }
    return result;
}

static void report_result(int i)
{
    static const char *const names[] = { "?", "MIRROR", "SEPARATE", "NOTHING", "HANG", "MIXED", "BASE HANG" };
    const Probe *p = &probes[i];
    Result r = progress->results[i];
    char extra[20];

    extra[0] = 0;
    if (r.kind == NOTHING || r.kind == MIXED) snprintf(extra, sizeof(extra), " %04X", r.value);
    if (r.bad) snprintf(extra + strnlen(extra, 10), 10, " BAD%04X", r.bad);

    report("%s %-6s %06X %06X %s%s", p->cpu == MAIN ? "MAIN" : "SUB ", p->name,
           (unsigned)p->base, (unsigned)p->other, names[r.kind], extra);
}

static void init()
{
    int first = 0;

    report_begin("RAM MIRROR TEST");

    if (progress->magic == PROGRESS_MAGIC && progress->running < PROBE_COUNT)
    {
        // The board was reset during a test
        first = progress->running;
        const Result r = { HANG, 0, 0 };
        progress->results[first] = r;
        first++;
        for( int i = 0; i < first; i++ ) report_result(i);
    }

    progress->magic = PROGRESS_MAGIC;

    for( int i = first; i < PROBE_COUNT; i++ )
    {
        if (probes[i].cpu == SUB && !sub_start(SUB_BLOCK_OFFSET))
        {
            report("SUB CPU DID NOT START");
            break;
        }
        progress->running = i;
        progress->results[i] = run_probe(&probes[i]);
        report_result(i);
    }
    progress->magic = 0;

    // Is it the same RAM for the other CPU?
    if (sub_start(SUB_BLOCK_OFFSET))
    {
        uint16_t good = 0xffff;
        hung = false;
        for( uint16_t v = 1; v != 0; v <<= 1 )
        {
            *(volatile uint16_t *)(SEEN_OTHER + (v & 0xffe)) = ~v;
            *(volatile uint16_t *)(SEEN_MAIN + (v & 0xffe)) = v;
            good &= ~(peek(SUB, SEEN_SUB + (v & 0xffe)) ^ v);
        }
        report("MAIN %06X SEEN BY SUB AT %06X %s", SEEN_MAIN, SEEN_SUB, good == 0xffff && !hung ? "YES" : "NO");
    }

    // ROM can only be compared. The PAL has an address input that is ignored for ROM
    static const uint32_t roms[] = { SUB_ROMS };
    for( int i = 0; i < 2; i++ )
    {
        uint16_t diff = 0;
        hung = !sub_start(SUB_BLOCK_OFFSET);
        for( uint16_t addr = 0; addr < 0x60 && !hung; addr += 2 )
        {
            const uint16_t value = peek(SUB, 0x400 + addr);
            diff |= value ^ peek(SUB, roms[i] + 0x400 + addr);
        }
        report("SUB  ROM    000400 %06X %s", (unsigned)roms[i] + 0x400, hung ? "HANG" : diff ? "DIFFERENT" : "SAME");
    }
    sub_start(SUB_BLOCK_OFFSET);
    report("END");
}

static void update()
{
    report_update();
}

PAGE_REGISTER(ram_mirror, init, update, NULL);

#endif // HAS_SUB_CPU
