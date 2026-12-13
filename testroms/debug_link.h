#if !defined(DEBUG_LINK_H)
#define DEBUG_LINK_H 1

#include <stdint.h>
#include <stdbool.h>

// Debug link: a byte stream between the program and a host PC, through a PicoROM in the even byte
// socket of the CPU ROM. See debug_link.c

// Address of the registers in the PicoROM, the host passes this to pypicorom's start_comms.
// The CPU address is twice this.
#define DEBUG_LINK_DEVICE_ADDR 0x1fc00

// Sizes have to be a power of 2
#if !defined(DEBUG_LINK_IN_FIFO_SIZE)
#define DEBUG_LINK_IN_FIFO_SIZE 64
#endif

#if !defined(DEBUG_LINK_OUT_FIFO_SIZE)
#define DEBUG_LINK_OUT_FIFO_SIZE 256
#endif

#define DEBUG_LINK_EOF (-1)

// Moves data between the FIFOs and the host, returns true if the link is active. This never
// blocks. The main loop calls it, a page that does not return to the main loop needs to call it.
bool debug_link_update();

bool debug_link_check_active();
void debug_link_status(char *str, int len);

// Changes every time that the host connects, which also empties both FIFOs
uint16_t debug_link_session();

// Number of bytes that can be read without blocking. Call this before reading the start of a message
// to also accept a new session, see below.
int debug_link_available();

// These block, but only while the link is active.
//
// If it is not active then whatever was received before the host disconnected can still be read,
// and nothing can be written. They also return early if the host disconnects or reconnects
// part way through.
//
// The first read after the host has connected returns nothing, unless debug_link_available was
// called first. So a message that is read in parts can't have parts from two sessions.

// Returns DEBUG_LINK_EOF if the link is not active and there is nothing to read, or at the start of a
// new session
int debug_link_getc();

// Returns c, or DEBUG_LINK_EOF if it could not be written
int debug_link_putc(int c);

// Waits for len bytes, returns the number of bytes read
int debug_link_read(void *buffer, int len);

// Returns the number of bytes written. This only waits for there to be space in the FIFO, use
// debug_link_flush to wait for the data to be sent.
int debug_link_write(const void *data, int len);

// Reads a line and returns its length. The \n or \r\n at the end is removed and a zero is added.
// If the line does not fit in size then the rest of it is returned by the next call. Returns
// DEBUG_LINK_EOF if the host disconnects or reconnects before the end of the line.
int debug_link_readline(char *str, int size);

// Waits for the out FIFO to be empty, returns false if the link is not active
bool debug_link_flush();

#endif // DEBUG_LINK_H
