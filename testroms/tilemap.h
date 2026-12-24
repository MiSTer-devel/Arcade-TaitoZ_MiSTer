#if !defined(TILEMAP_H)
#define TILEMAP_H 1

#include <stdint.h>

typedef enum
{
    BG0 = 0,
    BG1,
    BG2,
    BG3,
    FG0,
    ROZ,
} Layer;


#if GAME_SCI
// Solid tiles from the SCI tile rom (C09-05), pens 1, 2 and 2
#define SYM_BOX 0x9a5
#define SYM_SQUARE 0x2323
#define SYM_BAR 0x2323
#elif GAME_DBLAXLE
// Solid tiles from the tile roms (C78-10 and C78-11), pens 1, 2 and 15
#define SYM_BOX 0x4b7
#define SYM_SQUARE 0x5e3
#define SYM_BAR 0x11aa
#elif GAME_DRIFTOUT
#define SYM_BOX 0x20
#define SYM_SQUARE 0x20
#else
#define SYM_BOX 0x1
#define SYM_SQUARE 0x1b
#endif

// Something that shows where each pixel of a tile is
#if GAME_DBLAXLE
#define SYM_DETAIL 0x18af
#else
#define SYM_DETAIL 0x10
#endif

#if !defined(SYM_BAR)
#define SYM_BAR 0x12
#endif


void on_layer(Layer layer);
void pen_color(int color);
void move_to(int x, int y);
void print(const char *fmt, ...);
void print_at(int x, int y, const char *fmt, ...);
void sym_at(int x, int y, uint16_t sym);

void fg0_gfx(int ch);
void fg0_row(uint8_t x0, uint8_t x1, uint8_t x2, uint8_t x3, uint8_t x4, uint8_t x5, uint8_t x6, uint8_t x7);
void fg0_row_2bpp(uint16_t r);

void reset_screen();
void reset_screen_config();

#endif
