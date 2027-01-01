#ifndef GAMES_H
#define GAMES_H 1

#include <stdint.h>

enum game_t : uint8_t
{
    GAME_SCI = 0,
    GAME_SCIU,
    GAME_SCI_TEST,
    GAME_CHASEHQ,

    N_GAMES,

    GAME_INVALID = 0xff
};

// The same as game_t in rtl/system_consts.sv
enum board_t : uint8_t
{
    BOARD_CONTCIRC = 0,
    BOARD_CHASEHQ,
    BOARD_ENFORCE,
    BOARD_BSHARK,
    BOARD_SCI,
    BOARD_NIGHTSTR,
    BOARD_AQUAJACK,
    BOARD_SPACEGUN,
    BOARD_DBLAXLE,
    BOARD_RACINGB,

    N_BOARDS
};

static const uint32_t CPU_ROM_SDR_BASE = 0x00000000;
static const uint32_t SCN0_ROM_SDR_BASE = 0x00900000;
static const uint32_t ADPCMA_ROM_SDR_BASE = 0x00b00000;
static const uint32_t ADPCMB_ROM_SDR_BASE = 0x00d00000;
static const uint32_t ROAD_ROM_SDR_BASE = 0x01000000;
static const uint32_t SUB_ROM_SDR_BASE = 0x01400000;
static const uint32_t OBJ_DATA_DDR_BASE = 0x38100000;
static const uint32_t OBJ1_DATA_DDR_BASE = 0x38300000;
static const uint32_t OBJ_MAP_DDR_BASE = 0x38500000;
static const uint32_t OBJ_ZOOM_DDR_BASE = 0x38580000;

game_t game_find(const char *name);
const char *board_name(board_t board);

// rom_path is a directory or zip file that is searched before the usual ones
bool game_init(game_t game, const char *rom_path = nullptr);
bool game_init_mra(const char *mra_path);

#endif // GAMES_H
