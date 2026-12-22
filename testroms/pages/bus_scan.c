#include "../system.h"

#if HAS_SUB_CPU

#include "../debug_link.h"
#include "../interrupts.h"
#include "../page.h"
#include "../util.h"
#include "../report.h"
#include "../sub_cpu.h"
#include "../printf/printf.h"

// Reads addresses all over the map to find out what responds. It only reads, apart from the last
// word of palette RAM. Each address is read four times, with two values left on the video board's
// bus by a write to the palette, and with two instructions following the read:
//
//   HANG    no DTACK
//   VIDEO   not driven, it reads the last value on the video board's bus
//   CODE    not driven, it reads the instruction that the CPU fetched last
//   xxxx    always the same value, so it is either driven or pulled up
//   VARIES  anything else
//
// When the main CPU hangs then the board has to be reset, util/bus_scan.py does that. The results
// are kept in RAM that is not cleared, so it continues with the next address. The results are
// sent every time that the host connects.

static const uint8_t fine_banks[] =
{
    0x20, 0x21, 0x22, 0x23, 0x40, 0x41, 0x42, 0x43, 0x80, 0x81, 0x82, 0x83,
    0xa0, 0xa1, 0xa2, 0xa3, 0xc0, 0xc1, 0xc2, 0xc3, 0xf0, 0xf1, 0xf2, 0xf3
};
static const uint32_t register_bases[] =
{
    0x200000, 0x400000, 0x420000, 0xa20000, 0xc04000, 0xc08000, 0xc0c000, 0xf00000
};

#define BANK_COUNT 256                                  // one address in every 64KB
#define FINE_COUNT (sizeof(fine_banks) * 16)            // every 4KB of the banks that are decoded
#define REG_COUNT (sizeof(register_bases) / 4 * 16)     // consecutive words
#define MAIN_COUNT (BANK_COUNT + FINE_COUNT + REG_COUNT)

typedef enum { NOT_READ, HANG, VIDEO, CODE, SAME, VARIES } Kind;

#define SCAN_MAGIC 0x5343414e

static volatile struct
{
    uint32_t magic;
    uint16_t running;
    uint16_t resets;
    uint16_t values[MAIN_COUNT];
    uint8_t kinds[MAIN_COUNT];
} *const scan = (void *)0x103400;
_Static_assert(sizeof(*scan) <= 0xc00, "Too many results");

static uint8_t sub_kinds[BANK_COUNT];
static uint16_t sub_values[BANK_COUNT];
static uint16_t session;

static uint32_t scan_address(int i)
{
    if (i < BANK_COUNT) return (uint32_t)i << 16;
    i -= BANK_COUNT;
    if (i < FINE_COUNT) return ((uint32_t)fine_banks[i >> 4] << 16) | ((uint32_t)(i & 15) << 12);
    i -= FINE_COUNT;
    return register_bases[i >> 4] + (i & 15) * 2;
}

__attribute__((noinline)) static uint16_t read_nop(uint32_t addr)
{
    uint16_t value;
    __asm__ volatile("move.w (%1), %0\n\tnop\n\tnop\n\tnop" : "=d"(value) : "a"(addr));
    return value;
}

__attribute__((noinline)) static uint16_t read_moveq(uint32_t addr)
{
    uint16_t value;
    __asm__ volatile("move.w (%1), %0\n\tmoveq #0, %%d1\n\tmoveq #0, %%d1\n\tmoveq #0, %%d1"
                     : "=d"(value) : "a"(addr) : "d1");
    return value;
}

static void scan_main(int i)
{
    volatile uint16_t *video = (volatile uint16_t *)0x801ffe;
    const uint32_t addr = scan_address(i);
    uint16_t v[4];

    disable_interrupts();
    *video = 0x5aa5; v[0] = read_nop(addr);
    *video = 0x2552; v[1] = read_nop(addr);
    *video = 0x5aa5; v[2] = read_moveq(addr);
    *video = 0x2552; v[3] = read_moveq(addr);
    enable_interrupts();

    scan->values[i] = v[0];
    if (v[0] == 0x5aa5 && v[2] == 0x5aa5 && v[1] == 0x2552 && v[3] == 0x2552) scan->kinds[i] = VIDEO;
    else if (v[0] == 0x4e71 && v[1] == 0x4e71 && v[2] == 0x7200 && v[3] == 0x7200) scan->kinds[i] = CODE;
    else if (v[0] == v[1] && v[0] == v[2] && v[0] == v[3]) scan->kinds[i] = SAME;
    else scan->kinds[i] = VARIES;
}

static void describe(char *str, uint8_t kind, uint16_t value)
{
    static const char *const names[] = { "NOT READ", "HANG", "VIDEO", "CODE", "", "VARIES" };
    if (kind == SAME) snprintf(str, 12, "%04X", value);
    else if (kind == VARIES) snprintf(str, 12, "VARIES %04X", value);
    else snprintf(str, 12, "%s", names[kind]);
}

// Addresses in a row with the same result are one line
static void report_range(const char *cpu, int first, int count, const volatile uint8_t *kinds, const volatile uint16_t *values)
{
    char text[12];
    int start = first;
    for( int i = first + 1; i <= first + count; i++ )
    {
        if (i < first + count && kinds[i] == kinds[start] && (kinds[i] != SAME || values[i] == values[start])) continue;
        describe(text, kinds[start], values[start]);
        report("%s %06X-%06X %s", cpu, (unsigned)scan_address(start), (unsigned)scan_address(i - 1), text);
        start = i;
    }
}

static void report_all()
{
    report_begin("BUS SCAN");
    report("RESETS %u", scan->resets);
    report_range("MAIN", 0, BANK_COUNT, scan->kinds, scan->values);
    report_range("SUB", 0, BANK_COUNT, sub_kinds, sub_values);
    report("EVERY 1000");
    for( int i = 0; i < sizeof(fine_banks); i++ )
        report_range("MAIN", BANK_COUNT + i * 16, 16, scan->kinds, scan->values);
    report("WORDS");
    report_range("MAIN", BANK_COUNT + FINE_COUNT, REG_COUNT, scan->kinds, scan->values);
    report("END");
}

static void init()
{
    int first = 0;

    report_begin("BUS SCAN");

    if (scan->magic == SCAN_MAGIC && scan->running < MAIN_COUNT)
    {
        // The board was reset while it was reading this
        scan->kinds[scan->running] = HANG;
        scan->values[scan->running] = 0;
        scan->resets++;
        first = scan->running + 1;
    }
    else
    {
        scan->resets = 0;
    }

    report("MAIN FROM %06X", (unsigned)scan_address(first < MAIN_COUNT ? first : 0));
    for( int i = first; i < MAIN_COUNT; i++ )
    {
        scan->running = i;
        scan->magic = SCAN_MAGIC;
        scan_main(i);
    }
    scan->magic = 0;

    report("SUB");
    sub_start(SUB_BLOCK_OFFSET);
    for( int i = 0; i < BANK_COUNT; i++ )
    {
        uint16_t value = 0;
        const bool good = sub_command(SUB_READ, scan_address(i), &value);
        sub_kinds[i] = good ? SAME : HANG;
        sub_values[i] = value;
        if (!good) sub_start(SUB_BLOCK_OFFSET);
    }

    session = debug_link_session();
    report_all();
}

static void update()
{
    if (debug_link_update() && session != debug_link_session())
    {
        session = debug_link_session();
        report_all();
    }
}

PAGE_REGISTER(bus_scan, init, update, NULL);

#endif // HAS_SUB_CPU
