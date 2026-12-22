#include "../system.h"

#if HAS_SUB_CPU

#include "../debug_link.h"
#include "../page.h"
#include "../util.h"
#include "../sub_cpu.h"
#include "../tilemap.h"
#include "../printf/printf.h"

// Shows what the host puts in the road RAM of the TC0150ROD, to compare the board with MAME. See
// util/road_test.py, which makes the same scenes in MAME by writing its memory.
//
// The screen is black with a solid character of FG0 near each corner, at tiles (1, 2), (38, 2), (1, 29)
// and (38, 29), and two more at (20, 1) and (20, 30), which are the first and the last lines. They give the position of the road against the TC0100SCN, and the host uses them to find
// the pixels in a capture. Nothing else is drawn, so that MAME and the board show the same.
//
// Commands of the host, one in a line, all of the numbers are hex. The answer is OK, or OK and a
// number for C, or ERROR:
//
//   Z                              clear all of the road RAM, by a restart of the sub CPU
//   S addr data...                 write words from the sub CPU
//   R addr count w0 w1 w2 w3 d0 d1 d2 d3
//                                  write count road lines from addr, the first is w0-w3 and each of the
//                                  next has d0-d3 added
//   M addr data...                 write words from the main CPU
//   P index count value step       write count palette entries from index, value and then step more
//                                  for each
//   C                              sum of the road RAM as the sub CPU reads it: each word times its
//                                  number from 1, 32 bits

#define ROAD_RAM 0xa00000
#define ROAD_WORDS 0x1000
#define MAX_WORDS 12

static char line[96];
static uint8_t line_pos;

static bool parse_hex(const char **str, uint32_t *number)
{
    const char *s = *str;
    while (*s == ' ') s++;
    if (*s == 0) return false;
    *number = 0;
    for( ; *s != 0 && *s != ' '; s++ )
        *number = (*number << 4) | (*s <= '9' ? *s - '0' : (*s & 0x0f) + 9);
    *str = s;
    return true;
}

static bool write_road(uint32_t addr, uint16_t data)
{
    return sub_command(SUB_WRITE, addr, &data);
}

static void marks()
{
    on_layer(FG0);
    pen_color(0);
    sym_at(1, 2, 1);
    sym_at(38, 2, 1);
    sym_at(1, 29, 1);
    sym_at(38, 29, 1);
    // The first and the last 8 lines of the screen in MAME
    sym_at(20, 1, 1);
    sym_at(20, 30, 1);
}

static void init()
{
    reset_screen();
    for( int i = 0; i < SPRITE_RAM_SIZE / 2; i++ ) SPRITE_RAM[i] = 0;
    sub_start(SUB_BLOCK_OFFSET);
    marks();
    line_pos = 0;
}

static bool run_line(char *answer)
{
    const char *args = line + 1;
    uint32_t n[MAX_WORDS];
    int count = 0;

    while (count < MAX_WORDS && parse_hex(&args, &n[count])) count++;

    switch (line[0])
    {
        case 'Z':
            return sub_start(SUB_BLOCK_OFFSET);

        case 'S':
            for( int i = 1; i < count; i++ )
                if (!write_road(n[0] + (i - 1) * 2, n[i])) return false;
            return count > 1;

        case 'M':
            for( int i = 1; i < count; i++ ) *(volatile uint16_t *)(n[0] + (i - 1) * 2) = n[i];
            return count > 1;

        case 'R':
            if (count != 10) return false;
            for( uint32_t i = 0; i < n[1]; i++ )
            {
                for( int w = 0; w < 4; w++ )
                    if (!write_road(n[0] + i * 8 + w * 2, n[2 + w] + i * n[6 + w])) return false;
            }
            return true;

        case 'P':
            if (count != 4) return false;
            for( uint32_t i = 0; i < n[1]; i++ ) PALETTE_RAM[n[0] + i] = n[2] + i * n[3];
            return true;

        case 'C':
        {
            uint32_t sum = 0;
            for( uint32_t i = 0; i < ROAD_WORDS; i++ )
            {
                uint16_t data = 0;
                if (!sub_command(SUB_READ, ROAD_RAM + i * 2, &data)) return false;
                sum += (uint32_t)data * (i + 1);
            }
            snprintf(answer, 16, " %08lX", (unsigned long)sum);
            return true;
        }
    }
    return false;
}

static void update()
{
    while (debug_link_available() > 0)
    {
        const int c = debug_link_getc();
        if (c == '\n')
        {
            char answer[16];
            answer[0] = 0;
            line[line_pos] = 0;
            line_pos = 0;
            if (run_line(answer))
            {
                debug_link_write("OK", 2);
                int len = 0;
                while (answer[len]) len++;
                debug_link_write(answer, len);
                debug_link_write("\n", 1);
            }
            else debug_link_write("ERROR\n", 6);
            debug_link_flush();
        }
        else if (c >= 0 && line_pos < sizeof(line) - 1) line[line_pos++] = c;
    }
}

static void deinit()
{
    sub_start(SUB_BLOCK_OFFSET);        // clears the road
}

PAGE_REGISTER(road_test, init, update, deinit);

#endif // HAS_SUB_CPU
