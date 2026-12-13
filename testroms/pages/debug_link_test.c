#include "../system.h"

#include "../page.h"
#include "../util.h"
#include "../tilemap.h"
#include "../debug_link.h"
#include "../printf/printf.h"

// Test of the debug link, util/debug_link_test.py is the host side.
// Build with START_PAGE=debug_link to start on this page.
//
// The host sends a command and a decimal number on a line:
//   ping N     replies with "pong N"
//   echo N     reads and writes N bytes
//   getc N     the same with getc and putc
//   source N   sends N bytes, counting up from 0
//   sink N     reads N bytes and replies with their sum
//   line N     replies to the next line with its length and text, N is the size of the buffer
//   stall N    does not update the link for N frames
//   inactive   replies with what the functions returned while the link was not active
//   info       replies with the FIFO sizes

static uint16_t session;
static uint32_t command_count;
static bool inactive_tested;
static uint32_t inactive_start;
static char inactive_result[80];
static char command[64];
static uint8_t buffer[64];

static void init()
{
    reset_screen();

    session = debug_link_session();
    command_count = 0;
    inactive_tested = false;
    inactive_start = vblank_count;
    inactive_result[0] = 0;

    on_layer(FG0);
    pen_color(0);
    print_at(4, 5, "DEBUG LINK TEST");
}

static void reply(const char *str)
{
    debug_link_write(str, strnlen(str, 256));
}

// None of these should wait
static void test_inactive()
{
    char line[8];

    while (debug_link_getc() != DEBUG_LINK_EOF) {}

    const uint32_t start = vblank_count;
    const int c = debug_link_getc();
    const int p = debug_link_putc('x');
    const int r = debug_link_read(buffer, sizeof(buffer));
    const int w = debug_link_write(buffer, sizeof(buffer));
    const int l = debug_link_readline(line, sizeof(line));
    const int f = debug_link_flush();
    const uint32_t frames = vblank_count - start;

    snprintf(inactive_result, sizeof(inactive_result), "getc %d putc %d read %d write %d readline %d flush %d %s\n",
             c, p, r, w, l, f, frames <= 1 ? "ok" : "slow");
}

static bool is_command(const char *name, int *value)
{
    const char *s = command;
    while (*name)
    {
        if (*s++ != *name++) return false;
    }
    if (*s != 0 && *s != ' ') return false;

    *value = 0;
    while (*s == ' ') s++;
    while (*s >= '0' && *s <= '9')
    {
        *value = (*value * 10) + (*s++ - '0');
    }
    return true;
}

static void run_command()
{
    char str[100];
    int n;

    if (is_command("ping", &n))
    {
        snprintf(str, sizeof(str), "pong %d\n", n);
        reply(str);
    }
    else if (is_command("echo", &n))
    {
        while (n > 0)
        {
            const int len = n < 16 ? n : 16;
            if (debug_link_read(buffer, len) != len) return;
            if (debug_link_write(buffer, len) != len) return;
            n -= len;
        }
    }
    else if (is_command("getc", &n))
    {
        while (n > 0)
        {
            const int c = debug_link_getc();
            if (c == DEBUG_LINK_EOF || debug_link_putc(c) != c) return;
            n--;
        }
    }
    else if (is_command("source", &n))
    {
        for( int i = 0; i < n; i++ )
        {
            if (debug_link_putc(i & 0xff) == DEBUG_LINK_EOF) return;
        }
    }
    else if (is_command("sink", &n))
    {
        uint32_t sum = 0;
        while (n > 0)
        {
            const int len = n < sizeof(buffer) ? n : sizeof(buffer);
            if (debug_link_read(buffer, len) != len) return;
            for( int i = 0; i < len; i++ ) sum += buffer[i];
            n -= len;
        }
        snprintf(str, sizeof(str), "sum %u\n", (unsigned)sum);
        reply(str);
    }
    else if (is_command("line", &n))
    {
        char line[64];
        const int len = debug_link_readline(line, n < sizeof(line) ? n : sizeof(line));
        if (len == DEBUG_LINK_EOF) return;
        snprintf(str, sizeof(str), "%d:%s\n", len, line);
        reply(str);
    }
    else if (is_command("stall", &n))
    {
        while (n-- > 0) wait_vblank();
    }
    else if (is_command("inactive", &n))
    {
        reply(inactive_result);
    }
    else if (is_command("info", &n))
    {
        snprintf(str, sizeof(str), "in %d out %d\n", DEBUG_LINK_IN_FIFO_SIZE, DEBUG_LINK_OUT_FIFO_SIZE);
        reply(str);
    }
    else
    {
        snprintf(str, sizeof(str), "unknown command: %s\n", command);
        reply(str);
    }
}

static void update()
{
    if (session != debug_link_session())
    {
        session = debug_link_session();
        inactive_tested = false;
    }

    // Only after it has been down for a while, so that the host does not connect during the test
    if (debug_link_check_active())
    {
        inactive_start = vblank_count;
    }
    else if (!inactive_tested && vblank_count - inactive_start > 60)
    {
        test_inactive();
        inactive_tested = true;
    }

    if (debug_link_check_active() && debug_link_available() > 0)
    {
        if (debug_link_readline(command, sizeof(command)) != DEBUG_LINK_EOF)
        {
            command_count++;
            run_command();
        }
        return; // keep up with the host, update the screen when it is idle
    }

    char status[40];
    debug_link_status(status, sizeof(status));
    on_layer(FG0);
    pen_color(0);
    print_at(4, 7, "%s", status);
    print_at(4, 9, "SESSIONS %04X", session);
    print_at(4, 10, "COMMANDS %08X", command_count);
}

PAGE_REGISTER(debug_link, init, update, NULL);
