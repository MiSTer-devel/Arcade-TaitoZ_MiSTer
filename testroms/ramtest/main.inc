| RAM test, main CPU. main_sci.s and main_chasehq.s include this.
|
| Tests all of the RAM that the main CPU and the sub CPU can reach. The sound CPU
| is held in reset and its ROM is not used. This does not need any working
| RAM: there is no stack and no variables, everything is kept in registers.
|
| The palette and the tilemap RAM are needed to show text, so they are tested
| first. If either of them fails then the text might be unreadable, so after
| each pass the results are also shown by flashing the whole screen:
|
|   white         start
|   8 flashes     one for each area in the order of the list, green is good and
|                 red is bad
|   blue          if the tilemap RAM failed, followed by 16 flashes for data
|                 bits D15 to D0, red is a bad bit
|   magenta       the same for the palette RAM
|
| That only depends on the palette RAM working well enough to tell the colors
| apart. The text is also sent to the PicoROM console if one is connected.
|
| Register use between tests:
|   a4   failed areas (first area is bit 31) : pass number, 0 until text is up
|   usp  palette failed bits : tilemap failed bits

.ifdef GAME_CHASEHQ
| From MAME and rtl/game_board_config.sv, this has not been checked on a board
    .equ IOC_DATA,      0x400001    | TC0040IOC
    .equ IOC_PORT,      0x400003    | write selects the register, read is the watchdog
    .equ CPUA_CTRL,     0x800000
    .equ CTRL_SUB_RESET, 0x0000
    .equ CTRL_SUB_RUN,  0x0001
    .equ SYT_ADDR,      0x820001
    .equ SYT_DATA,      0x820003
    .equ PALETTE,       0xa00000    | TC0110PCR: address, data
    .equ SCN,           0xc00000
    .equ SPRITE,        0xd00000
    .equ SPRITE_END,    0xd00800
    .equ SUB_LOCAL,     0x100000    | as seen by the sub CPU
    .equ SUB_ROAD,      0x800000
    .equ DELAY_10MS,    3500        | 12MHz
.else
    .equ IOC_WATCHDOG,  0x200000
    .equ IOC_IN1,       0x200007
    .equ IOC_COIN,      0x200009
    .equ CPUA_CTRL,     0x400000
    .equ CTRL_SUB_RESET, 0x001e
    .equ CTRL_SUB_RUN,  0x001f
    .equ SYT_ADDR,      0x420001
    .equ SYT_DATA,      0x420003
    .equ PALETTE,       0x800000
    .equ SCN,           0xa00000
    .equ SPRITE,        0xc00000
    .equ SPRITE_END,    0xc04000
    .equ SPRITE_FRAME,  0xc08000
    .equ SUB_LOCAL,     0x200000
    .equ SUB_ROAD,      0xa00000
    .equ DELAY_10MS,    4700        | 16MHz
.endif
    .equ SCN_FG,        SCN + 0x4000
    .equ SCN_GFX,       SCN + 0x6000
    .equ SCN_CTRL,      SCN + 0x20000

    .equ DEBUG_LINK,    0x03f800    | PicoROM registers, see ../debug_link.c
    .equ DEBUG_LINK_OUT_SEQ, DEBUG_LINK + 0x20
    .equ DEBUG_LINK_OUT, DEBUG_LINK + 0x600

| Text colors, these are away from anything the garbage in other RAM is likely
| to use. Only pen 3 is used by the font.
    .equ WHITE,         0x3000
    .equ GREEN,         0x3100
    .equ RED,           0x3200
    .equ YELLOW,        0x3300

    .equ RGB_WHITE,     0x7fff
    .equ RGB_GREEN,     0x03e0
    .equ RGB_RED,       0x001f
    .equ RGB_YELLOW,    0x03ff
    .equ RGB_BLUE,      0x7c00
    .equ RGB_MAGENTA,   0x7c1f

    .equ AREA_PALETTE,  0
    .equ AREA_SCN,      1
    .equ AREA_MAIN,     2
    .equ AREA_SHARED,   3
    .equ AREA_SPRITE,   4
    .equ AREA_SUB,      5
    .equ AREA_ROAD,     6
    .equ AREA_SHARED_SUB, 7
    .equ AREA_COUNT,    8
    .equ AREA_NAME_LEN, 12

    .equ LIST_ROW,      6

.ifdef GAME_CHASEHQ
    .macro KICK
    tst.b   IOC_PORT
    .endm

| Fill the palette with d0, uses d1
    .macro FILL_PALETTE
    move.w  #0x0fff, %d1
.Lfill\@:
    move.w  %d1, PALETTE
    move.w  %d0, PALETTE + 2
    KICK
    dbra    %d1, .Lfill\@
    .endm

    .macro SET_COLOR index, rgb
    move.w  #\index, PALETTE
    move.w  #\rgb, PALETTE + 2
    .endm
.else
    .macro KICK
    move.w  %d0, IOC_WATCHDOG
    .endm

| Fill the palette with d0, uses d1 and a0
    .macro FILL_PALETTE
    lea     PALETTE, %a0
    move.w  #0x0fff, %d1
.Lfill\@:
    move.w  %d0, (%a0)+
    KICK
    dbra    %d1, .Lfill\@
    .endm

    .macro SET_COLOR index, rgb
    move.w  #\rgb, PALETTE + (\index) * 2
    .endm
.endif

    .section .vectors, "ax"
    .long 0x00104000
    .long start
    .rept 62
    .long exception
    .endr

    .text
    .include "ramtest/ramtest.inc"
    .include "ramtest/report.inc"

| Print a string, position is in characters
    .macro PRINT row, col, color, text
    lea     SCN_FG + ((\row * 64) + \col) * 2, %a0
    move.w  #\color, %d4
    lea     .Ltext\@(%pc), %a1
    CALL    puts_nl, %a2
    bra.s   .Lend\@
.Ltext\@:
    .asciz  "\text"
    .balign 2
.Lend\@:
    .endm

    .macro SAY text
    lea     .Ltext\@(%pc), %a1
    CALL    say_line, %a2
    bra.s   .Lend\@
.Ltext\@:
    .asciz  "\text"
    .balign 2
.Lend\@:
    .endm

| Point at the area that is being tested. If the board locks up then this shows
| where it happened.
    .macro MARK area
    move.w  #WHITE + '>', SCN_FG + (LIST_ROW + \area) * 128
    .endm
    .macro UNMARK area
    move.w  #WHITE + ' ', SCN_FG + (LIST_ROW + \area) * 128
    .endm

    .macro TEST area, start, end, bytes
    MARK    \area
    lea     \start, %a1
    lea     \end, %a2
    moveq   #\bytes, %d4
    CALL    ramtest, %a6
    moveq   #\area, %d0
    CALL    result, %a6
    UNMARK  \area
    .endm

    .macro CLEAR start, end
    lea     \start, %a0
    lea     \end, %a1
    moveq   #0, %d0
.Lclear\@:
    move.w  %d0, (%a0)+
    KICK
    cmpa.l  %a1, %a0
    bne.s   .Lclear\@
    .endm

|-----------------------------------------------------------------------------
    .globl  start
start:
    move.w  #0x2700, %sr
    KICK
    suba.l  %a4, %a4
    move.w  #CTRL_SUB_RESET, CPUA_CTRL  | hold the sub CPU in reset
.ifdef GAME_CHASEHQ
    move.b  #4, IOC_PORT
    move.b  #0, IOC_DATA
.else
    move.b  #0, IOC_COIN
.endif
    move.b  #4, SYT_ADDR        | hold the sound CPU in reset
    move.b  #1, SYT_DATA

.ifdef GAME_CHASEHQ
| The board hangs if a chip does not respond, the last line on the console shows where
    SAY     "CHASE HQ RAM TEST, TILEMAP CONTROL"
.endif
    lea     SCN_CTRL, %a0       | fg only, column 0 row 1 is 8 pixels in from
    move.w  #24, (%a0)+         | the corner of the screen
    move.w  #24, (%a0)+
    move.w  #24, (%a0)+
    move.w  #8, (%a0)+
    move.w  #8, (%a0)+
    move.w  #8, (%a0)+
    move.w  #3, (%a0)+
    move.w  #0, (%a0)+

.ifdef GAME_CHASEHQ
    SAY     "PALETTE"
    CALL    palettetest, %a6
.else
    lea     PALETTE, %a1
    lea     PALETTE + 0x2000, %a2
    moveq   #0, %d4
    CALL    ramtest, %a6
.endif
    move.w  %a3, %d2
    swap    %d2
    move.w  %d6, %d2
    movea.l %d2, %a5            | palette first : count
    move.w  %d7, %d2
    swap    %d2                 | palette bits : -

    move.w  #RGB_BLUE, %d0      | blue screen during the tilemap test
    CALL    fill, %a6

.ifdef GAME_CHASEHQ
    SAY     "TILEMAP"
.endif
    lea     SCN, %a1
    lea     SCN + 0x10000, %a2
    moveq   #0, %d4
    CALL    ramtest, %a6

    move.w  %d7, %d2
    movea.l %d2, %a7
    move.l  %a7, %usp           | palette bits : tilemap bits

|-----------------------------------------------------------------------------
| Set up the screen
    CLEAR   SCN, SCN + 0x10000

    lea     font(%pc), %a0
    lea     SCN_GFX + 0x20 * 16, %a1
    move.w  #96 * 8 - 1, %d0
0:  move.w  (%a0)+, (%a1)+
    dbra    %d0, 0b

    CALL    text_palette, %a6

.ifdef GAME_CHASEHQ
    PRINT   1,  1, WHITE, "CHASE HQ RAM TEST"
.else
    PRINT   1,  1, WHITE, "SCI RAM TEST"
.endif
    PRINT   4,  1, WHITE, "AREA        STATUS BITS FIRST  ERRORS"
    PRINT  15,  1, WHITE, "BITS    FAILED DATA BITS"
    PRINT  16,  1, WHITE, "        D15-D8 ARE EVEN ADDRESSES"
    PRINT  17,  1, WHITE, "        D7-D0  ARE ODD ADDRESSES"
    PRINT  18,  1, WHITE, "FIRST   ADDRESS OF THE FIRST ERROR"
    PRINT  19,  1, WHITE, "WASBAD  FAILED IN AN EARLIER PASS"
    PRINT  20,  1, WHITE, "SILENT  SUB CPU DID NOT REPORT"
    PRINT  21,  1, WHITE, "NOREAD  CPU CAN NOT READ THIS RAM"
    PRINT  23,  1, WHITE, "PALETTE AND TILEMAP ARE ONLY TESTED"
    PRINT  24,  1, WHITE, "ONCE, PRESS START TO TEST AGAIN"

    movea.w #1, %a4             | pass 1, nothing failed

    moveq   #AREA_SCN, %d0
    CALL    result, %a6

    move.l  %a5, %d6            | count in the low word
    move.w  #PALETTE >> 16, %d0
    swap    %d0
    move.l  %d6, %d1
    swap    %d1
    move.w  %d1, %d0
    movea.l %d0, %a3
    move.l  %usp, %a7
    move.l  %a7, %d7
    swap    %d7
    moveq   #AREA_PALETTE, %d0
    CALL    result, %a6

|-----------------------------------------------------------------------------
pass:
    PRINT   1, 28, WHITE, "PASS "
    move.l  %a4, %d2
    swap    %d2
    moveq   #3, %d3
    CALL    puthex, %a2

.ifdef GAME_CHASEHQ
    | Only the first 16K of 100000-107fff and of 108000-10ffff. It is not known if the rest is
    | RAM of its own or a mirror, as on S.C.I.
.else
    | MAME has RAM all the way from 100000 to 10ffff, but the board only appears
    | to have 16K of main RAM and 16K of shared RAM. The game never uses
    | 104000-107fff or 10c000-10ffff, they are mirrors. Testing across
    | a mirror would report good RAM as bad.
.endif
    TEST    AREA_MAIN,     0x100000, 0x104000, 1
    TEST    AREA_SHARED,   0x108000, 0x10c000, 1
    TEST    AREA_SPRITE,   SPRITE, SPRITE_END, 0
    CLEAR   SPRITE, SPRITE_END
.ifndef GAME_CHASEHQ
    move.w  #0, SPRITE_FRAME
.endif

    | The sub CPU tests its own RAM, the road RAM and its side of the shared RAM
    MARK    AREA_SUB
    MARK    AREA_ROAD
    MARK    AREA_SHARED_SUB
    CLEAR   0x108000, 0x10c000
    move.w  #CTRL_SUB_RUN, CPUA_CTRL

|-----------------------------------------------------------------------------
| Look for a good copy of the sub CPU's report. d4 limits how long this takes
    move.l  #70000, %d4
    lea     majority(%pc), %a2
find_report:
    lea     0x108000, %a1
find_copy:
    moveq   #0, %d5             | even bytes, then odd bytes
find_lane:
    movea.l %a1, %a0
    CALL    report_word, %a7
    cmp.w   #REPORT_MAGIC, %d0
    bne.s   find_next
    move.w  %d0, %d3
    moveq   #REPORT_WORDS - 2, %d6
0:  CALL    report_word, %a7
    add.w   %d0, %d3
    dbra    %d6, 0b
    tst.w   %d3
    beq.s   found_report
find_next:
    subq.l  #1, %d4
    beq     no_report
    bchg    #0, %d5
    beq.s   find_lane
    lea     REPORT_SIZE(%a1), %a1
    cmpa.l  #0x108000 + REPORT_COPIES * REPORT_SIZE, %a1
    bne.s   find_copy
    bra.s   find_report

found_report:
    movea.l %a1, %a5            | bit 0 selects the byte
    adda.w  %d5, %a5

    .macro SUB_RESULT index, area, high
    lea     majority(%pc), %a2
    move.l  %a5, %d0
    moveq   #1, %d5
    and.w   %d0, %d5
    bclr    #0, %d0
    movea.l %d0, %a0
    lea     32 * (1 + \index * 3)(%a0), %a0
    CALL    report_word, %a7
    move.w  %d0, %d7
    CALL    report_word, %a7
    move.w  %d0, %d6
    CALL    report_word, %a7
    moveq   #0, %d1
    move.w  %d0, %d1
    add.l   #\high, %d1
    movea.l %d1, %a3
    moveq   #\area, %d0
    CALL    result, %a6
    .endm

    SUB_RESULT 0, AREA_SUB,        SUB_LOCAL

    move.l  %a5, %d0            | is it possible to read the road RAM?
    moveq   #1, %d5
    and.w   %d0, %d5
    bclr    #0, %d0
    movea.l %d0, %a0
    lea     32 * 10(%a0), %a0
    lea     majority(%pc), %a2
    CALL    report_word, %a7
    tst.w   %d0
    bne.s   1f
    moveq   #AREA_ROAD, %d0
    CALL    no_read, %a6
    bra.s   2f
1:  SUB_RESULT 1, AREA_ROAD,       SUB_ROAD
2:
    SUB_RESULT 2, AREA_SHARED_SUB, SUB_LOCAL
    bra.s   sub_done

no_report:
    moveq   #AREA_SUB, %d0
    CALL    silent, %a6
    moveq   #AREA_ROAD, %d0
    CALL    silent, %a6
    moveq   #AREA_SHARED_SUB, %d0
    CALL    silent, %a6

sub_done:
    UNMARK  AREA_SUB
    UNMARK  AREA_ROAD
    UNMARK  AREA_SHARED_SUB
    move.w  #CTRL_SUB_RESET, CPUA_CTRL

|-----------------------------------------------------------------------------
.ifdef GAME_CHASEHQ
    move.b  #3, IOC_PORT
    btst    #3, IOC_DATA        | start button, active low
.else
    btst    #3, IOC_IN1         | start button, active low
.endif
    beq     start

    move.l  %a4, %d0
    and.l   #0xc0000000, %d0
    beq.s   next_pass

| The text might be unreadable, flash the results as well
    move.w  #RGB_WHITE, %d0
    CALL    marker, %a6
    move.l  %a4, %d2
    moveq   #AREA_COUNT - 1, %d3
    CALL    flash, %a5

    move.l  %usp, %a3
    move.l  %a3, %d2
    tst.w   %d2
    beq.s   1f
    swap    %d2                 | tilemap bits in the high word
    move.w  #RGB_BLUE, %d0
    CALL    marker, %a6
    moveq   #15, %d3
    CALL    flash, %a5
1:
    move.l  %a3, %d2            | palette bits in the high word
    move.l  %d2, %d0
    clr.w   %d0
    tst.l   %d0
    beq.s   1f
    move.w  #RGB_MAGENTA, %d0
    CALL    marker, %a6
    moveq   #15, %d3
    CALL    flash, %a5
1:
    CALL    text_palette, %a6
    move.w  #400, %d1
    CALL    delay, %a7

next_pass:
    move.l  %a4, %d0
    addq.w  #1, %d0
    bne.s   1f
    moveq   #1, %d1             | 0 means that there is no text
    move.w  %d1, %d0
1:  movea.l %d0, %a4
    bra     pass

|=============================================================================
| Any exception ends up here. Interrupts are never enabled.
exception:
    move.w  #0x2700, %sr
    move.l  %a4, %d0
    tst.w   %d0
    bne.s   1f
    move.w  #RGB_MAGENTA, %d0
    CALL    fill, %a6
1:  PRINT   28, 1, RED, "UNEXPECTED CPU EXCEPTION, STOPPED"
2:  KICK
    bra.s   2b

.ifdef GAME_CHASEHQ
    .include "ramtest/palettetest.inc"

| Print a line on the console only
| in:    a1 string
| uses:  d0, d1, d5, a0, a7
| link:  a2
say_line:
    moveq   #13, %d0
    CALL    console, %a7
    moveq   #10, %d0
    CALL    console, %a7
0:  moveq   #0, %d0
    move.b  (%a1)+, %d0
    beq.s   1f
    CALL    console, %a7
    bra.s   0b
1:  jmp     (%a2)
.endif

| Print the result for an area
| in:    d0 area, d7.w failed bits, d6.w error count, a3 first address
| uses:  d0-d5, a0-a2, a7
| link:  a6
result:
    tst.w   %d7
    bne.s   .Lbad
    moveq   #31, %d1
    sub.w   %d0, %d1
    move.l  %a4, %d2
    btst    %d1, %d2
    bne.s   .Lwasbad
    move.w  #GREEN, %d4
    lea     text_ok(%pc), %a1
    bra.s   .Lstatus
.Lwasbad:
    move.w  #YELLOW, %d4
    lea     text_wasbad(%pc), %a1
    bra.s   .Lstatus
.Lbad:
    move.w  #RED, %d4
    lea     text_bad(%pc), %a1
    bra.s   .Lfailed

| The sub CPU did not respond
silent:
    lea     text_silent(%pc), %a1
    bra.s   .Lnodetails

| Nothing that was written could be read back. This might be normal
no_read:
    lea     text_noread(%pc), %a1
.Lnodetails:
    moveq   #0, %d7
    move.w  #YELLOW, %d4

.Lfailed:
    moveq   #31, %d1            | remember that this area failed
    sub.w   %d0, %d1
    move.l  %a4, %d2
    bset    %d1, %d2
    movea.l %d2, %a4

.Lstatus:                       | d0 area, d4 color, a1 status
    move.w  %d0, %d2
    lsl.w   #7, %d2
    lea     SCN_FG + (LIST_ROW * 64 + 1) * 2, %a0
    adda.w  %d2, %a0
    mulu    #AREA_NAME_LEN + 1, %d0
    lea     names(%pc), %a2
    adda.w  %d0, %a2
    swap    %d4                 | print the name in white first
    move.w  #WHITE, %d4
    exg     %a1, %a2
    move.l  %a2, %d2
    CALL    puts_nl, %a2
    movea.l %d2, %a1
    swap    %d4
    CALL    puts, %a2

    tst.w   %d7                 | keep the details of any earlier failure
    beq.s   .Lresult_done
    moveq   #' ', %d0
    CALL    putc, %a7
    move.w  %d7, %d2
    swap    %d2
    moveq   #3, %d3
    CALL    puthex, %a2
    moveq   #' ', %d0
    CALL    putc, %a7
    move.l  %a3, %d2
    lsl.l   #8, %d2
    moveq   #5, %d3
    CALL    puthex, %a2
    moveq   #' ', %d0
    CALL    putc, %a7
    move.w  %d6, %d2
    swap    %d2
    moveq   #3, %d3
    CALL    puthex, %a2
.Lresult_done:
    jmp     (%a6)

| Print a zero terminated string, puts_nl starts a new line on the console
| in:    a1 string, a0 screen position, d4.w color
| uses:  d0, d1, d5, a7
| link:  a2
puts_nl:
    moveq   #13, %d0
    CALL    console, %a7
    moveq   #10, %d0
    CALL    console, %a7
puts:
    moveq   #0, %d0
    move.b  (%a1)+, %d0
    beq.s   1f
    CALL    putc, %a7
    bra.s   puts
1:  jmp     (%a2)

| Print digits from the top of d2
| in:    d2 value, d3 number of digits - 1, a0 screen position, d4.w color
| uses:  d0, d1, d5, a7
| link:  a2
puthex:
    rol.l   #4, %d2
    moveq   #0x0f, %d0
    and.w   %d2, %d0
    cmp.w   #10, %d0
    blt.s   1f
    addq.w  #7, %d0
1:  add.w   #'0', %d0
    CALL    putc, %a7
    dbra    %d3, puthex
    jmp     (%a2)

| Print one character, on the screen and the PicoROM console
| in:    d0.w character, a0 screen position, d4.w color
| uses:  d0, d1, d5
| link:  a7
putc:
    move.w  %d0, %d1
    or.w    %d4, %d1
    move.w  %d1, (%a0)+
console:
    cmp.b   #'P', DEBUG_LINK + 0
    bne.s   9f
    cmp.b   #'I', DEBUG_LINK + 2
    bne.s   9f
    cmp.b   #'C', DEBUG_LINK + 4
    bne.s   9f
    cmp.b   #'O', DEBUG_LINK + 6
    bne.s   9f
    cmp.b   #1, DEBUG_LINK + 8
    bne.s   9f
    move.l  %a0, %d5
    lea     DEBUG_LINK_OUT, %a0
    add.w   %d0, %d0
    move.b  DEBUG_LINK_OUT_SEQ, %d1
    tst.w   (%a0, %d0.w)
    movea.l %d5, %a0
    move.w  #0xffff, %d0        | do not wait forever
0:  KICK
    cmp.b   DEBUG_LINK_OUT_SEQ, %d1
    dbne    %d0, 0b
9:  jmp     (%a7)

| Fill the palette, which colors the whole screen
| in:    d0.w color
| uses:  d1, a0
| link:  a6
fill:
    FILL_PALETTE
    jmp     (%a6)

| Everything is black apart from the text colors, so garbage does not show
| uses:  d0, d1, a0
| link:  a6
text_palette:
    moveq   #0, %d0
    FILL_PALETTE
    SET_COLOR ((WHITE >> 8) * 16 + 3), RGB_WHITE
    SET_COLOR ((GREEN >> 8) * 16 + 3), RGB_GREEN
    SET_COLOR ((RED >> 8) * 16 + 3), RGB_RED
    SET_COLOR ((YELLOW >> 8) * 16 + 3), RGB_YELLOW
    jmp     (%a6)

| Wait for d1 x 10ms or so
| uses:  d0, d1
| link:  a7
delay:
    move.w  #DELAY_10MS, %d0
0:  KICK
    dbra    %d0, 0b
    dbra    %d1, delay
    jmp     (%a7)

| Show a color for longer than the flashes, then black
| in:    d0.w color
| uses:  d0, d1, a0, a7
| link:  a6
marker:
    FILL_PALETTE
    move.w  #180, %d1
    CALL    delay, %a7
    moveq   #0, %d0
    FILL_PALETTE
    moveq   #50, %d1
    CALL    delay, %a7
    jmp     (%a6)

| Flash the top bits of d2, green for 0 and red for 1
| in:    d2 bits, d3 number of bits - 1
| uses:  d0, d1, d2, d3, a0, a6, a7
| link:  a5
flash:
    move.w  #RGB_GREEN, %d0
    add.l   %d2, %d2
    bcc.s   1f
    move.w  #RGB_RED, %d0
1:  CALL    fill, %a6
    moveq   #60, %d1
    CALL    delay, %a7
    moveq   #0, %d0
    CALL    fill, %a6
    moveq   #30, %d1
    CALL    delay, %a7
    dbra    %d3, flash
    jmp     (%a5)

| Decode one word of the sub CPU's report
| in:    a0 position, d5.w byte to use, a2 majority table
| out:   d0.w
| uses:  d1, d2
| link:  a7
report_word:
    moveq   #15, %d2
0:  move.w  (%a0)+, %d1
    tst.w   %d5
    bne.s   1f
    lsr.w   #8, %d1
1:  and.w   #0x00ff, %d1
    move.b  (%a2, %d1.w), %d1
    add.b   %d1, %d1            | into X
    addx.w  %d0, %d0
    KICK
    dbra    %d2, 0b
    jmp     (%a7)

|-----------------------------------------------------------------------------
| 0xff for bytes with more than four bits set
majority:
    .set    value, 0
    .rept   256
    .set    bits, (value & 1) + ((value >> 1) & 1) + ((value >> 2) & 1) + ((value >> 3) & 1)
    .set    bits, bits + ((value >> 4) & 1) + ((value >> 5) & 1) + ((value >> 6) & 1) + ((value >> 7) & 1)
    .if     bits > 4
    .byte   0xff
    .else
    .byte   0x00
    .endif
    .set    value, value + 1
    .endr

font:
    .incbin "font.chr"

| AREA_NAME_LEN characters each
names:
    .asciz  "PALETTE     "
    .asciz  "TILEMAP     "
    .asciz  "MAIN RAM    "
    .asciz  "SHARED MAIN "
    .asciz  "SPRITE      "
    .asciz  "SUB RAM     "
    .asciz  "ROAD        "
    .asciz  "SHARED SUB  "

text_ok:        .asciz "OK    "
text_bad:       .asciz "BAD   "
text_wasbad:    .asciz "WASBAD"
text_silent:    .asciz "SILENT"
text_noread:    .asciz "NOREAD"
    .balign 2
