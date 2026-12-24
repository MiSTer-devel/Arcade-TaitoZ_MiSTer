#include "../system.h"

#if HAS_TC0370MSO

#include "../page.h"
#include "../util.h"
#include "../tilemap.h"
#include "../color.h"
#include "../sub_cpu.h"

// A still picture for setting up a scaler or a capture card: sampling phase, levels and cropping.
// All of it but the road is FG0, with characters made here, so every pixel is known. The screen is
// 320x240, tiles (1, 1) to (40, 30).
//
// The board shows 320 columns that start 2 pixels to the right of where MAME has them: with the scroll
// values of reset_screen, MAME's columns 2 to 321. So FG0 is moved by FG0_SHIFT here, to have tile 1
// start at the first column that the board shows.
//
//   edges     the outermost line of pixels on each side is red, the next one green and the third blue.
//             A crop that takes a line off shows green or blue at the edge. The white blocks are the
//             middles of the four sides. The tiles around the screen have the same in yellow, cyan
//             and magenta, going away from the screen: MAME does not show them.
//   bars      white, yellow, cyan, green, magenta, red, blue and black at full level
//   ramps     red, green, blue and grey, all 32 levels, 0 on the left, 8 pixels each
//   road      a strip 16 pixels wide near the right side, where the frame has a gap. Each line of the
//             road RAM has a colour: blue (even) and grey (odd) in turn, yellow for every 8th (lines 7, 15,
//             23...), and line 14 white, 15 green, 254 magenta, 255 red. MAME has line 15 on the first
//             line of the screen and 254 on the last.
//   patterns  first row:  lines of one pixel, upright and level, a checkerboard of single pixels, and
//                         upright lines of two pixels
//             second row: upright lines of one pixel in red, green and blue, and magenta next to green
//             third row:  one upright line in 8 pixels, one level line in 8, one pixel in 8x8, and level
//                         lines of two pixels

enum
{
    CH_SOLID1 = 1,          // from reset_screen
    CH_SOLID2 = 0x80, CH_SOLID3,
    CH_V1, CH_H1, CH_CHECK, CH_V2, CH_H2, CH_V12, CH_VLINE, CH_HLINE, CH_DOT,
    CH_TOP, CH_BOTTOM, CH_LEFT, CH_RIGHT, CH_TL, CH_TR, CH_BL, CH_BR,
    CH_OUT_TOP, CH_OUT_BOTTOM, CH_OUT_LEFT, CH_OUT_RIGHT,
};

#if GAME_DBLAXLE
#define FG0_SHIFT 0     // not needed on this board
#else
#define FG0_SHIFT 2
#endif
#define ROAD_X 304      // centre of the strip, in MAME's columns
#define GAP_X 38        // first of the two tiles that the frame leaves out for it

#define BACKGROUND 0x2108   // level 8 of 31 in each channel

#define COL_TEXT 0      // all pens white
#define COL_RGB 1       // red, green, blue
#define COL_YCM 2       // yellow, cyan, magenta
#define COL_MG 3        // magenta, green
#define COL_G 4         // pen 1 green
#define COL_B 5         // pen 1 blue
#define COL_OUT 6       // yellow, cyan, magenta: outside of the 320x240 that MAME shows
#define COL_RAMP 8      // 32 groups: pen 1 red, 2 green, 3 blue of a level
#define COL_GREY 40     // 11 groups: 3 levels of grey each

static void solid(uint8_t pen)
{
    for( int i = 0; i < 8; i++ ) fg0_row(pen, pen, pen, pen, pen, pen, pen, pen);
}

// The frame: the pen of a pixel by how far it is from the edges that the character is on
static void frame_char(bool top, bool bottom, bool left, bool right)
{
    static const uint8_t pens[8] = { 1, 2, 3, 0, 0, 0, 0, 0 };
    for( int y = 0; y < 8; y++ )
    {
        uint8_t row[8];
        for( int x = 0; x < 8; x++ )
        {
            int d = 7;
            if (top && y < d) d = y;
            if (bottom && 7 - y < d) d = 7 - y;
            if (left && x < d) d = x;
            if (right && 7 - x < d) d = 7 - x;
            row[x] = pens[d];
        }
        fg0_row(row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7]);
    }
}

static void make_chars()
{
    fg0_gfx(CH_SOLID2);
    solid(2);
    solid(3);
    for( int i = 0; i < 8; i++ ) fg0_row(1, 0, 1, 0, 1, 0, 1, 0);                    // CH_V1
    for( int i = 0; i < 8; i++ ) { int p = (i & 1) ^ 1; fg0_row(p, p, p, p, p, p, p, p); }   // CH_H1
    for( int i = 0; i < 8; i++ ) { int p = i & 1; fg0_row(!p, p, !p, p, !p, p, !p, p); }     // CH_CHECK
    for( int i = 0; i < 8; i++ ) fg0_row(1, 1, 0, 0, 1, 1, 0, 0);                    // CH_V2
    for( int i = 0; i < 8; i++ ) { int p = (i & 2) ? 0 : 1; fg0_row(p, p, p, p, p, p, p, p); } // CH_H2
    for( int i = 0; i < 8; i++ ) fg0_row(1, 2, 1, 2, 1, 2, 1, 2);                    // CH_V12
    for( int i = 0; i < 8; i++ ) fg0_row(0, 0, 0, 1, 0, 0, 0, 0);                    // CH_VLINE
    for( int i = 0; i < 8; i++ ) { int p = i == 3; fg0_row(p, p, p, p, p, p, p, p); }        // CH_HLINE
    for( int i = 0; i < 8; i++ ) fg0_row(0, 0, 0, i == 3, 0, 0, 0, 0);               // CH_DOT
    frame_char(true, false, false, false);
    frame_char(false, true, false, false);
    frame_char(false, false, true, false);
    frame_char(false, false, false, true);
    frame_char(true, false, true, false);
    frame_char(true, false, false, true);
    frame_char(false, true, true, false);
    frame_char(false, true, false, true);
    // The same for the tiles around the screen, so the nearest line to the screen is pen 1
    frame_char(false, true, false, false);
    frame_char(true, false, false, false);
    frame_char(false, false, false, true);
    frame_char(false, false, true, false);
}

static void make_palette()
{
    const uint16_t R = 0x001f, G = 0x03e0, B = 0x7c00;

    for( int i = 0; i < 0x400; i++ ) PALETTE_RAM[i] = 0;
    // The background, where no layer draws: not black, so that the picture's area shows against a border
    PALETTE_RAM[0] = BACKGROUND;
    for( int pen = 1; pen < 4; pen++ ) PALETTE_RAM[COL_TEXT * 16 + pen] = R | G | B;
    PALETTE_RAM[COL_RGB * 16 + 1] = R; PALETTE_RAM[COL_RGB * 16 + 2] = G; PALETTE_RAM[COL_RGB * 16 + 3] = B;
    PALETTE_RAM[COL_YCM * 16 + 1] = R | G; PALETTE_RAM[COL_YCM * 16 + 2] = G | B; PALETTE_RAM[COL_YCM * 16 + 3] = R | B;
    PALETTE_RAM[COL_MG * 16 + 1] = R | B; PALETTE_RAM[COL_MG * 16 + 2] = G;
    PALETTE_RAM[COL_G * 16 + 1] = G;
    PALETTE_RAM[COL_B * 16 + 1] = B;
    PALETTE_RAM[COL_OUT * 16 + 1] = R | G; PALETTE_RAM[COL_OUT * 16 + 2] = G | B; PALETTE_RAM[COL_OUT * 16 + 3] = R | B;
    for( int level = 0; level < 32; level++ )
    {
        PALETTE_RAM[(COL_RAMP + level) * 16 + 1] = level;
        PALETTE_RAM[(COL_RAMP + level) * 16 + 2] = level << 5;
        PALETTE_RAM[(COL_RAMP + level) * 16 + 3] = level << 10;
        PALETTE_RAM[(COL_GREY + level / 3) * 16 + 1 + level % 3] = level | level << 5 | level << 10;
    }
}

// Palette groups of the road, see the text at the top
enum { RD_DARK, RD_LIGHT, RD_EIGHTH, RD_15, RD_254, RD_14, RD_255, RD_COUNT };

static void make_road()
{
    static const uint16_t colors[RD_COUNT] = { 0x4000, 0x4e73, 0x03ff, 0x03e0, 0x7c1f, 0x7fff, 0x001f };
    // Three groups for the body in each colour bank. The fourth is for the edges, whose graphic can't be
    // turned off: it has the colour of the background
    for( int g = 0; g < RD_COUNT; g++ )
        for( int pen = 4; pen < 8; pen++ ) PALETTE_RAM[(0xc0 + (g / 3) * 4 + g % 3) * 16 + pen] = colors[g];
    for( int bank = 0; bank < (RD_COUNT + 2) / 3; bank++ )
        for( int pen = 4; pen < 8; pen++ ) PALETTE_RAM[(0xc0 + bank * 4 + 3) * 16 + pen] = BACKGROUND;

    const uint16_t x_offset = (0xa7 + 319 - 0x600 - ROAD_X) & 0x7ff;
    for( int l = 0; l < 256; l++ )
    {
        int g = (l & 1) ? RD_LIGHT : RD_DARK;
        if ((l & 7) == 7) g = RD_EIGHTH;
        if (l == 14) g = RD_14;
        if (l == 15) g = RD_15;
        if (l == 254) g = RD_254;
        if (l == 255) g = RD_255;
        // Edges of 8 without their background, so only the 16 pixels of the body are drawn
        uint16_t words[4] = { 0x1808, 0x1808, x_offset | (g % 3) << 11, (g / 3) << 12 | 0x0139 };
        for( int w = 0; w < 4; w++ ) sub_command(SUB_WRITE, ROAD_RAM + l * 8 + w * 2, &words[w]);
    }
    uint16_t control = 0;
    sub_command(SUB_WRITE, ROAD_RAM + 0x1ffe, &control);
}

static void block(int x, int y, int w, int h, int color, uint16_t ch)
{
    pen_color(color);
    for( int j = 0; j < h; j++ )
        for( int i = 0; i < w; i++ ) sym_at(x + i, y + j, ch);
}

static void init()
{
    reset_screen();
    for( int i = 0; i < SPRITE_RAM_SIZE / 2; i++ ) SPRITE_RAM[i] = 0;
    sub_start(SUB_BLOCK_OFFSET);        // clears the road
    make_chars();
    make_palette();
    make_road();
#if HAS_TC0480SCP
    TC0480SCP_Ctrl->fg0_x = SCP_FG0_X + FG0_SHIFT;
#else
    TC0100SCN_Ctrl->fg0_x = 8 + FG0_SHIFT;      // the register can't be read. 8 is what reset_screen sets
#endif
    on_layer(FG0);

    // The frame, with a block at the middle of each side
    block(2, 1, 38, 1, COL_RGB, CH_TOP);
    block(2, 30, 38, 1, COL_RGB, CH_BOTTOM);
    block(1, 2, 1, 28, COL_RGB, CH_LEFT);
    block(40, 2, 1, 28, COL_RGB, CH_RIGHT);
    block(1, 1, 1, 1, COL_RGB, CH_TL);
    block(40, 1, 1, 1, COL_RGB, CH_TR);
    block(1, 30, 1, 1, COL_RGB, CH_BL);
    block(40, 30, 1, 1, COL_RGB, CH_BR);
    // Around the screen, where MAME shows nothing: yellow, cyan and magenta going away from it
    block(0, 0, 42, 1, COL_OUT, CH_OUT_TOP);
    block(0, 31, 42, 1, COL_OUT, CH_OUT_BOTTOM);
    block(0, 1, 1, 30, COL_OUT, CH_OUT_LEFT);
    block(41, 1, 1, 30, COL_OUT, CH_OUT_RIGHT);
    block(GAP_X, 0, 2, 2, COL_TEXT, 0);      // the gap for the road
    block(GAP_X, 30, 2, 2, COL_TEXT, 0);
    block(20, 1, 2, 1, COL_TEXT, CH_SOLID1);
    block(20, 30, 2, 1, COL_TEXT, CH_SOLID1);
    block(1, 15, 1, 2, COL_TEXT, CH_SOLID1);
    block(40, 15, 1, 2, COL_TEXT, CH_SOLID1);

    pen_color(COL_TEXT);
    print_at(12, 2, "VIDEO TUNE 320 240");

    // Bars
    block(5, 3, 4, 2, COL_TEXT, CH_SOLID1);
    block(9, 3, 4, 2, COL_YCM, CH_SOLID1);
    block(13, 3, 4, 2, COL_YCM, CH_SOLID2);
    block(17, 3, 4, 2, COL_RGB, CH_SOLID2);
    block(21, 3, 4, 2, COL_YCM, CH_SOLID3);
    block(25, 3, 4, 2, COL_RGB, CH_SOLID1);
    block(29, 3, 4, 2, COL_RGB, CH_SOLID3);

    // Ramps
    for( int level = 0; level < 32; level++ )
    {
        block(5 + level, 6, 1, 2, COL_RAMP + level, CH_SOLID1);
        block(5 + level, 8, 1, 2, COL_RAMP + level, CH_SOLID2);
        block(5 + level, 10, 1, 2, COL_RAMP + level, CH_SOLID3);
        block(5 + level, 12, 1, 2, COL_GREY + level / 3, level % 3 == 0 ? CH_SOLID1 : CH_SOLID2 + level % 3 - 1);
    }
    pen_color(COL_TEXT);
    print_at(3, 6, "R"); print_at(3, 8, "G"); print_at(3, 10, "B"); print_at(3, 12, "W");
    print_at(5, 14, "0"); print_at(20, 14, "15 16"); print_at(35, 14, "31");

    // Patterns
    block(3, 16, 8, 3, COL_TEXT, CH_V1);
    block(12, 16, 8, 3, COL_TEXT, CH_H1);
    block(21, 16, 8, 3, COL_TEXT, CH_CHECK);
    block(30, 16, 8, 3, COL_TEXT, CH_V2);

    block(3, 20, 8, 3, COL_RGB, CH_V1);
    block(12, 20, 8, 3, COL_G, CH_V1);
    block(21, 20, 8, 3, COL_B, CH_V1);
    block(30, 20, 8, 3, COL_MG, CH_V12);

    block(3, 24, 8, 3, COL_TEXT, CH_VLINE);
    block(12, 24, 8, 3, COL_TEXT, CH_HLINE);
    block(21, 24, 8, 3, COL_TEXT, CH_DOT);
    block(30, 24, 8, 3, COL_TEXT, CH_H2);

    pen_color(COL_TEXT);
    print_at(3, 28, "1 PIXEL LINES AND DOTS");
}

static void update()
{
}

static void deinit()
{
    set_default_palette();
}

PAGE_REGISTER(video_tune, init, update, deinit);

#endif // HAS_TC0370MSO
