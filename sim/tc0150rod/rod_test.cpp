// Draws scenes with the TC0150ROD and compares them with what util/road_model.py has. Everything goes
// through the CPU interface, at random times, and the RAM is read back.
//
//   rod_test ROAD_ROM SCENES [NAME]
//
// SCENES is from scenes.py: for each scene its name (32 bytes), the road RAM (1000 words) and the
// palette index of each pixel (320 x 240 words, ffff where there is no road)

#include "Vrod_test.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static const int W = 320, H = 240;
static const int FIRST_PIXEL = 66;  // from the start of HSYNC to MAME's column 0
static const int FIRST_LINE = 14;   // from the end of VSYNC

static Vrod_test top;
static std::vector<uint8_t> sRom;
static int sRomDelay = 0;       // longest time for the ROM, in clocks
static int sRomWait = -1;
static int sTick = 0;
static long sErrors = 0;

static void Tick()
{
    top.ce_pixel = (sTick++ & 7) == 0;
    if (top.rom_req != top.rom_ack)
    {
        if (sRomWait < 0)
            sRomWait = sRomDelay / 2 + rand() % (sRomDelay / 2 + 1);
        else if (sRomWait == 0)
        {
            memcpy(&top.rom_data, &sRom[top.rom_address * 8], 8);
            top.rom_ack = top.rom_req;
            sRomWait = -1;
        }
        else
            sRomWait--;
    }
    top.clk = 0;
    top.eval();
    top.clk = 1;
    top.eval();
}

// Returns how many pixels it took
static double Access(int addr, bool write, int ds, uint16_t &data)
{
    int ticks = 0;
    top.CSn = 0;
    top.A = addr;
    top.RWn = !write;
    if (!write)
        top.UDSn = !(ds & 2), top.LDSn = !(ds & 1);
    for (int i = 0; i < 4; i++, ticks++)
        Tick();
    top.Din = data;
    top.UDSn = !(ds & 2), top.LDSn = !(ds & 1);
    while (top.DTACKn)
    {
        Tick();
        if (++ticks > 1000)
        {
            printf("no DTACK for %03x\n", addr);
            exit(1);
        }
    }
    for (int i = 0; i < 4; i++)
        Tick();
    if (!write)
        data = top.Dout;
    top.CSn = top.UDSn = top.LDSn = 1;
    top.RWn = 1;
    for (int i = rand() % 12 + 4; i; i--)
        Tick();
    return ticks / 8.0;
}

int main(int argc, char **argv)
{
    FILE *f = fopen(argv[1], "rb");
    sRom.resize(0x80000);
    if (!f || fread(sRom.data(), 1, sRom.size(), f) != sRom.size())
        return printf("no road ROM\n"), 1;
    fclose(f);
    f = fopen(argv[2], "rb");
    if (!f)
        return printf("no scenes\n"), 1;

    top.reset = 1;
    top.CSn = top.UDSn = top.LDSn = top.RWn = 1;
    for (int i = 0; i < 20; i++)
        Tick();
    top.reset = 0;

    char name[33] = {};
    static uint16_t ram[0x1000], want[H][W];
    int scenes = 0, exact = 0;
    double longest[2] = {};
    while (fread(name, 32, 1, f) == 1 && fread(ram, 2, 0x1000, f) == 0x1000 && fread(want, 2, W * H, f) == W * H)
    {
        if (argc > 3 && strcmp(argv[3], name))
            continue;
        srand(scenes);
        sRomDelay = scenes % 3 * 4;   // four reads in 64 clocks have to fit
        for (int i = 0; i < 0x1000; i++)
        {
            // Words, or the two bytes
            uint16_t d = ram[i];
            if (i & 1)
                longest[1] = std::max(longest[1], Access(i, true, 3, d));
            else
            {
                Access(i, true, 2, d = (ram[i] & 0xff00) | 0x5a);
                Access(i, true, 1, d = (ram[i] & 0x00ff) | 0xa500);
            }
        }
        while (!(top.v == 261 && top.h == 0))
            Tick();
        long wrong = 0;
        int shown = 0;
        // While it draws the CPU reads now and then, which must not change anything. Not very often, or it
        // happens that word 3 of a road is not read at all in the first part of a line, and the last
        // line's is used. The chip has the same slots, so it should do that too
        static uint16_t got[H][W];
        int addr = 0, wait = 0;
        bool busy = false;
        for (int lines = 0; lines < 262; )
        {
            const int h = top.h, v = top.v;
            if ((sTick & 7) == 4)
            {
                const int x = h - FIRST_PIXEL, y = v - FIRST_LINE;
                if (x >= 0 && x < W && y >= 0 && y < H)
                    got[y][x] = top.RTB & 0x400 ? 0xffff : 0xc00 | (top.RTB & 0x3ff);
            }
            if (!busy && wait-- <= 0)
            {
                addr = rand() & 0xfff;
                top.CSn = top.UDSn = top.LDSn = 0;
                top.A = addr;
                busy = true;
                wait = 0;
            }
            else if (busy && !top.DTACKn && ++wait == 6)
            {
                if (top.Dout != ram[addr] && sErrors++ < 10)
                    printf("%s: read %04x from %03x, should be %04x\n", name, top.Dout, addr, ram[addr]);
                top.CSn = top.UDSn = top.LDSn = 1;
                busy = false;
                wait = 200 + rand() % 200;
            }
            Tick();
            if (top.v != v)
                lines++;
        }
        top.CSn = top.UDSn = top.LDSn = 1;
        for (int i = 0; i < 16; i++)
            Tick();
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++)
                if (got[y][x] != want[y][x])
                {
                    wrong++;
                    if (shown++ < (argc > 3 ? 40 : 1))
                        printf("%-20s line %3d pixel %3d: %04x, should be %04x\n", name, y, x, got[y][x], want[y][x]);
                }
        if (wrong)
            printf("%-20s %ld pixels wrong\n", name, wrong);
        sErrors += wrong;
        exact += !wrong;
        scenes++;
        for (int i = 0; i < 200; i++)
        {
            uint16_t d;
            longest[0] = std::max(longest[0], Access(rand() & 0xfff, false, 3, d));
        }
    }
    printf("%d of %d scenes are the same as the model, %ld errors\n", exact, scenes, sErrors);
    printf("longest read %.1f pixels, write %.1f\n", longest[0], longest[1]);
    return sErrors != 0 || !scenes;
}
