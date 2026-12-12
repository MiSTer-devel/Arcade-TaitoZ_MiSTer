#include "../system.h"

#if HAS_TC0100SCN

#include "../page.h"

#include "../util.h"
#include "../tilemap.h"
#include "../input.h"
#include "../obj_test.h"
#include "../color.h"

#if GAME_SCI
#define PEN_BG0 PAL_TEXT_WHITE
#define PEN_BG0_ROWSCROLL PAL_TEXT_YELLOW
#define PEN_BG1 PAL_TEXT_GREEN
#else
#define PEN_BG0 1
#define PEN_BG0_ROWSCROLL 8
#define PEN_BG1 2
#endif

static uint16_t frame_count = 0;

static void init()
{
    reset_screen();

    frame_count = 0;

    // Max extent corner boundaries
    on_layer(BG0); pen_color(0);
    sym_at(1, 1, SYM_BOX);
    sym_at(1, SCREEN_ROWS, SYM_BOX);
    sym_at(40, 1, SYM_BOX);
    sym_at(40, SCREEN_ROWS, SYM_BOX);

    // Should not be visible
    pen_color(1);
    sym_at(0, 1, SYM_SQUARE);
    sym_at(1, 0, SYM_SQUARE);
    sym_at(0, SCREEN_ROWS, SYM_SQUARE);
    sym_at(1, SCREEN_ROWS + 1, SYM_SQUARE);
    sym_at(40, 0, SYM_SQUARE);
    sym_at(41, 1, SYM_SQUARE);
    sym_at(40, SCREEN_ROWS + 1, SYM_SQUARE);
    sym_at(41, SCREEN_ROWS, SYM_SQUARE);

    pen_color(PEN_BG0);
    print_at(4, 5, "LAYER BG0");
    on_layer(BG1);
    pen_color(PEN_BG1);
    print_at(4, 6, "LAYER BG1");
    on_layer(FG0);
    pen_color(3);
    print_at(4, 7, "LAYER FG0");

    on_layer(FG0);
    pen_color(0);
    print_at(4, 9, "The quick brown fox\njumps over the lazy dog.\n0123456789?/=-+*");

    sym_at(8,13,1);

    on_layer(BG0);
    pen_color(PEN_BG0_ROWSCROLL);
    sym_at(8, 14, SYM_BAR);
    sym_at(8, 15, SYM_BAR);
    sym_at(8, 16, SYM_BAR);
    //print_at(8, 14, "ROW\nSCROLL\nBG0");
#if GAME_SCI
    // No 'X' in the tile rom
    print_at(8, 18, "-16 ROW\n-8 SCROLL\n 0 BG0\n 8 STILL");
#else
    print_at(8, 18, "-16 ROW\n-8 SCROLL\n 0 BG0\n 8 FIXED");
#endif

    on_layer(BG1);
    pen_color(PEN_BG1);
#if GAME_SCI
    // Not enough digits in the tile rom, columns 19 to 28 are A to J
    print_at(19, 14, " COLSCROLL\n\nABCDEFGHIJ\n\n\nROWCOL\nSCROLL");
#else
    print_at(19, 14, " COLSCROLL\n1222222222\n9012345678\n\n\nROWCOL\nSCROLL");
#endif

    on_layer(ROZ);
    pen_color(0);
    sym_at(2, 1, 0x67);
    sym_at(1, 2, 0x67);
    sym_at(40, 27, 0x67);
    sym_at(39, 28, 0x67);

    for( int y = 0; y < 32; y++ )
    {
        TC0100SCN->bg0_rowscroll[18 * 8 + y] = y + 1;
    }

    for( int x = 0; x < 6; x++ )
    {
        TC0100SCN->bg1_colscroll[20 + x] = 4 + x;
    }
    for( int y = 0; y < 16; y++ )
    {
        TC0100SCN->bg1_rowscroll[20 * 8 + y] = y;
    }

#if HAS_TC0200OBJ
    TC0200OBJ_Inst *obj_ptr = TC0200OBJ;
    TC0200OBJ_Inst work;
    TC0200OBJ_Inst *o = &work;
    uint16_t cmd_base = OBJCMD_6BPP;
    obj_reset(o);
    obj_cmd(o, cmd_base); obj_commit_reset(o, &obj_ptr);
    obj_master_xy(o, 100, 20); obj_commit_reset(o, &obj_ptr);
 
    GridOptions opt;
    memset(&opt, 0, sizeof(opt));
    opt.w = 1; opt.h = 1;
    opt.extra = opt.zoom = 0b1;
    opt.tile = 1;
    
    opt.color = 24;
    obj_grid(4, 0, &opt, &obj_ptr);
    obj_grid(0, 4, &opt, &obj_ptr);
#endif

 }

static void update()
{
    wait_vblank();

    static uint16_t prev_dsw = 0;

    uint16_t dsw = input_dsw();

    if (prev_dsw != dsw)
    {
        reset_screen_config();
        prev_dsw = dsw;
    }
   
#if HAS_TC0200OBJ
    TC0200OBJ_Inst *obj_ptr = TC0200OBJ;
    TC0200OBJ_Inst work;
    TC0200OBJ_Inst *o = &work;
    
    if ((input_dsw() & 0x0040) == 0)
    {
        uint16_t cmd_base = OBJCMD_6BPP | OBJCMD_FLIPSCREEN;
        obj_reset(o);
        obj_cmd(o, cmd_base); obj_commit_reset(o, &obj_ptr);
        obj_master_xy(o, 98, 20); obj_commit_reset(o, &obj_ptr);
    }
    else
    {
        uint16_t cmd_base = OBJCMD_6BPP;
        obj_reset(o);
        obj_cmd(o, cmd_base); obj_commit_reset(o, &obj_ptr);
        obj_master_xy(o, 100, 20); obj_commit_reset(o, &obj_ptr);
    }
#endif

    for( int y = 0; y < 24; y++ )
    {
//        TC0100SCN->bg0_rowscroll[14 * 8 + y] = sine_wave[(frame_count*2+(y*4)) & 0xff] >> 4;
    }

       
    on_layer(FG0);
    pen_color(0);
    move_to(3, 2);
    //print("VBL: %05X  FRAME: %05X\n", vblank_count, frame_count);

    frame_count++;
}

PAGE_REGISTER(general_100scn, init, update, NULL);

#endif
