#include "games.h"
#include "sim_core.h"
#include "sim_sdram.h"
#include "sim_ddr.h"
#include "mra_loader.h"

#include "TaitoZ.h"
#include "TaitoZ___024root.h"

#include "file_search.h"
#include <string.h>
#include <cstdio>
#include <iterator>

static const char *game_names[N_GAMES] = {"sci", "sciu", "sci_test", "chasehq"};
static const char *board_names[N_BOARDS] = {"contcirc", "chasehq", "enforce", "bshark", "sci", "nightstr", "aquajack", "spacegun", "dblaxle", "racingb"};

game_t game_find(const char *name)
{
    for (int i = 0; i < N_GAMES; i++)
    {
        if (!strcasecmp(name, game_names[i]))
        {
            return (game_t)i;
        }
    }

    return GAME_INVALID;
}

const char *board_name(board_t board)
{
    if (board >= N_BOARDS)
        return "INVALID";
    return board_names[board];
}

static bool load_audio(const char *name)
{
    std::vector<uint8_t> data;
    if (!g_fs.LoadFile(name, data))
    {
        printf("Could not open audio rom %s\n", name);
        return false;
    }

    memcpy(gSimCore.mTop->rootp->sim_top__DOT__taitoz_inst__DOT__sound_rom__DOT__ram.m_storage, data.data(), data.size());

    return true;
}

// The PROM that decides the priority of the layers
static bool load_prio_prom(const char *name)
{
    std::vector<uint8_t> data;
    auto &prom = gSimCore.mTop->rootp->sim_top__DOT__taitoz_inst__DOT__prio_prom.m_storage;
    if (!g_fs.LoadFile(name, data) || data.size() != std::size(prom))
    {
        printf("Could not load priority prom %s\n", name);
        return false;
    }

    for (size_t i = 0; i < data.size(); i++)
        prom[i] = data[i] & 7;

    return true;
}

// Four 16-bit ROMs that make a 64-bit word, the first one has the low bits
static void load_sprites(const char *const (&names)[4], uint32_t base = OBJ_DATA_DDR_BASE)
{
    for (int i = 0; i < 4; i++)
    {
        std::vector<uint8_t> data;
        if (!g_fs.LoadFile(names[i], data))
        {
            printf("Could not open sprite rom %s\n", names[i]);
            return;
        }

        std::vector<uint8_t> bytes[2];
        for (size_t n = 0; n < data.size(); n++)
            bytes[n & 1].push_back(data[n]);
        gSimCore.mDDRMemory->load_data(bytes[0], base + i * 2, 8);
        gSimCore.mDDRMemory->load_data(bytes[1], base + i * 2 + 1, 8);
    }
}

static void load_sci_common()
{
    g_fs.addSearchPath("../roms/sci.zip");

    load_audio("c09-34.31");
    load_prio_prom("c09-20.71");

    gSimCore.mSDRAM->load_data("c09-33.6", SUB_ROM_SDR_BASE + 1, 2);
    gSimCore.mSDRAM->load_data("c09-32.5", SUB_ROM_SDR_BASE + 0, 2);

    gSimCore.mSDRAM->load_data("c09-05.16", SCN0_ROM_SDR_BASE, 1);
    gSimCore.mSDRAM->load_data("c09-07.15", ROAD_ROM_SDR_BASE, 1);

    gSimCore.mSDRAM->load_data("c09-14.42", ADPCMA_ROM_SDR_BASE + 0x000000, 1);
    gSimCore.mSDRAM->load_data("c09-13.43", ADPCMA_ROM_SDR_BASE + 0x080000, 1);
    gSimCore.mSDRAM->load_data("c09-12.44", ADPCMA_ROM_SDR_BASE + 0x100000, 1);
    gSimCore.mSDRAM->load_data("c09-15.29", ADPCMB_ROM_SDR_BASE, 1);

    load_sprites({"c09-04.52", "c09-02.54", "c09-03.53", "c09-01.55"});
    gSimCore.mDDRMemory->load_data("c09-06.37", OBJ_MAP_DDR_BASE, 1);
    gSimCore.mDDRMemory->load_data("c09-16.17", OBJ_ZOOM_DDR_BASE, 1);
    gSimCore.mDDRMemory->load_data("c09-17.24", OBJ_ZOOM_DDR_BASE + 0x10000, 1);
    gSimCore.mDDRMemory->load_data("c09-18.25", OBJ_ZOOM_DDR_BASE + 0x10400, 1);
}

static void load_sci()
{
    load_sci_common();

    gSimCore.mSDRAM->load_data("c09-37.43", CPU_ROM_SDR_BASE + 1, 2);
    gSimCore.mSDRAM->load_data("c09-38.40", CPU_ROM_SDR_BASE + 0, 2);
    gSimCore.mSDRAM->load_data("c09-42.38", CPU_ROM_SDR_BASE + 0x40001, 2);
    gSimCore.mSDRAM->load_data("c09-39.41", CPU_ROM_SDR_BASE + 0x40000, 2);
}

static void load_sciu()
{
    g_fs.addSearchPath("../roms/sciu.zip");
    load_sci_common();

    gSimCore.mSDRAM->load_data("c09-43.43", CPU_ROM_SDR_BASE + 1, 2);
    gSimCore.mSDRAM->load_data("c09-44.40", CPU_ROM_SDR_BASE + 0, 2);
    gSimCore.mSDRAM->load_data("c09-41.38", CPU_ROM_SDR_BASE + 0x40001, 2);
    gSimCore.mSDRAM->load_data("c09-39.41", CPU_ROM_SDR_BASE + 0x40000, 2);
}

static void load_sci_test()
{
    // Other start pages are in directories of their own, use --rom-path for them
    g_fs.addSearchPath("../testroms/build/sci_test/sci");
    load_sci();
}

static void load_chasehq()
{
    g_fs.addSearchPath("../roms/chasehq.zip");

    load_audio("b52-137.51");
    load_prio_prom("b52-01.7");

    gSimCore.mSDRAM->load_data("b52-130.36", CPU_ROM_SDR_BASE + 1, 2);
    gSimCore.mSDRAM->load_data("b52-136.29", CPU_ROM_SDR_BASE + 0, 2);
    gSimCore.mSDRAM->load_data("b52-131.37", CPU_ROM_SDR_BASE + 0x40001, 2);
    gSimCore.mSDRAM->load_data("b52-129.30", CPU_ROM_SDR_BASE + 0x40000, 2);
    gSimCore.mSDRAM->load_data("b52-132.39", SUB_ROM_SDR_BASE + 1, 2);
    gSimCore.mSDRAM->load_data("b52-133.55", SUB_ROM_SDR_BASE + 0, 2);

    gSimCore.mSDRAM->load_data("b52-29.27", SCN0_ROM_SDR_BASE, 1);
    gSimCore.mSDRAM->load_data("b52-28.4", ROAD_ROM_SDR_BASE, 1);

    gSimCore.mSDRAM->load_data("b52-115.71", ADPCMA_ROM_SDR_BASE + 0x000000, 1);
    gSimCore.mSDRAM->load_data("b52-114.72", ADPCMA_ROM_SDR_BASE + 0x080000, 1);
    gSimCore.mSDRAM->load_data("b52-113.73", ADPCMA_ROM_SDR_BASE + 0x100000, 1);
    gSimCore.mSDRAM->load_data("b52-116.70", ADPCMB_ROM_SDR_BASE, 1);

    load_sprites({"b52-34.5", "b52-35.7", "b52-36.9", "b52-37.11"});
    load_sprites({"b52-30.4", "b52-31.6", "b52-32.8", "b52-33.10"}, OBJ1_DATA_DDR_BASE);
    gSimCore.mDDRMemory->load_data("b52-38.34", OBJ_MAP_DDR_BASE, 1);
    gSimCore.mDDRMemory->load_data("b52-50.66", OBJ_ZOOM_DDR_BASE, 1);
    gSimCore.mDDRMemory->load_data("b52-49.68", OBJ_ZOOM_DDR_BASE + 0x10000, 1);
}

bool game_init(game_t game, const char *rom_path)
{
    g_fs.clearSearchPaths();
    if (rom_path && rom_path[0])
        g_fs.addSearchPath(rom_path);
    g_fs.addSearchPath(".");

    switch (game)
    {
    case GAME_SCI:
        load_sci();
        break;
    case GAME_SCIU:
        load_sciu();
        break;
    case GAME_SCI_TEST:
        load_sci_test();
        break;
    case GAME_CHASEHQ:
        load_chasehq();
        gSimCore.SetBoard(BOARD_CHASEHQ);
        return true;
    default:
        return false;
    }

    // It is the same board for the others
    gSimCore.SetBoard(BOARD_SCI);
    return true;
}

bool game_init_mra(const char *mra_path)
{
    g_fs.clearSearchPaths();

    // Add common ROM search paths
    std::vector<std::string> searchPaths = {".", "../roms/"};

    // Add ROM search paths
    for (const auto &path : searchPaths)
    {
        g_fs.addSearchPath(path);
    }

    // Add the directory containing the MRA file as a search path
    std::string mraPathStr(mra_path);
    size_t lastSlash = mraPathStr.find_last_of("/\\");
    if (lastSlash != std::string::npos)
    {
        g_fs.addSearchPath(mraPathStr.substr(0, lastSlash));
    }

    // Load the MRA file
    MRALoader loader;
    std::vector<uint8_t> romData;
    uint32_t address = 0;

    if (!loader.load(mra_path, romData, address))
    {
        printf("Failed to load MRA file '%s': %s\n", mra_path, loader.getLastError().c_str());
        return false;
    }

    printf("Loaded MRA: %s\n", mra_path);
    printf("ROM data size: %zu bytes\n", romData.size());

    if (address == 0)
    {
        if (!gSimCore.SendIOCTLData(0, romData))
        {
            printf("Failed to send ROM data via ioctl\n");
            return false;
        }
    }
    else
    {
        if (!gSimCore.SendIOCTLDataDDR(0, address, romData))
        {
            printf("Failed to send ROM data via DDR\n");
            return false;
        }
    }

    // The gear indicator, not all games have one
    if (loader.load(mra_path, romData, address, 1) && !gSimCore.SendIOCTLData(1, romData))
        return false;

    printf("Successfully loaded MRA: %s\n", mra_path);
    return true;
}
