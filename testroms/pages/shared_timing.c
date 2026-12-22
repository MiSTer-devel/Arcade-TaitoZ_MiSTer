#include "../system.h"

#if HAS_SUB_CPU

#include "../debug_link.h"
#include "../input.h"
#include "../page.h"
#include "../util.h"
#include "../report.h"
#include "../sub_cpu.h"
#include "../tilemap.h"
#include "../printf/printf.h"

// Shared RAM timing. Both CPUs repeat one kind of access and nothing else that they do uses the
// shared RAM, apart from when the test is changed.
//
// shared_timing is for a logic analyzer. Button 1 changes what the main CPU does and button 2 what
// the sub CPU does, or the host sends both as digits in a line, like "12". The main CPU always uses
// the first word of the RAM and the sub CPU the last one, so any address line of the RAM shows which
// one of them has it. The low address lines change during the two modes that use MOVEM.
//
// shared_waits measures the average wait states of the main CPU without any equipment, by counting
// how many loops it does in 64 frames.

#define MODE_COUNT 8
#define LOOP_COUNT 256
#define FRAMES 64

static const char *mode_names[MODE_COUNT] =
{
    "NOTHING    ", "READ WORD  ", "WRITE WORD ", "WRITE EVEN ", "WRITE ODD  ", "READ MOVEM ", "WRITE MOVEM",
    "TAS        "
};

// Clocks that the access takes without wait states, compared to mode 0
static const uint8_t mode_clocks[MODE_COUNT] = { 0, 0, 0, 0, 0, 36, 32, 6 };

static volatile uint16_t local_ram[32];

static uint16_t main_mode, sub_mode;
static char line[8];
static uint8_t line_pos;

extern volatile uint32_t vblank_count;

void shared_access_loop(uint32_t mode, uint32_t count, volatile void *addr);

static void show_modes()
{
    const bool running = sub_start_loop(sub_mode);

    on_layer(FG0);
    pen_color(0);
    print_at(4, 6, "SHARED RAM TIMING");
    print_at(4, 9, "MAIN  %d  %s", main_mode, mode_names[main_mode]);
    print_at(4, 11, "SUB   %d  %s", sub_mode, mode_names[sub_mode]);
    print_at(4, 14, running ? "               " : "SUB CPU FAILED ");
}

static void init()
{
    reset_screen();
    main_mode = 1;
    sub_mode = 1;
    line_pos = 0;
    show_modes();
}

static void update()
{
    const uint32_t vblank = vblank_count;
    while (vblank == vblank_count) shared_access_loop(main_mode, LOOP_COUNT, (void *)SHARED_RAM);

    if (input_pressed(BTN1))
    {
        main_mode = (main_mode + 1) % MODE_COUNT;
        show_modes();
    }
    if (input_pressed(BTN2))
    {
        sub_mode = (sub_mode + 1) % MODE_COUNT;
        show_modes();
    }

    while (debug_link_available() > 0)
    {
        const int c = debug_link_getc();
        if (c == '\n')
        {
            const uint16_t m = line[0] - '0', s = line[1] - '0';
            const bool valid = line_pos == 2 && m < MODE_COUNT && s < MODE_COUNT;
            line_pos = 0;
            if (valid)
            {
                main_mode = m;
                sub_mode = s;
                show_modes();
            }
            debug_link_write(valid ? "OK\n" : "ERROR\n", valid ? 3 : 6);
            debug_link_flush();
        }
        else if (line_pos < sizeof(line)) line[line_pos++] = c;
    }
}

static void deinit()
{
    sub_start(SUB_BLOCK_OFFSET);
}

// Not inline, so that the overhead is always the same
__attribute__((noinline, noclone)) static int32_t measure(uint16_t mode, uint32_t loops, volatile void *addr)
{
    int32_t count = 0;
    uint32_t start = vblank_count;
    while (start == vblank_count) {}
    start = vblank_count;
    while (vblank_count - start < FRAMES)
    {
        shared_access_loop(mode, loops, addr);
        count++;
    }
    return count;
}

static void init_waits()
{
    report_begin("MAIN CPU WAIT STATES PER LOOP");

    const bool running = sub_start_loop(0);
    const int32_t base = measure(0, LOOP_COUNT, local_ram);

    // Clocks used outside of the loops, from a second measurement with half as many of them
    const int32_t half = measure(0, LOOP_COUNT / 2, local_ram);
    const int32_t overhead = 42 * (LOOP_COUNT * base - LOOP_COUNT / 2 * half) / (half - base);
    const int32_t scale = 4200 + overhead * 100 / LOOP_COUNT;
    report("NO ACCESS %d, OVERHEAD %d%s", (int)base, (int)overhead, running ? "" : "  SUB CPU FAILED");

    static const uint8_t sub_modes[] = { 0, 1, 2, 5, 6 };
    for( int s = -1; s < (int)sizeof(sub_modes); s++ )
    {
        if (s < 0) report("MAIN RAM");
        else
        {
            const bool ok = sub_start_loop(sub_modes[s]);
            report("SHARED, SUB %s%s", mode_names[sub_modes[s]], ok ? "" : "  FAILED");
        }
        for( int mode = 1; mode < MODE_COUNT; mode++ )
        {
            const int32_t count = measure(mode, LOOP_COUNT, s < 0 ? (volatile void *)local_ram : (void *)SHARED_RAM);
            // In 1/100 of a clock, the loop is 42 clocks long
            const int32_t waits = scale * (base - count) / count - mode_clocks[mode] * 100;
            const unsigned size = waits < 0 ? -waits : waits;
            static char text[MODE_COUNT][12];
            snprintf(text[mode], sizeof(text[mode]), "%s%u.%02u", waits < 0 ? "-" : "", size / 100, size % 100);
            if (mode == 4) report(" R %s W %s E %s O %s", text[1], text[2], text[3], text[4]);
            if (mode == 7) report(" MOVEM R %s W %s TAS %s", text[5], text[6], text[7]);
        }
    }
    sub_start(SUB_BLOCK_OFFSET);
    report("END");
}

static void update_waits()
{
    report_update();
}

PAGE_REGISTER(shared_waits, init_waits, update_waits, NULL);
PAGE_REGISTER(shared_timing, init, update, deinit);

#endif // HAS_SUB_CPU
