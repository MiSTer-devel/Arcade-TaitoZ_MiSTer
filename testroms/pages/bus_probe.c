#include "../system.h"

#if HAS_SUB_CPU

#include "../debug_link.h"
#include "../page.h"
#include "../util.h"
#include "../sub_cpu.h"
#include "../tilemap.h"
#include "../printf/printf.h"

// Timing of the whole board, for a logic analyzer on the shared RAM signals. Each CPU uses the
// shared RAM to mark what it is doing, see probe_access.inc. The host selects what to do with a
// line, all of the numbers are in hex:
//
//   i                      Both CPUs wait for interrupts, with their stack in shared RAM. The first
//                          thing that an interrupt does is to write to the stack
//   i 1                    The same, but the main CPU only wakes up for level 6
//   m <kind> <addr> <data> The main CPU repeats an access, the sub CPU waits for interrupts
//   s <number>             The sub CPU repeats an access from its list, the main CPU waits for interrupts
//                          1a to 1e change one word of the road all the time: the tile, right width, left
//                          width and X offset of one line, and the page of road B
//   r                      Stop and start the sub CPU with the control register, every 2 frames
//   l <mode>               The same while it repeats an access to shared RAM, see shared_access.inc
//   c <value>              Write to the control register and leave it like that
//   f <count> <layout>     Put this many sprites in all of the sprite lists, up to 200. Layout 0 is
//                          all over the screen, 1 all on the same lines next to each other and 2 all at
//                          the same place. They stay there for the commands that follow
//                          3 is one in each of the first two lists, on the left and on the right
//                          4 is like 2, but lower on the screen
//   z <w0> <w1> <w2>       Put the same sprite in every entry of all of the lists: its first three words, with
//                          the tile of the last y. For timing how long the sprite chip stays at a sprite
//   y <tile>               The tile for z and w, at first 180. It does not change the lists
//   k <addr> <data>        Write a word, like to the sprite control register. This does not stop what it
//                          was doing
//   t <a> <b>              Like i, but write a and b to the sprite control register in turn every frame
//   T <a> <b>              The same, but only every second frame after level 6
//   d <delay> <length> <a> Write to the sprite control register at a time after level 6, and write 0 again
//                          later. The times are in units of 18 clocks, two frames are 56b9
//   e <delay> <length> <n> The same with the position of sprite n in the list: right and then left
//   E <delay> <length> <n> The same, with the sprites of the last f still there
//   w <delay> <gap> <n>    9 sprites in 3 rows, the first is not touched. After level 6 one word of each of the
//                          others is changed, one every gap, and they are put back when all are done: X,
//                          Y, zoom X, zoom Y, colour, tile, flip X, flip Y. n is 0 for all of them or the
//                          number of the only one to change. 11 to 18 is the same change for all 8, the
//                          one of that number less 10: with another gap each is at another time of its sprite.
//                          Add 100 to f00 to n to make the gap longer by 4 to 60 clocks
//   q <what> <show>        Change something for a short time in a cycle of 8 frames that starts at a level 6,
//                          and only let its layer have a colour in one of the frames. So the screen shows
//                          what is drawn in that frame. <show> 8 is all of them
//                            0  the sprite list, frames 0 and 1
//                            1  the scroll register of BG0, frame 0
//                            2  a tile of BG0, frame 0
//                            3  the page of road A, in the road control word, frame 0
//   x                      Repeat the reset instruction, with the sub CPU waiting for interrupts
//
// The answer is OK, or FAILED if the sub CPU did not start.

#define PROBE_KINDS 9
#define SUB_PROBES 19
#define SUB_ROAD_PAGE 31
#define SUB_TOGGLE_FIRST 26
#define SUB_TOGGLE_LAST 30
#define LOOP_COUNT 64
#define SPRITES_PER_LIST 512
#define CHANGES 8

void probe_loop(uint32_t kind, uint32_t count, volatile void *addr, uint32_t data);
void probe_stop(void *stack, bool level6);
void probe_multi(const void *table, uint32_t count, uint32_t delay, uint32_t gap, uint32_t fine);
void probe_ctrl(uint32_t value);
void probe_reset();
void probe_window(volatile uint16_t *addr, uint32_t values, uint32_t delay, uint32_t length);

// The sub CPU copies this to the upper byte of the road control word, see sub_main.s
static volatile uint8_t *road_page = (volatile uint8_t *)(SHARED_RAM + 0x100);

static char command;
static uint32_t args[3];
static char line[32];
static uint8_t line_pos;
static uint16_t phase;
static uint16_t same_tile = 0x0180;

static void spin(uint16_t count)
{
    while (count--) __asm__ volatile("nop");
}

static bool parse()
{
    int arg = -1;
    bool digits = false;

    command = line[0];
    args[0] = args[1] = args[2] = 0;
    for( int i = 1; i < line_pos; i++ )
    {
        char c = line[i];
        if (c == ' ')
        {
            digits = false;
            continue;
        }
        if (!digits && ++arg > 2) return false;
        digits = true;
        if (c >= '0' && c <= '9') c -= '0';
        else if (c >= 'a' && c <= 'f') c -= 'a' - 10;
        else return false;
        args[arg] = (args[arg] << 4) | c;
    }

    switch (command)
    {
        case 'i': case 'r': case 'x': case 'c': case 'f': case 'k': case 't': case 'T': case 'z': case 'y': return true;
        case 'w': return args[0] > 0 && args[1] > 0 && args[2] < 0x1000 && ((args[2] & 0xff) <= CHANGES || ((args[2] & 0xff) > 0x10 && (args[2] & 0xff) <= 0x10 + CHANGES));
        case 'q': return args[0] < 4 && args[1] <= 8;
        case 'd': case 'e': case 'E': return args[0] > 0 && args[1] > 0 && args[2] < SPRITES_PER_LIST;
        case 'm': return args[0] < PROBE_KINDS;
        case 's': return args[0] > 0 && (args[0] <= SUB_PROBES || (args[0] >= SUB_TOGGLE_FIRST && args[0] <= SUB_TOGGLE_LAST));
        case 'l': return args[0] < 8;
        default: return false;
    }
}

// Full size sprites, with half of the player's car in each
static void fill_sprites(uint16_t count, uint16_t layout)
{
    volatile uint16_t *sprite = SPRITE_RAM;

    *SPRITE_FRAME = 0;
    if (layout == 3) count = 0;
    for( int i = 0; i < 0x100; i++ ) PALETTE_RAM[0x800 + i] = i * 0x0421;
    for( int list = 0; list < 4; list++ )
    {
        for( uint16_t i = 0; i < SPRITES_PER_LIST; i++ )
        {
            uint16_t x = 128, y = 0x60;
            if (layout == 0)
            {
                x = (i * 37) % 256;
                y = 0x10 + (i * 23) % 160;
            }
            else if (layout == 1) x = (i * 37) % 256;
            else if (layout == 4) y = 0xa8;
            const bool used = i < count;
            *sprite++ = used ? 0x7e00 | y : 0;
            *sprite++ = used ? (0x80 << 7) | 0x3f : 0;
            *sprite++ = used ? x : 0;
            *sprite++ = used ? 0x04db : 0;
        }
    }
}

static void fill_same(uint16_t w0, uint16_t w1, uint16_t w2)
{
    volatile uint16_t *sprite = SPRITE_RAM;

    *SPRITE_FRAME = 0;
    for( int i = 0; i < 0x100; i++ ) PALETTE_RAM[0x800 + i] = i * 0x0421;
    for( uint16_t i = 0; i < SPRITES_PER_LIST * 4; i++ )
    {
        *sprite++ = w0;
        *sprite++ = w1;
        *sprite++ = w2;
        *sprite++ = same_tile;
    }
}

typedef struct __attribute__((packed))
{
    volatile uint16_t *addr;
    uint16_t value;
} Change;

static Change changes[CHANGES];
static uint16_t change_old[CHANGES];
static uint16_t change_count;

// Which word of the sprite changes, and what is XORed or put into it
static const struct { uint8_t word; uint16_t mask; uint16_t value; } change_defs[CHANGES] =
{
    { 2, 0x01ff, 0 },        // X, 32 to the right, set below
    { 0, 0x01ff, 0 },        // Y, 16 down, set below
    { 1, 0x003f, 31 },       // zoom X, half
    { 0, 0x7e00, 31 << 9 },  // zoom Y, half
    { 1, 0x7f80, 0x81 << 7 },// colour
    { 3, 0xffff, 0x04dc },   // tile
    { 2, 0x4000, 0x4000 },   // flip X
    { 2, 0x8000, 0x8000 },   // flip Y
};

static void init_changes(uint16_t only)
{
    volatile uint16_t *sprite = SPRITE_RAM;

    *SPRITE_FRAME = 0;
    for( int i = 0; i < 0x10; i++ )
    {
        // Not up to white, so that all of the steps can be told apart
        PALETTE_RAM[0x800 + i] = (i + i / 2 + 2) * 0x0421;
        PALETTE_RAM[0x810 + i] = (i + i / 2 + 2) * 0x0021 + 0x0400;
    }
    for( uint16_t i = 0; i < SPRITES_PER_LIST * 16; i++ ) sprite[i] = 0;

    change_count = 0;
    for( int i = 0; i <= CHANGES; i++ )
    {
        const uint16_t x = 16 + 72 * (i % 4), y = 0x18 + 0x48 * (i / 4);
        sprite = SPRITE_RAM + i * 4;
        sprite[0] = 0x7e00 | y;
        sprite[1] = (0x80 << 7) | 0x3f;
        sprite[2] = x;
        sprite[3] = same_tile;
        if (i == 0 || (only != 0 && only < 0x10 && only != i)) continue;

        const int kind = only >= 0x10 ? only - 0x10 : i;
        const uint8_t word = change_defs[kind - 1].word;
        const uint16_t mask = change_defs[kind - 1].mask;
        uint16_t value = change_defs[kind - 1].value;
        if (kind == 1) value = x + 32;
        if (kind == 2) value = y + 16;
        if (kind == 6) value = same_tile + 1;
        changes[change_count].addr = sprite + word;
        changes[change_count].value = (sprite[word] & ~mask) | value;
        change_old[change_count] = sprite[word];
        change_count++;
    }
}

static void draw_sprite(uint16_t index, uint16_t x)
{
    volatile uint16_t *sprite = SPRITE_RAM + index * 4;
    sprite[0] = 0x7e00 | 0x60;
    sprite[1] = (0x80 << 7) | 0x3f;
    sprite[2] = x;
    sprite[3] = 0x04db;
}

static void init_frames(uint16_t what)
{
    fill_sprites(0, 0);
    on_layer(BG0);
    pen_color(0x10);
    for( int y = 11; y < 22; y++ )
    {
        for( int x = 0; x < 40; x++ ) sym_at(x, y, what == 2 || (what == 1 && x >= 4 && x < 14) ? SYM_BOX : 0);
    }
    TC0100SCN_Ctrl->bg0_x = 0;

    if (what == 0)
    {
        draw_sprite(0, 40);
        draw_sprite(SPRITES_PER_LIST, 200);
    }

    if (what == 3)
    {
        *road_page = 8;
        sub_start_probe(SUB_ROAD_PAGE);
    }
}

// The layer that is tested has a colour in this frame
static void set_colors(uint16_t what, bool visible)
{
    const uint16_t color = visible ? 0x7fff : 0;
    if (what == 0)
    {
        for( int i = 0x800; i < 0x810; i++ ) PALETTE_RAM[i] = color;
    }
    else if (what < 3)
    {
        for( int i = 0x100; i < 0x110; i++ ) PALETTE_RAM[i] = color;
    }
    else
    {
        for( int i = 0xc00; i < 0x1000; i++ ) PALETTE_RAM[i] = color;
    }
}

static void run_frame(uint16_t what, uint16_t show)
{
    static uint32_t last_dma;

    // Level 6 comes before the handler of level 4 that this waits for
    wait_vblank();
    const uint32_t dma = dma_count;
    const uint16_t frame = ((dma & 3) << 1) | (dma == last_dma);
    last_dma = dma;

    if (what == 0) *SPRITE_FRAME = frame < 2 ? 1 : 0;
    if (what == 1) TC0100SCN_Ctrl->bg0_x = frame == 0 ? -160 : 0;
    if (what == 2)
    {
        on_layer(BG0);
        pen_color(0x10);
        for( int y = 13; y < 18; y++ )
        {
            for( int x = 6; x < 12; x++ ) sym_at(x, y, frame == 0 ? 0 : SYM_BOX);
        }
    }
    if (what == 3) *road_page = frame == 0 ? 9 : 8;
    set_colors(what, show == 8 || show == frame);
}

static bool start()
{
    bool running = true;
    if (command == 'f') fill_sprites(args[0], args[1]);
    if (command == 'f' && args[1] == 3)
    {
        draw_sprite(0, 40);
        draw_sprite(SPRITES_PER_LIST, 200);
    }
    if (command == 'z') fill_same(args[0], args[1], args[2]);
    if (command == 'y') same_tile = args[0];
    if (command == 'w') init_changes(args[2] & 0xff);
    if (command == 'e') fill_sprites(0, 0);
    if (command == 'e' || command == 'E') draw_sprite(args[2], 40);
    if (command == 's') running = sub_start_probe(args[0]);
    else if (command == 'l') running = sub_start_loop(args[0]);
    else running = sub_start_probe(0);
    if (command == 'q') init_frames(args[0]);
    if (command == 'c') probe_ctrl(args[0]);

    on_layer(FG0);
    pen_color(0);
    print_at(4, 6, "BUS PROBE");
    print_at(4, 9, "%c %X %06X %04X   ", command, (unsigned)args[0], (unsigned)args[1], (unsigned)args[2]);
    print_at(4, 11, running ? "               " : "SUB CPU FAILED ");
    return running;
}

static void init()
{
    reset_screen();
    line_pos = 0;
    command = 'i';
    start();
}

static void update()
{
    const uint32_t vblank = vblank_count;

    switch (command)
    {
        case 'm':
            while (vblank == vblank_count) probe_loop(args[0], LOOP_COUNT, (volatile void *)args[1], args[2]);
            break;

        case 'r':
            wait_vblank();
            probe_ctrl(CPUA_CTRL_DEFAULT & ~1);
            spin(500 + (phase++ & 15));
            probe_ctrl(CPUA_CTRL_DEFAULT);
            break;

        case 'l':
            sub_start_loop(args[0]);
            spin(500 + (phase++ & 63));
            probe_ctrl(CPUA_CTRL_DEFAULT & ~1);
            spin(500);
            break;

        case 'x':
            wait_vblank();
            probe_reset();
            break;

        case 'q':
            run_frame(args[0], args[1]);
            break;

        case 'd':
            probe_window(SPRITE_FRAME, args[2] << 16, args[0], args[1]);
            break;

        case 'e':
        case 'E':
            probe_window(SPRITE_RAM + args[2] * 4 + 2, 200 << 16 | 40, args[0], args[1]);
            break;

        case 'w':
            probe_multi(changes, change_count, args[0], args[1], args[2] >> 8);
            spin(400);
            for( int i = 0; i < change_count; i++ ) *changes[i].addr = change_old[i];
            break;

        case 't':
        case 'T':
            probe_stop((void *)(SHARED_RAM + 0x1000), command == 'T');
            *SPRITE_FRAME = args[phase++ & 1];
            break;

        default:
            probe_stop((void *)(SHARED_RAM + 0x1000), command == 'i' && args[0] != 0);
            break;
    }

    while (debug_link_available() > 0)
    {
        const int c = debug_link_getc();
        if (c == '\n')
        {
            const char old_command = command;
            const uint32_t old_args[3] = { args[0], args[1], args[2] };
            const bool valid = parse();
            line_pos = 0;
            if (valid && command == 'k')
            {
                *(volatile uint16_t *)args[0] = args[1];
                command = old_command;
                for( int i = 0; i < 3; i++ ) args[i] = old_args[i];
                debug_link_write("OK\n", 3);
                debug_link_flush();
                continue;
            }
            if (!valid) command = 'i';
            if (!start()) debug_link_write("FAILED\n", 7);
            else if (valid) debug_link_write("OK\n", 3);
            else debug_link_write("ERROR\n", 6);
            debug_link_flush();
        }
        else if (line_pos < sizeof(line)) line[line_pos++] = c;
    }
}

static void deinit()
{
    sub_start(SUB_BLOCK_OFFSET);
}

PAGE_REGISTER(bus_probe, init, update, deinit);

#endif // HAS_SUB_CPU
