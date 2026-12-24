#if !defined(SUB_CPU_H)
#define SUB_CPU_H 1

#include <stdint.h>
#include <stdbool.h>

// Runs commands on the sub CPU, see sub_main.s

// CPUA_CTRL_DEFAULT is what the game normally has in the CPU control register. Bit 0 releases the sub
// CPU from reset
#if GAME_DBLAXLE
#define SHARED_RAM 0x210000
#define SUB_SHARED_RAM 0x110000
#define SHARED_RAM_SIZE 0x10000
#define CPUA_CTRL_DEFAULT 0x03
#else
#define SHARED_RAM 0x108000
#define SUB_SHARED_RAM 0x208000
#define SHARED_RAM_SIZE 0x4000
#define CPUA_CTRL_DEFAULT 0x1f
#endif

// Block of shared RAM used by the sub CPU, it does not write anywhere else on its own
typedef volatile struct
{
    uint16_t cmd;
    uint16_t done;
    uint16_t boots;         // times that the sub CPU has started
    uint16_t data;
    uint32_t addr;
    uint32_t heartbeat;     // counts up when it is idle
    uint16_t counts[256];   // exceptions by vector, interrupts are 24 + level
    uint8_t stack[0x300 - 0x210];
} SubBlock;
_Static_assert(sizeof(SubBlock) == 0x300, "SubBlock size mismatch");

#define SUB_BLOCK_OFFSET 0x2000

typedef enum
{
    SUB_READ = 1,
    SUB_WRITE = 2,
    SUB_SWEEP = 3,
    SUB_RESET = 4,
} SubCommand;

extern SubBlock *sub_block;

// Restart the sub CPU with its block at offset in shared RAM. Returns false if it does not start
bool sub_start(uint16_t offset);

// Returns false if it did not finish, the sub CPU then has to be restarted
bool sub_command(SubCommand cmd, uint32_t addr, uint16_t *data);

// Restart the sub CPU and let it repeat one kind of access to the end of shared RAM until the next
// sub_start, see shared_access.inc for the modes. It can't run commands then.
bool sub_start_loop(uint8_t mode);

// The same for the accesses of the bus_probe page, by their number in sub_main.s. 0 waits for interrupts.
bool sub_start_probe(uint8_t number);

#endif // SUB_CPU_H
