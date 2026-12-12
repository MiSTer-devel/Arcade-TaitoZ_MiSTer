#if !defined(COLOR_H)
#define COLOR_H 1

#include "system.h"

#if defined(GAME_SCI)
#define RGB_ENCODE(r,g,b) ((((b) & 0xF8) << 7) | (((g) & 0xF8) << 2) | (((r) & 0xF8) >> 3))
#elif defined(GAME_DRIFTOUT) || defined(GAME_FINALB)
#define RGB_ENCODE(r,g,b) ((((r) & 0xF8) << 7) | (((g) & 0xF8) << 2) | (((b) & 0xF8) >> 3))
#elif defined(GAME_FINALB)
#define RGB_ENCODE(r,g,b) ((((r) & 0xF0) << 0) | (((g) & 0xF0) >> 4) | (((b) & 0xF0) << 4))
#else
#define RGB_ENCODE(r,g,b) ((((r) & 0xF0) << 8) | (((g) & 0xF0) << 4) | (((b) & 0xF0) >> 0) \
                       | (((r) & 0x08) >> 0) | (((g) & 0x08) >> 1) | (((b) & 0x08) >> 2))
#endif

#if GAME_SCI
// The letters in the SCI tile rom are pen 2 on an opaque pen 1 background
#define PAL_TEXT_WHITE  40
#define PAL_TEXT_GREEN  41
#define PAL_TEXT_YELLOW 42
#endif

void set_palettes(uint16_t pal_index, uint16_t pal_count, uint16_t *colors);

void set_gradient2(uint16_t pal_index, uint8_t r0, uint8_t g0, uint8_t b0,
                                       uint8_t r1, uint8_t g1, uint8_t b1);

void set_gradient3(uint16_t pal_index, uint8_t r0, uint8_t g0, uint8_t b0,
                                       uint8_t r1, uint8_t g1, uint8_t b1,
                                       uint8_t r2, uint8_t g2, uint8_t b2);

void set_default_palette();

#endif
