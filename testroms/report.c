#include <stdarg.h>
#include <stdint.h>

#include "printf/printf.h"

#include "debug_link.h"
#include "report.h"
#include "tilemap.h"
#include "util.h"

#define LINE_COUNT 27
#define LINE_SIZE 40

static char lines[LINE_COUNT][LINE_SIZE];
static int line_count;
static uint16_t session;

static void send(const char *str)
{
    debug_link_write(str, strnlen(str, LINE_SIZE));
    debug_link_write("\n", 1);
    debug_link_flush();
}

void report_begin(const char *title)
{
    reset_screen();
    line_count = 0;
    debug_link_update();
    session = debug_link_session();
    report("%s", title);
}

void report(const char *fmt, ...)
{
    char line[LINE_SIZE];
    va_list args;

    va_start(args, fmt);
    vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);

    if (line_count < LINE_COUNT)
    {
        memcpy(lines[line_count], line, LINE_SIZE);
        on_layer(FG0);
        pen_color(0);
        print_at(3, 2 + line_count, "%s", line);
        line_count++;
    }
    send(line);
}

void report_update()
{
    if (debug_link_update() && session != debug_link_session())
    {
        session = debug_link_session();
        for( int i = 0; i < line_count; i++ ) send(lines[i]);
        send("END");
    }
}
