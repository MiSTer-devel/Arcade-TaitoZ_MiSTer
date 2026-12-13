// Debug link, see debug_link.h for the interface.
//
// The host opens a comms session on the PicoROM (pypicorom start_comms), which then keeps a 1KB
// block of registers in its ROM image (PicoROM firmware comms.cpp, 2.0 and later):
//   000 magic "PICO"; 004 active, 008 pending, 00C in_seq, 010 out_seq
//   200 in_byte: the next byte from the host. Reading it takes the byte, the PicoROM then puts up
//       the next one and increments in_seq, or clears pending if there are no more.
//   300 out_area: byte b is sent by reading 300 + b. The PicoROM increments out_seq when it has
//       space for another one.
// The PicoROM only has the even bytes so this is a 2KB block for the CPU. The CPU only reads it.

#include <stddef.h>

#include "printf/printf.h"
#include "debug_link.h"

typedef struct
{
    uint8_t v;
    uint8_t odd;
} rom_u8;

typedef struct
{
    uint8_t v;      // least significant byte, the others are not used
    uint8_t unused[7];
} rom_u32;

typedef volatile struct DebugLinkRegisters
{
    rom_u8 magic[4];            // 000

    rom_u32 active;             // 008
    rom_u32 pending;            // 010
    rom_u32 in_seq;             // 018
    rom_u32 out_seq;            // 020
    rom_u32 tick_count;         // 028
    rom_u32 debug[2];           // 030
    rom_u8 reserved0[0x100 - (8 * 4)];

    rom_u32 tick_reset;         // 200
    rom_u8 reserved1[0x100 - (1 * 4)];

    rom_u32 in_byte;            // 400
    rom_u8 reserved2[0x100 - (1 * 4)];

    rom_u8 out_area[0x100];     // 600
} DebugLinkRegisters;

_Static_assert(sizeof(DebugLinkRegisters) == 0x800, "DebugLinkRegisters size mismatch");
_Static_assert(offsetof(DebugLinkRegisters, out_seq) == 0x20, "DebugLinkRegisters layout");
_Static_assert(offsetof(DebugLinkRegisters, in_byte) == 0x400, "DebugLinkRegisters layout");
_Static_assert(offsetof(DebugLinkRegisters, out_area) == 0x600, "DebugLinkRegisters layout");

static DebugLinkRegisters *const regs = (DebugLinkRegisters *)(DEBUG_LINK_DEVICE_ADDR << 1);

// The PicoROM needs a few microseconds to acknowledge a byte or put up the next one. This is the
// number of times that debug_link_update will check before it gives up until the next call.
#define UPDATE_POLLS 16

#define IS_FIFO_SIZE(x) ((x) > 0 && (x) <= 0x8000 && ((x) & ((x) - 1)) == 0)
_Static_assert(IS_FIFO_SIZE(DEBUG_LINK_IN_FIFO_SIZE), "DEBUG_LINK_IN_FIFO_SIZE is not a power of 2");
_Static_assert(IS_FIFO_SIZE(DEBUG_LINK_OUT_FIFO_SIZE), "DEBUG_LINK_OUT_FIFO_SIZE is not a power of 2");

// The counts are not wrapped to the size of the FIFO, so the difference is the number of bytes
static uint8_t in_fifo[DEBUG_LINK_IN_FIFO_SIZE];
static uint16_t in_head;
static uint16_t in_tail;

static uint8_t out_fifo[DEBUG_LINK_OUT_FIFO_SIZE];
static uint16_t out_head;
static uint16_t out_tail;

static bool magic_valid = false;
static bool link_active = false;
static uint16_t session_count = 0;
static uint16_t read_session = 0;    // the session that the program is reading from

static uint8_t in_seq;          // bytes taken from the PicoROM
static uint8_t out_seq;         // bytes given to the PicoROM
static bool out_unacked;        // it has not acknowledged the last one

static uint16_t in_count()
{
    return in_head - in_tail;
}

static uint16_t out_count()
{
    return out_head - out_tail;
}

bool debug_link_check_active()
{
    if (regs->active.v != 1) return false;

    if (!magic_valid)
    {
        magic_valid = regs->magic[0].v == 'P' && regs->magic[1].v == 'I' &&
                      regs->magic[2].v == 'C' && regs->magic[3].v == 'O';
    }

    return magic_valid;
}

// The PicoROM only puts up the next byte after the last one has been taken, so this is 0 or 1
// unless the host has started a new session.
static uint8_t in_waiting()
{
    return regs->in_seq.v - in_seq;
}

static bool out_ready()
{
    if (out_unacked && regs->out_seq.v == out_seq)
    {
        out_unacked = false;
    }
    return !out_unacked;
}

// Sessions do not have an ID. If the host reconnects without active being seen to go low then it is
// the PicoROM's counts starting again from 0 that shows it. They are only 8 bits, so this is missed
// if our counts happen to match, such as when a multiple of 256 bytes has been sent.
//
// The PicoROM can change a count while the CPU is reading it, which then gets a mix of the old and
// new value. So it is only a new session if the counts are still wrong when they are read again.
static bool counts_valid()
{
    for( int i = 0; i < 4; i++ )
    {
        const uint8_t unacked = out_seq - regs->out_seq.v;
        if (unacked <= (out_unacked ? 1 : 0) && in_waiting() <= 1) return true;
    }
    return false;
}

static bool update_session()
{
    if (debug_link_check_active())
    {
        if (link_active && counts_valid()) return true;

        // The PicoROM clears active before it resets the counts and sets it when it is ready, so
        // it has to be checked again after seeing the counts change.
        if (debug_link_check_active())
        {
            link_active = true;
            in_seq = 0;
            out_seq = 0;
            out_unacked = false;
            in_tail = in_head;
            out_tail = out_head;
            session_count++;
            return true;
        }
    }

    link_active = false;
    return false;
}

bool debug_link_update()
{
    if (!update_session()) return false;

    int polls = 0;
    while (polls < UPDATE_POLLS)
    {
        bool progress = false;
        bool wait = false;

        if (in_count() < DEBUG_LINK_IN_FIFO_SIZE)
        {
            const uint8_t waiting = in_waiting();
            if (waiting > 1) break; // new session

            if (waiting == 1)
            {
                in_fifo[in_head % DEBUG_LINK_IN_FIFO_SIZE] = regs->in_byte.v;
                in_head++;
                in_seq++;
                progress = true;
            }
            else if (regs->pending.v)
            {
                wait = true;
            }
        }

        if (out_count() > 0)
        {
            if (out_ready())
            {
                (void)regs->out_area[out_fifo[out_tail % DEBUG_LINK_OUT_FIFO_SIZE]].v;
                out_tail++;
                out_seq++;
                out_unacked = true;
                progress = true;
            }
            else
            {
                wait = true;
            }
        }

        if (progress)
        {
            polls = 0;
        }
        else if (wait)
        {
            polls++;
        }
        else
        {
            break;
        }
    }

    return true;
}

uint16_t debug_link_session()
{
    return session_count;
}

int debug_link_available()
{
    debug_link_update();
    read_session = session_count;
    return in_count();
}

void debug_link_status(char *str, int len)
{
    snprintf(str, len, "ACT: %01X IN: %02X/%02X OUT: %02X/%02X  ", regs->active.v,
             regs->in_seq.v, in_seq, regs->out_seq.v, out_seq);
}

int debug_link_read(void *buffer, int len)
{
    uint8_t *buffer8 = (uint8_t *)buffer;
    int count = 0;

    while (count < len)
    {
        const bool active = debug_link_update();

        if (read_session != session_count)
        {
            read_session = session_count;
            break;
        }

        if (in_count() == 0 && !active) break;

        while (count < len && in_count() > 0)
        {
            buffer8[count] = in_fifo[in_tail % DEBUG_LINK_IN_FIFO_SIZE];
            in_tail++;
            count++;
        }
    }

    return count;
}

int debug_link_write(const void *data, int len)
{
    const uint8_t *data8 = (const uint8_t *)data;
    int count = 0;

    if (!debug_link_update()) return 0;
    const uint16_t session = session_count;

    while (count < len)
    {
        if (out_count() < DEBUG_LINK_OUT_FIFO_SIZE)
        {
            out_fifo[out_head % DEBUG_LINK_OUT_FIFO_SIZE] = data8[count];
            out_head++;
            count++;
            continue;
        }

        if (!debug_link_update() || session != session_count) break;
    }

    return count;
}

int debug_link_getc()
{
    uint8_t c;
    return debug_link_read(&c, 1) == 1 ? c : DEBUG_LINK_EOF;
}

int debug_link_putc(int c)
{
    const uint8_t c8 = c;
    return debug_link_write(&c8, 1) == 1 ? c8 : DEBUG_LINK_EOF;
}

int debug_link_readline(char *str, int size)
{
    int len = 0;

    if (size < 1) return DEBUG_LINK_EOF;

    while (len < size - 1)
    {
        const int c = debug_link_getc();

        if (c == DEBUG_LINK_EOF)
        {
            str[0] = 0;
            return DEBUG_LINK_EOF;
        }

        if (c == '\n')
        {
            if (len > 0 && str[len - 1] == '\r') len--;
            break;
        }

        str[len] = c;
        len++;
    }

    str[len] = 0;
    return len;
}

bool debug_link_flush()
{
    if (!debug_link_update()) return false;
    const uint16_t session = session_count;

    while (out_count() > 0 || !out_ready())
    {
        if (!debug_link_update() || session != session_count) return false;
    }

    return true;
}
