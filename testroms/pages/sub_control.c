#include "../system.h"

#if HAS_SUB_CPU

#include "../interrupts.h"
#include "../page.h"
#include "../util.h"
#include "../report.h"
#include "../sub_cpu.h"
#include "../printf/printf.h"

// Looks for ways that one CPU can control or interrupt the other. Each step does something for a
// number of frames and then shows what happened, the columns are:
//
//   HEART       how fast the sub CPU is running, in idle loops per frame
//   BOOT        times that the sub CPU was started
//   SUB, MAIN   interrupts by level, as level:count. Vblank is level 4 on both
//
// A * marks a step where there was an interrupt that is not normally there.

#define FRAMES 20

static volatile uint16_t main_counts[8];

// The others are in main.c, which counts them in vblank_count and dma_count
void level1_handler() { main_counts[1]++; }
void level2_handler() { main_counts[2]++; }
void level3_handler() { main_counts[3]++; }
void level5_handler() { main_counts[5]++; }
void level7_handler() { main_counts[7]++; }

static uint16_t sub_before[256];
static uint32_t vblank_before, dma_before, heart_before;
static uint16_t boots_before;

static void begin()
{
    wait_vblank();
    for( int i = 0; i < 8; i++ ) main_counts[i] = 0;
    for( int i = 0; i < 256; i++ ) sub_before[i] = sub_block->counts[i];
    boots_before = sub_block->boots;
    heart_before = sub_block->heartbeat;
    vblank_before = vblank_count;
    dma_before = dma_count;
}

static void end(const char *name)
{
    char sub[40], mainl[40];
    int sub_len = 0, main_len = 0;
    bool unusual = false;

    const uint32_t frames = vblank_count - vblank_before;
    const uint32_t heart = sub_block->heartbeat - heart_before;
    const uint16_t boots = sub_block->boots - boots_before;
    main_counts[4] = frames;
    main_counts[6] = dma_count - dma_before;

    sub[0] = mainl[0] = 0;
    for( int i = 0; i < 256; i++ )
    {
        const uint16_t count = sub_block->counts[i] - sub_before[i];
        if (count == 0) continue;
        if (i != 28) unusual = true;
        if (sub_len > 10) continue;
        if (i >= 24 && i < 32) sub_len += snprintf(sub + sub_len, 12, " %d:%u", i - 24, count);
        else sub_len += snprintf(sub + sub_len, 12, " V%d:%u", i, count);
    }
    for( int i = 1; i < 8; i++ )
    {
        if (main_counts[i] == 0) continue;
        if (i != 4 && i != 6) unusual = true;
        if (main_len > 12) continue;
        main_len += snprintf(mainl + main_len, 12, " %d:%u", i, main_counts[i]);
    }

    report("%-9s%c%5u %u%s |%s", name, unusual ? '*' : ' ', (unsigned)(heart / (frames ? frames : 1)), boots, sub, mainl);
}

static void wait_frames(int frames)
{
    while (frames--) wait_vblank();
}

static void set_ctrl(uint16_t value)
{
    *CPUA_CTRL = value;
}

// Read and write every word and byte of an area, apart from the sub CPU's block
static void sweep(uint32_t base, bool write)
{
    const uint32_t block = (uint32_t)sub_block - SHARED_RAM;

    for( uint32_t offset = 0; offset < SHARED_RAM_SIZE; offset += 2 )
    {
        if (offset >= block && offset < block + sizeof(SubBlock)) continue;

        volatile uint16_t *w = (volatile uint16_t *)(base + offset);
        volatile uint8_t *b = (volatile uint8_t *)w;
        const uint16_t value = *w;
        (void)b[0];
        (void)b[1];
        if (write)
        {
            *w = 0xffff;
            b[0] = 0;
            b[1] = 0x55;
            *w = value;
        }
    }
}

static void init()
{
    char name[12];

    report_begin("SUB CPU CONTROL TEST");
    if (!sub_start(SUB_BLOCK_OFFSET))
    {
        report("SUB CPU DID NOT START");
        return;
    }
    wait_frames(2);

    report("STEP      HEART BOOT SUB INTS | MAIN");

    begin(); wait_frames(FRAMES); end("IDLE");

    // Each bit of the control register, inverted the whole time and then toggling
    for( int bit = 1; bit < 8; bit++ )
    {
        const uint16_t inverted = CPUA_CTRL_DEFAULT ^ (1 << bit);
        begin();
        set_ctrl(inverted);
        wait_frames(FRAMES);
        for( int i = 0; i < 200; i++ )
        {
            set_ctrl(CPUA_CTRL_DEFAULT);
            set_ctrl(inverted);
        }
        set_ctrl(CPUA_CTRL_DEFAULT);
        wait_vblank();
        snprintf(name, sizeof(name), "CTRL BIT%d", bit);
        end(name);
    }

    // The upper byte of the register. A 68000 puts the same value on both halves of the bus, so if
    // the upper byte is written to the lower half then the sub CPU restarts
    begin();
    for( int i = 0; i < 256; i++ ) *(volatile uint8_t *)CPUA_CTRL = i;
    set_ctrl(CPUA_CTRL_DEFAULT);
    wait_frames(FRAMES);
    end("CTRL HIGH");

    // Only the reset bit, then not even that
    begin(); set_ctrl(0x01); wait_frames(FRAMES); end("CTRL 01");
    set_ctrl(CPUA_CTRL_DEFAULT);
    begin(); set_ctrl(0x1e); wait_frames(FRAMES); end("CTRL 1E");
    set_ctrl(CPUA_CTRL_DEFAULT); wait_frames(4);

    // A mailbox in the shared RAM would raise an interrupt for a read or a write somewhere
    begin(); sweep(SHARED_RAM, false); wait_vblank(); end("SHARED RD");
    begin(); sweep(SHARED_RAM, true); wait_vblank(); end("SHARED WR");
#if GAME_SCI
    begin(); sweep(0x10c000, true); wait_vblank(); end("MIRROR WR");
#endif
    begin(); sub_command(SUB_SWEEP, 0, NULL); wait_vblank(); end("SUB SWEEP");

    // Again with the block somewhere else, to cover the part that was left out
    sub_start(0x1000);
    wait_frames(2);
    begin(); sweep(SHARED_RAM, true); wait_vblank(); end("MOVED WR");
    begin(); sub_command(SUB_SWEEP, 0, NULL); wait_vblank(); end("MOVED SWP");
    sub_start(SUB_BLOCK_OFFSET);
    wait_frames(2);

    // The reset instruction drives the CPU's reset pin
    begin(); sub_command(SUB_RESET, 0, NULL); wait_frames(FRAMES); end("SUB RESET");

    begin(); __asm__ volatile("reset"); wait_frames(FRAMES); end("MAIN RST");

    // See if it was left in reset
    begin(); set_ctrl(CPUA_CTRL_DEFAULT); wait_frames(FRAMES); end("AFTER RST");

    // The addresses after the control register. It restarts if they are the same register
    begin();
    for( uint32_t addr = (uint32_t)CPUA_CTRL + 2; addr < (uint32_t)CPUA_CTRL + 0x20; addr += 2 )
    {
        *(volatile uint16_t *)addr = 0x0000;
        *(volatile uint16_t *)addr = 0x00ff;
    }
    set_ctrl(CPUA_CTRL_DEFAULT);
    wait_frames(FRAMES);
    end("CTRL+2-1E");

    report("END");
}

static void update()
{
    report_update();
}

PAGE_REGISTER(sub_control, init, update, NULL);

#endif // HAS_SUB_CPU
