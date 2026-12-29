| Chase H.Q. sprite test, main CPU
|
| For a board where only the sprite RAM works. Nothing is ever read back from the main RAM: everything is in
| registers, and an interrupt handler jumps to the return address instead of using the stack. The sub CPU
| and the sound CPU are held in reset, and the tilemaps are turned off.
|
| It shows four sprites, and then the host sends commands through the PicoROM, util/sprite_board.py does that.
| All numbers are hex, and every command answers OK:
|
|   W addr data...            write words
|   R addr count              read words
|   F addr count data         fill
|   C index rgb...            set colors, xBBBBBGGGGGRRRRR
|   K rgb                     set all colors
|   L                         empty the sprite list
|   T                         the next 8 interrupts: level, and the count that was left of 40000 when it came
|   V addr a b n delay        write a and b in turn, every n frames, delay loops after the interrupt
|   Q addr a b period m rgb   write a in frame 0 and b in frame 1 of every period, and rgb to the last color that
|                             was set only during frame m, otherwise 0. Shows in which frame a change is visible
|
|   D addr a b period m rgb delay   the same as Q, but a and b are written this many delay loops after the interrupt
|   A addr delay n            from an interrupt: delay loops, n * 16 word reads of addr, and then what is left of
|                             the timeout at the next interrupt. For the time that the reads take
|
| V, Q and D run until the next byte arrives, which is not used.
|
| Registers: d7.b is the number of bytes taken from the PicoROM. Links: a7 for poll and putc, a5 for the
| functions that use them.

    .equ IOC_DATA,      0x400001
    .equ IOC_PORT,      0x400003    | write selects the register, read is the watchdog
    .equ CPUA_CTRL,     0x800000
    .equ SYT_ADDR,      0x820001
    .equ SYT_DATA,      0x820003
    .equ PALETTE,       0xa00000    | TC0110PCR: address, data
    .equ SCN_CTRL,      0xc20000
    .equ SPRITE,        0xd00000
    .equ SPRITE_COUNT,  0x100
    .equ TRASH,         0x100100    | the CPU writes here on an interrupt, it is never read

    .equ LINK,          0x03f800    | PicoROM registers, see ../debug_link.c
    .equ LINK_ACTIVE,   LINK + 0x08
    .equ LINK_IN_SEQ,   LINK + 0x18
    .equ LINK_OUT_SEQ,  LINK + 0x20
    .equ LINK_IN,       LINK + 0x400
    .equ LINK_OUT,      LINK + 0x600

    .equ INT_TIMEOUT,   0x40000

    .macro KICK
    tst.b   IOC_PORT
    .endm

    .macro CALL fn, link
    lea     .Lret\@(%pc), \link
    bra     \fn
.Lret\@:
    .endm

    .macro PRINT text
    lea     .Ltext\@(%pc), %a1
    CALL    puts, %a5
    bra.s   .Lend\@
.Ltext\@:
    .asciz  "\text"
    .balign 2
.Lend\@:
    .endm

    .section .vectors, "ax"
    .long TRASH
    .long start
    .rept 22
    .long exception
    .endr
    .long int0, int1, int2, int3, int4, int5, int6, int7
    .rept 32
    .long exception
    .endr

    .text
    .globl  start
start:
    move.w  #0x2700, %sr
    KICK
    moveq   #0, %d7
    move.w  #0, CPUA_CTRL       | hold the sub CPU in reset
    move.b  #4, IOC_PORT
    move.b  #0, IOC_DATA
    move.b  #4, SYT_ADDR        | hold the sound CPU in reset
    move.b  #1, SYT_DATA
    move.w  #7, SCN_CTRL + 12   | all layers off

    moveq   #0, %d2
    CALL    fill_colors, %a5
    CALL    clear_list, %a5

    lea     pens(%pc), %a1      | group 80: 15 different colors
    move.w  #0x800, %d1
    moveq   #15, %d0
0:  move.w  %d1, PALETTE
    move.w  (%a1)+, PALETTE + 2
    addq.w  #1, %d1
    dbra    %d0, 0b
    moveq   #15, %d0            | group 81: white
0:  move.w  %d1, PALETTE
    move.w  #0x7fff, PALETTE + 2
    addq.w  #1, %d1
    dbra    %d0, 0b
    moveq   #15, %d0            | group 82: red
0:  move.w  %d1, PALETTE
    move.w  #0x001f, PALETTE + 2
    addq.w  #1, %d1
    dbra    %d0, 0b

    lea     scene(%pc), %a1
    lea     SPRITE, %a0
    moveq   #4 * 4 - 1, %d0
0:  move.w  (%a1)+, (%a0)+
    dbra    %d0, 0b

|-----------------------------------------------------------------------------
command:
    CALL    poll, %a7
    tst.w   %d0
    bmi.s   command

    .macro COMMAND letter, label
    cmp.b   #\letter, %d0
    beq     \label
    .endm
    COMMAND 'W', cmd_write
    COMMAND 'R', cmd_read
    COMMAND 'F', cmd_fill
    COMMAND 'C', cmd_colors
    COMMAND 'K', cmd_all_colors
    COMMAND 'L', cmd_clear
    COMMAND 'T', cmd_ints
    COMMAND 'V', cmd_toggle
    COMMAND 'Q', cmd_frames
    COMMAND 'D', cmd_frames_delay
    COMMAND 'A', cmd_access
    bra.s   command             | also the end of a line

ok: PRINT   "OK\n"
    bra     command

cmd_write:
    CALL    gethex, %a5
    movea.l %d2, %a2
0:  CALL    gethex, %a5
    tst.w   %d4
    beq     ok
    move.w  %d2, (%a2)+
    bra.s   0b

cmd_read:
    CALL    gethex, %a5
    movea.l %d2, %a2
    CALL    gethex, %a5
    move.w  %d2, %d6
    bra.s   1f
0:  move.w  (%a2)+, %d2
    CALL    putword, %a5
1:  dbra    %d6, 0b
    PRINT   "\n"
    bra     ok

cmd_fill:
    CALL    gethex, %a5
    movea.l %d2, %a2
    CALL    gethex, %a5
    move.w  %d2, %d6
    CALL    gethex, %a5
    bra.s   1f
0:  move.w  %d2, (%a2)+
    KICK
1:  dbra    %d6, 0b
    bra     ok

cmd_colors:
    CALL    gethex, %a5
    move.w  %d2, %d6
0:  CALL    gethex, %a5
    tst.w   %d4
    beq     ok
    move.w  %d6, PALETTE
    move.w  %d2, PALETTE + 2
    addq.w  #1, %d6
    bra.s   0b

cmd_all_colors:
    CALL    gethex, %a5
    CALL    fill_colors, %a5
    bra     ok

cmd_clear:
    CALL    clear_list, %a5
    bra     ok

cmd_ints:
    moveq   #7, %d6
0:  CALL    waitint, %a5
    move.w  %d0, %d2
    move.l  %d1, %d5
    CALL    putword, %a5
    move.l  %d5, %d2
    swap    %d2
    CALL    putword, %a5
    move.w  %d5, %d2
    CALL    putword, %a5
    PRINT   "\n"
    dbra    %d6, 0b
    bra     ok

| d3 = a : b, d5 = n : frames left, a3 = delay
cmd_toggle:
    CALL    gethex, %a5
    movea.l %d2, %a2
    CALL    gethex, %a5
    move.w  %d2, %d3
    swap    %d3
    CALL    gethex, %a5
    move.w  %d2, %d3
    CALL    gethex, %a5
    move.w  %d2, %d5
    swap    %d5
    move.w  %d2, %d5
    CALL    gethex, %a5
    movea.l %d2, %a3
.Ltoggle:
    CALL    waitint, %a5
    subq.w  #1, %d5
    bhi.s   1f
    move.l  %d5, %d0            | start again from n
    swap    %d0
    move.w  %d0, %d5
    move.l  %a3, %d0
    bra.s   3f
2:  KICK
3:  dbra    %d0, 2b
    swap    %d3
    move.w  %d3, (%a2)
1:  CALL    poll, %a7
    tst.w   %d0
    bmi.s   .Ltoggle
    bra     ok

| d3 = a : b, d5 = period : m, a3 = rgb, d6 = frame
cmd_frames_delay:
    moveq   #1, %d6
    bra.s   0f
cmd_frames:
    moveq   #0, %d6
0:  suba.l  %a4, %a4            | a4 = delay
    CALL    gethex, %a5
    movea.l %d2, %a2
    CALL    gethex, %a5
    move.w  %d2, %d3
    swap    %d3
    CALL    gethex, %a5
    move.w  %d2, %d3
    CALL    gethex, %a5
    move.w  %d2, %d5
    swap    %d5
    CALL    gethex, %a5
    move.w  %d2, %d5
    CALL    gethex, %a5
    movea.l %d2, %a3
    tst.w   %d6
    beq.s   0f
    CALL    gethex, %a5
    movea.l %d2, %a4
0:  moveq   #0, %d6
.Lframes:
    CALL    waitint, %a5
    moveq   #0, %d1             | the color first, it is visible at once
    cmp.w   %d5, %d6
    bne.s   1f
    move.w  %a3, %d1
1:  move.w  %d1, PALETTE + 2
    move.l  %a4, %d0
    bra.s   3f
2:  KICK
3:  dbra    %d0, 2b
    swap    %d3
    tst.w   %d6
    bne.s   2f
    move.w  %d3, (%a2)
2:  swap    %d3
    cmp.w   #1, %d6
    bne.s   3f
    move.w  %d3, (%a2)
3:  addq.w  #1, %d6
    move.l  %d5, %d0
    swap    %d0
    cmp.w   %d0, %d6
    blo.s   4f
    moveq   #0, %d6
4:  CALL    poll, %a7
    tst.w   %d0
    bmi.s   .Lframes
    bra     ok

cmd_access:
    CALL    gethex, %a5
    movea.l %d2, %a2
    CALL    gethex, %a5
    move.w  %d2, %d5
    CALL    gethex, %a5
    move.w  %d2, %d6
    CALL    waitint, %a5        | this one might have been waiting already
    CALL    waitint, %a5
    bra.s   1f
0:  KICK
1:  dbra    %d5, 0b
    bra.s   3f
2:  .rept 16
    tst.w   (%a2)
    .endr
3:  dbra    %d6, 2b
    CALL    waitint, %a5
    move.l  %d1, %d5
    move.l  %d5, %d2
    swap    %d2
    CALL    putword, %a5
    move.w  %d5, %d2
    CALL    putword, %a5
    PRINT   "\n"
    bra     ok

|=============================================================================
| Wait for an interrupt
| out:   d0 level, 0 for none, d1 what is left of the timeout
| uses:  a7
| link:  a5
waitint:
    lea     TRASH, %a7
    move.l  #INT_TIMEOUT, %d1
    move.w  #0x2000, %sr
0:  KICK
    subq.l  #1, %d1
    bne.s   0b
    move.w  #0x2700, %sr
    moveq   #0, %d0
    jmp     (%a5)

    .macro INTERRUPT level
int\level:
    moveq   #\level, %d0
    bra.s   interrupt
    .endm
    INTERRUPT 1
    INTERRUPT 2
    INTERRUPT 3
    INTERRUPT 4
    INTERRUPT 5
    INTERRUPT 6
    INTERRUPT 7
int0:                           | spurious
    moveq   #8, %d0
interrupt:                      | the CPU has masked this level, but not the ones above it
    move.w  #0x2700, %sr
    jmp     (%a5)

exception:
    move.w  #0x2700, %sr
    PRINT   "EXCEPTION\n"
    bra     command

| in:    d2.w color
| uses:  d1
| link:  a5
fill_colors:
    move.w  #0x0fff, %d1
0:  move.w  %d1, PALETTE
    move.w  %d2, PALETTE + 2
    KICK
    dbra    %d1, 0b
    jmp     (%a5)

| uses:  d0, a0
| link:  a5
clear_list:
    lea     SPRITE, %a0
    move.w  #SPRITE_COUNT - 1, %d0
0:  move.l  #0x017f0000, (%a0)+ | outside of the screen, like the games do
    move.l  #0x017f0000, (%a0)+
    KICK
    dbra    %d0, 0b
    jmp     (%a5)

| Take a byte from the host
| out:   d0.w, negative if there is none
| link:  a7
poll:
    KICK
    cmp.b   #1, LINK_ACTIVE
    bne.s   .Lpoll_resync
    move.b  LINK_IN_SEQ, %d0
    cmp.b   LINK_IN_SEQ, %d0    | the PicoROM might have changed it during the read
    bne.s   .Lpoll_none
    sub.b   %d7, %d0
    beq.s   .Lpoll_none
    subq.b  #1, %d0
    bne.s   .Lpoll_resync       | a new session counts from 0
    moveq   #0, %d0
    move.b  LINK_IN, %d0
    addq.b  #1, %d7
    jmp     (%a7)
.Lpoll_resync:
    moveq   #0, %d7
.Lpoll_none:
    moveq   #-1, %d0
    jmp     (%a7)

| Read a number, up to and including the character after it. At the end of a line it reads nothing more
| out:   d2 value, d4.w number of digits, 0 at the end of the line
| uses:  d0, a7
| link:  a5
gethex:
    moveq   #0, %d2
    moveq   #0, %d4
    tst.l   %d7                 | bit 31: the last number was at the end of the line
    bmi.s   .Lgethex_end
0:  CALL    poll, %a7
    tst.w   %d0
    bmi.s   0b
    cmp.b   #'\n', %d0
    beq.s   .Lgethex_line
    cmp.b   #' ', %d0
    bne.s   1f
    tst.w   %d4
    beq.s   0b                  | spaces before the number
    jmp     (%a5)
1:  sub.b   #'0', %d0
    cmp.b   #9, %d0
    bls.s   2f
    or.b    #0x20, %d0          | letters are 11-16 or 31-36 now
    sub.b   #0x31 - 10, %d0
2:  and.w   #0x0f, %d0
    lsl.l   #4, %d2
    or.b    %d0, %d2
    addq.w  #1, %d4
    bra.s   0b
.Lgethex_line:
    tst.w   %d4
    beq.s   .Lgethex_end
    bset    #31, %d7
    jmp     (%a5)
.Lgethex_end:
    bclr    #31, %d7
    jmp     (%a5)

| in:    a1 string
| uses:  d0, d1, a0, a7
| link:  a5
puts:
    bclr    #31, %d7            | whatever is printed ends the command
0:  moveq   #0, %d0
    move.b  (%a1)+, %d0
    beq.s   1f
    CALL    putc, %a7
    bra.s   0b
1:  jmp     (%a5)

| Print d2.w and a space
| uses:  d0, d1, d2, d4, a0, a7
| link:  a5
putword:
    moveq   #3, %d4
0:  rol.w   #4, %d2
    moveq   #0x0f, %d0
    and.w   %d2, %d0
    cmp.w   #10, %d0
    blo.s   1f
    addq.w  #7, %d0
1:  add.w   #'0', %d0
    CALL    putc, %a7
    dbra    %d4, 0b
    moveq   #' ', %d0
    CALL    putc, %a7
    jmp     (%a5)

| in:    d0.w character
| uses:  d0, d1, a0
| link:  a7
putc:
    cmp.b   #1, LINK_ACTIVE
    bne.s   1f
    lea     LINK_OUT, %a0
    add.w   %d0, %d0
    move.b  LINK_OUT_SEQ, %d1
    tst.w   (%a0, %d0.w)
    move.w  #0xffff, %d0        | do not wait forever
0:  KICK
    cmp.b   LINK_OUT_SEQ, %d1
    dbne    %d0, 0b
1:  jmp     (%a7)

|-----------------------------------------------------------------------------
pens:                           | the same as in util/sprite_test.py
    .word 0x7fff, 0x001f, 0x03e0, 0x7c00, 0x03ff, 0x7c1f, 0x7fe0, 0x7fff
    .word 0x000e, 0x01c0, 0x3800, 0x01ce, 0x380e, 0x39c0, 0x01df, 0x39ce

| y and height, color and width, x, tile. In MAME these are 128 x 128
scene:
    .word (0x7f << 9) + 0x008, (0x80 << 7) + 0x7f, 0x010, 1
    .word (0x7f << 9) + 0x008, (0x80 << 7) + 0x7f, 0x0a0, 2
    .word (0x7f << 9) + 0x078, (0x80 << 7) + 0x7f, 0x010, 3
    .word (0x7f << 9) + 0x078, (0x80 << 7) + 0x7f, 0x0a0, 4
