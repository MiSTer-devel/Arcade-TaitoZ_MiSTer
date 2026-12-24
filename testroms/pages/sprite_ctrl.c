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

// Writes a value to the sprite control register at c08000 every vblank, to see what it does to the
// screen. Every part of the screen has its own colour:
//
//   Red     car on the left, from the sprite list at c00000
//   Cyan    car on the right, from the sprite list at c01000
//   Yellow  car at the top left, from c02000
//   White   car at the top right, from c03000
//   Green   road
//   Orange  text, TC0100SCN
//
// Button 1 goes to the next value in the list, or the host sends it as a hex number in a line. Two
// digits are written as a byte, like the game does, and four digits as a word. The host can also
// change the scene with these commands, all of the numbers are hex:
//
//   M addr data...          write words from the main CPU
//   S addr data...          write words from the sub CPU
//   G addr count data...    write the same words count times from the sub CPU, for road lines
//   L text                  show a label
//
// The sprite_prio page has a scene where everything overlaps, to see if it changes the priority.
// All four sprite lists are the same there, with two cars for each value of the sprite priority bit.
// In MAME the priority of the road changes between the upper and the lower cars, not on the board.
//
//   Red     cars on the left, priority bit 0
//   Cyan    cars on the right, priority bit 1
//   Green   road
//   Blue    vertical bars, BG0
//   Purple  horizontal bars and vertical bars at the right of each car, BG1
//   Orange  text, FG0

static const uint8_t values[] = { 0x00, 0x01, 0x02, 0x03, 0x04 };

static uint16_t index;
static uint16_t value;
static bool is_word;
static uint8_t line_pos;
static char line[48];

static void fill_palette(uint16_t start, uint16_t count, uint16_t color)
{
    for( uint16_t i = 0; i < count; i++ ) PALETTE_RAM[start + i] = color;
}

static void draw_car(uint16_t offset, uint16_t x, uint16_t y, uint16_t color)
{
    volatile uint16_t *sprite = SPRITE_RAM + offset;

    // The player's car, two halves of 64x64 at full size
    for( int i = 0; i < 2; i++ )
    {
        *sprite++ = 0x7e00 | y;
        *sprite++ = (color << 7) | 0x3f;
        *sprite++ = i ? (0x4000 | (x + 64)) : x;
        *sprite++ = SPRITE_CAR;
    }
}

static void write_road(uint32_t addr, uint16_t data)
{
    sub_command(SUB_WRITE, addr, &data);
}

// A block of a tilemap, x and y are in units of 8 pixels
static void bar(Layer layer, int color, int x, int y, int w, int h)
{
    // The tiles of the TC0480SCP are 16x16, and its tile (0, 0) is where (1, 1) is on the TC0100SCN
#if HAS_TC0480SCP
    const int size = 2, first = 1;
#else
    const int size = 1, first = 0;
#endif
    on_layer(layer);
    pen_color(color);
    for( int j = 0; j < h; j += size )
        for( int i = 0; i < w; i += size ) sym_at((x + i - first) / size, (y + j - first) / size, SYM_BAR);
}

static void show_value()
{
    on_layer(FG0);
    pen_color(0);
    print_at(6, 6, is_word ? "C08000 = %04X" : "C08000 = %02X  ", value);
}

static void init()
{
    reset_screen();

    for( int i = 0; i < SPRITE_RAM_SIZE / 2; i++ ) SPRITE_RAM[i] = 0;
    draw_car(0, 24, 0x70, 0x80);
    draw_car(0x800, 168, 0x70, 0x90);
    draw_car(0x1000, 24, 0x30, 0xa0);
    draw_car(0x1800, 168, 0x30, 0xb0);

    // The sprite colours are 16 entries each and the road uses the last quarter
    fill_palette(0x800, 0x100, 0x001f);
    fill_palette(0x900, 0x100, 0x7fe0);
    fill_palette(0xa00, 0x100, 0x03ff);
    fill_palette(0xb00, 0x100, 0x7fff);
    fill_palette(0xc00, 0x400, 0x03e0);

    // The same line all the way down, taken from the game
    static const uint16_t road_line[4] = { 0x8132, 0x80cc, 0x8bac, 0x0139 };
    for( int y = 170; y < 256; y++ )
    {
        for( int i = 0; i < 4; i++ ) write_road(ROAD_RAM + y * 8 + i * 2, road_line[i]);
    }
    write_road(ROAD_RAM + 0x1ffe, 0x0400);       // road B uses its empty second page

    index = 0;
    value = values[0];
    is_word = false;
    line_pos = 0;
    show_value();
}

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

static void run_line()
{
    const char *args = line + 1;
    uint32_t addr, count = 1, number;
    uint16_t data[8];
    int words = 0;

    switch (line[0])
    {
        case 'L':
            on_layer(FG0);
            pen_color(0);
            print_at(6, 6, "%-30s", args);
            return;

        case 'M':
        case 'S':
        case 'G':
            if (!parse_hex(&args, &addr)) return;
            if (line[0] == 'G') parse_hex(&args, &count);
            while (words < 8 && parse_hex(&args, &number)) data[words++] = number;
            while (count--)
            {
                for( int i = 0; i < words; i++, addr += 2 )
                {
                    if (line[0] == 'M') *(volatile uint16_t *)addr = data[i];
                    else write_road(addr, data[i]);
                }
            }
            return;
    }

    args = line;
    if (!parse_hex(&args, &number)) return;
    is_word = args - line > 2;
    value = number;
    show_value();
}

static void update()
{
    wait_vblank();
    if (is_word) *SPRITE_FRAME = value;
    else *(volatile uint8_t *)SPRITE_FRAME = value;

    if (input_pressed(BTN1))
    {
        index = (index + 1) % sizeof(values);
        value = values[index];
        is_word = false;
        show_value();
    }

    while (debug_link_available() > 0)
    {
        const int c = debug_link_getc();
        if (c == '\n')
        {
            line[line_pos] = 0;
            line_pos = 0;
            run_line();
            debug_link_write("OK\n", 3);
            debug_link_flush();
        }
        else if (line_pos < sizeof(line) - 1) line[line_pos++] = c;
    }
}

static void deinit()
{
    for( int i = 0; i < SPRITE_RAM_SIZE / 2; i++ ) SPRITE_RAM[i] = 0;
    *(volatile uint8_t *)SPRITE_FRAME = 0;
    sub_start(SUB_BLOCK_OFFSET);        // clears the road
}

static void init_prio()
{
    init();

    // All of the entries of the two tilemap colours are the same
    fill_palette(0x100, 0x10, 0x7c00);
    fill_palette(0x110, 0x10, 0x5014);

    for( int list = 0; list < 0x2000; list += 0x800 )
    {
        draw_car(list + 0, 24, 0x50, 0x80);
        draw_car(list + 8, 168, 0x50, 0x90 | 0x100);
        draw_car(list + 16, 24, 0x90, 0x80);
        draw_car(list + 24, 168, 0x90, 0x90 | 0x100);
    }

    for( int car = 0; car < 2; car++ )
    {
        const int x = 7 + car * 18;
        bar(BG0, 0x10, x, 10, 2, 19);
        bar(BG1, 0x11, x + 8, 10, 2, 19);
        bar(BG1, 0x11, x - 1, 12, 5, 1);
    }

    on_layer(FG0);
    pen_color(0);
    for( int y = 10; y < 28; y++ )
    {
        print_at(9, y, "HHHH");
        print_at(27, y, "HHHH");
    }

    // The road starts above the upper cars. 176 is the line where MAME changes its priority
    static const uint16_t road_line[4] = { 0x8132, 0x80cc, 0x8bac, 0x0139 };
    for( int y = 136; y < 170; y++ )
    {
        for( int i = 0; i < 4; i++ ) write_road(ROAD_RAM + y * 8 + i * 2, road_line[i]);
    }
    write_road(ROAD_RAM + 0x1ffe, 0x0400 | 176);
}

PAGE_REGISTER(sprite_prio, init_prio, update, deinit);
PAGE_REGISTER(sprite_ctrl, init, update, deinit);

#endif // HAS_SUB_CPU
