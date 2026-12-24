#include "system.h"

#if HAS_SUB_CPU

#include "sub_cpu.h"

// Loops to wait for the sub CPU, about a quarter of a second. Interrupts might be disabled.
#define TIMEOUT (SHARED_RAM_SIZE > 0x4000 ? 240000 : 60000)     // a sweep of the RAM takes longer

SubBlock *sub_block = (SubBlock *)(SHARED_RAM + SUB_BLOCK_OFFSET);

static void delay(uint32_t count)
{
    while (count--) __asm__ volatile("nop");
}

static volatile uint16_t *params = (volatile uint16_t *)(SHARED_RAM + SHARED_RAM_SIZE - 4);
static volatile uint8_t *loop_param = (volatile uint8_t *)(SHARED_RAM + SHARED_RAM_SIZE - 6);

bool sub_start_loop(uint8_t mode)
{
    *CPUA_CTRL = CPUA_CTRL_DEFAULT & ~1;
    delay(2000);
    params[1] = SUB_BLOCK_OFFSET;   // the loops write here
    params[0] = 0x5342;
    *loop_param = 0x80 | mode;
    *CPUA_CTRL = CPUA_CTRL_DEFAULT;

    for( uint32_t i = 0; i < TIMEOUT; i++ )
    {
        if ((*loop_param & 0x80) == 0) return true;
    }
    return false;
}

bool sub_start_probe(uint8_t number)
{
    return sub_start_loop(0x40 | ((number << 1) & 0x30) | (number & 7));
}

bool sub_start(uint16_t offset)
{
    *CPUA_CTRL = CPUA_CTRL_DEFAULT & ~1;
    delay(2000);

    sub_block = (SubBlock *)(SHARED_RAM + offset);
    volatile uint16_t *ptr = (volatile uint16_t *)sub_block;
    for( int i = 0; i < sizeof(SubBlock) / 2; i++ ) ptr[i] = 0;
    params[1] = offset;
    params[0] = 0x5342;
    *loop_param = 0;

    *CPUA_CTRL = CPUA_CTRL_DEFAULT;

    for( uint32_t i = 0; i < TIMEOUT; i++ )
    {
        if (sub_block->heartbeat > 4) return true;
    }
    return false;
}

bool sub_command(SubCommand cmd, uint32_t addr, uint16_t *data)
{
    const uint16_t done = sub_block->done;

    sub_block->addr = addr;
    if (data) sub_block->data = *data;
    sub_block->cmd = cmd;

    for( uint32_t i = 0; i < TIMEOUT; i++ )
    {
        if (sub_block->done != done && sub_block->cmd == 0)
        {
            if (data) *data = sub_block->data;
            return true;
        }
    }
    return false;
}

#endif // HAS_SUB_CPU
