| Sub CPU program for S.C.I. and Double Axle (GAME_DBLAXLE). The road chip RAM is only accessible to the sub CPU
| and it contains garbage at power on, which would be drawn over the tilemaps.
| This clears it and then runs commands from the main CPU, see sub_cpu.c
|
| The stack and all of the variables are in a block of the shared RAM, the main
| CPU chooses where. The sub CPU's local RAM is not used, so a test is free to
| overwrite it and it does not have to work.

    .ifdef GAME_DBLAXLE
    .equ LOCAL,         0x100000
    .equ SHARED,        0x110000
    .equ SHARED_END,    0x120000
    .equ ROAD,          0x300000
    .else
    .equ LOCAL,         0x200000
    .equ SHARED,        0x208000
    .equ SHARED_END,    0x20c000
    .equ ROAD,          0xa00000
    .endif

    .equ PARAM_MAGIC,   SHARED_END - 4  | word, 0x5342 if PARAM_OFFSET is valid
    .equ PARAM_OFFSET,  SHARED_END - 2  | word, offset of the block
    .equ PARAM_LOOP,    SHARED_END - 6  | byte, 0x80 + mode to run an access loop instead of commands, or
                                    | 0xc0 + number for a probe. Bit 3 is not used

| Offsets in the block, the same as SubBlock in sub_cpu.h
    .equ CMD,       0x00
    .equ DONE,      0x02
    .equ BOOTS,     0x04
    .equ DATA,      0x06
    .equ ADDR,      0x08
    .equ HEART,     0x0c
    .equ COUNTS,    0x10
    .equ BLOCK_SIZE, 0x300

    .include "shared_access.inc"
    .include "probe_access.inc"

    .text
    .globl  start
    .long LOCAL + 0x4000
    .long start
    .set n, 2
    .rept 254
    .long exceptions + 4 * n
    .set n, n + 1
    .endr

start:
    move.w  #0x2700, %sr

    move.w  #0x2000, %d0
    cmpi.w  #0x5342, PARAM_MAGIC
    bne.s   0f
    move.w  PARAM_OFFSET, %d0
0:  lea     SHARED, %a5
    adda.w  %d0, %a5
    lea     BLOCK_SIZE(%a5), %sp

    lea     ROAD, %a0
    move.w  #0x0fff, %d0
    moveq   #0, %d1
clear:
    move.w  %d1, (%a0)+
    dbra    %d0, clear

    move.b  PARAM_LOOP, %d0
    bmi.w   access_loop

    clr.w   CMD(%a5)
    addq.w  #1, BOOTS(%a5)
    move.w  #0x2000, %sr

loop:
    addq.l  #1, HEART(%a5)
    move.w  CMD(%a5), %d0
    beq.s   loop

    movea.l ADDR(%a5), %a0
    subq.w  #1, %d0
    beq.s   cmd_read
    subq.w  #1, %d0
    beq.s   cmd_write
    subq.w  #1, %d0
    beq.s   cmd_sweep
    subq.w  #1, %d0
    beq.s   cmd_reset
done:
    addq.w  #1, DONE(%a5)
    clr.w   CMD(%a5)
    bra.s   loop

cmd_read:
    move.w  (%a0), %d1
    move.w  %d1, DATA(%a5)
    bra.s   done

cmd_write:
    move.w  DATA(%a5), (%a0)
    bra.s   done

| Read and write all of the shared RAM, apart from the block, as words and bytes
cmd_sweep:
    lea     SHARED, %a0
    lea     BLOCK_SIZE(%a5), %a1
0:  cmpa.l  %a5, %a0
    bcs.s   1f
    cmpa.l  %a1, %a0
    bcs.s   2f
1:  move.w  (%a0), %d1
    move.w  %d1, (%a0)
    move.b  (%a0), %d1
    move.b  %d1, (%a0)
    move.b  1(%a0), %d1
    move.b  %d1, 1(%a0)
2:  addq.l  #2, %a0
    cmpa.l  #SHARED_END, %a0
    bne.s   0b
    bra.s   done

cmd_reset:
    reset
    bra.s   done

| Repeat an access forever, only a reset stops it. The sub CPU does not use the shared RAM for
| anything else while it does this. The time between the accesses changes, so that they meet those
| of the main CPU at every possible offset. It is 48 to 62 clocks without wait states.
|
| This has to work with faulty shared RAM, so it only needs the one byte that has the mode.
access_loop:
    move.b  #0, PARAM_LOOP      | tell the main CPU that this has started
    btst    #6, %d0
    bne.w   probe
    andi.w  #7, %d0
    lea     SHARED_END - 2, %a0
    cmpi.w  #5, %d0
    bcs.s   0f
    lea     SHARED_END - 18, %a0    | MOVEM, the read has one more word at the end
0:  lea     1(%a0), %a1
    move.w  #0xaa55, %d2
    add.w   %d0, %d0
    move.w  table(%pc, %d0.w), %d0
    jmp     table(%pc, %d0.w)

    .altmacro
    .macro LOOPS n
loop_\n:
    .irp shift, 1, 6, 3, 8, 2, 5, 7, 4
    ACCESS  \n
    lsl.l   #8, %d0             | 24 clocks
    nop
    nop
    lsl.w   #\shift, %d0        | 8 to 22 clocks
    .endr
    bra.w   loop_\n
    .endm

    .macro ENTRY n
    .word   loop_\n - table
    .endm

table:
    .set n, 0
    .rept ACCESS_MODES
    ENTRY   %n
    .set n, n + 1
    .endr

    .set n, 0
    .rept ACCESS_MODES
    LOOPS   %n
    .set n, n + 1
    .endr

| The game's line in all of the first page, then change one word all the time, as fast as it goes: the
| X offset of road RAM line 0x80 between 3ac and 2ac, or the control word between 0000 and 0400 (the
| page of road B), or that line's left width, right width or tile. For seeing how soon the chip uses
| what is written
road_toggle_x:
    lea     ROAD + 0x404, %a1
    move.w  #0x8bac, %d3
    move.w  #0x8aac, %d4
    bra.s   road_toggle
road_toggle_page:
    lea     ROAD + 0x1ffe, %a1
    moveq   #0, %d3
    move.w  #0x0400, %d4
    bra.s   road_toggle
road_toggle_left:
    lea     ROAD + 0x400, %a1
    move.w  #0x8132, %d3
    move.w  #0x8032, %d4
    bra.s   road_toggle
road_toggle_right:
    lea     ROAD + 0x402, %a1
    move.w  #0x80cc, %d3
    move.w  #0x81cc, %d4
    bra.s   road_toggle
road_toggle_tile:
    lea     ROAD + 0x406, %a1
    move.w  #0x0139, %d3
    move.w  #0x0100, %d4
road_toggle:
    lea     ROAD, %a0
    move.w  #255, %d0
0:  move.l  #0x813280cc, (%a0)+
    move.l  #0x8bac0139, (%a0)+
    dbra    %d0, 0b
1:  move.w  %d3, (%a1)
    move.w  %d4, (%a1)
    bra.s   1b

| Repeat one kind of access forever for the bus_probe page, or wait for interrupts. This also works
| with bit 3 of the shared RAM faulty, so bits 3 and 4 of the number are in bits 4 and 5 of PARAM_LOOP.
probe:
    move.w  %d0, %d1
    andi.w  #7, %d0
    andi.w  #0x30, %d1
    lsr.w   #1, %d1
    add.w   %d1, %d0
    beq.w   probe_interrupts
    cmpi.w  #31, %d0
    beq.s   road_page
    cmpi.w  #30, %d0
    beq.w   road_toggle_x
    cmpi.w  #29, %d0
    beq.w   road_toggle_page
    cmpi.w  #28, %d0
    beq.w   road_toggle_left
    cmpi.w  #27, %d0
    beq.w   road_toggle_right
    cmpi.w  #26, %d0
    beq.w   road_toggle_tile
    lsl.w   #3, %d0
    lea     probes - 8(%pc, %d0.w), %a3
    move.w  (%a3)+, %d0
    move.w  (%a3)+, %d3
    movea.l (%a3), %a0
    lea     SHARED_END - 2, %a1
    lea     1(%a1), %a2
    moveq   #0x55, %d2
    add.w   %d0, %d0
    move.w  probe_table(%pc, %d0.w), %d0
    jmp     probe_table(%pc, %d0.w)

| Put the same line from the game in all of the first page of road A, then copy the upper byte of the
| control word from shared RAM all the time. The main CPU uses that to change the page. This does not
| use any other RAM, so that it still works if some of it is faulty
road_page:
    lea     ROAD, %a0
    move.w  #255, %d0
0:  move.l  #0x813280cc, (%a0)+
    move.l  #0x8bac0139, (%a0)+
    dbra    %d0, 0b
1:  move.b  SHARED + 0x100, ROAD + 0x1ffe
    bra.s   1b

| The stack is in shared RAM, so the first thing that an interrupt does is to write there
probe_interrupts:
    stop    #0x2000
    bra.s   probe_interrupts

probe_table:
    .macro PROBE_ENTRY n
    .word   probe_\n - probe_table
    .endm
    .set n, 0
    .rept PROBE_KINDS
    PROBE_ENTRY %n
    .set n, n + 1
    .endr

    .macro PROBE_SUB n, kind, data, addr
    .word   \kind, \data
    .long   \addr
    .endm
probes:                                     | keep the same as sub_probes in pages/bus_probe.c
    PROBE_SUB   1, 0, 0x0000, 0x000000      | nothing
    PROBE_SUB   2, 1, 0x0000, 0x000000      | 2 fetches
    PROBE_SUB   3, 2, 0x0000, 0x000400      | ROM
    PROBE_SUB   4, 2, 0x0000, 0x080000      | no device
    PROBE_SUB   5, 2, 0x0000, LOCAL      | local RAM
    PROBE_SUB   6, 3, 0x1234, LOCAL
    PROBE_SUB   7, 4, 0x1234, LOCAL
    PROBE_SUB   8, 4, 0x1234, LOCAL + 1
    PROBE_SUB   9, 6, 0x1234, LOCAL
    PROBE_SUB  10, 8, 0x1234, LOCAL
    PROBE_SUB  11, 2, 0x0000, ROAD      | road RAM
    PROBE_SUB  12, 3, 0x0000, ROAD
    PROBE_SUB  13, 4, 0x0000, ROAD
    PROBE_SUB  14, 4, 0x0000, ROAD + 0x1
    PROBE_SUB  15, 6, 0x0000, ROAD
    PROBE_SUB  16, 7, 0x0000, ROAD
    PROBE_SUB  17, 8, 0x0000, ROAD
    PROBE_SUB  18, 3, 0x0000, ROAD + 0x1ffe      | road control word
    PROBE_SUB  19, 2, 0x0000, ROAD + 0x1000

    .macro PROBE_LOOP n
probe_\n:
    .irp shift, 1, 6, 3, 8, 2, 5, 7, 4
    PROBE   \n, \shift
    .endr
    bra.w   probe_\n
    .endm
    .set n, 0
    .rept PROBE_KINDS
    PROBE_LOOP %n
    .set n, n + 1
    .endr

| Every vector has its own bsr, so the return address shows which one it was
    .even
exceptions:
    .rept 256
    bsr.w   exception
    .endr

exception:
    movem.l %d0/%a0, -(%sp)
    move.l  8(%sp), %d0
    subi.l  #exceptions + 4, %d0
    lsr.l   #1, %d0
    lea     COUNTS(%a5), %a0
    addq.w  #1, (%a0, %d0.w)
    cmpi.w  #24 * 2, %d0
    bcs.s   halt                | not an interrupt, the program has gone wrong
    movem.l (%sp)+, %d0/%a0
    addq.l  #4, %sp
    rte
halt:
    stop    #0x2700
    bra.s   halt
