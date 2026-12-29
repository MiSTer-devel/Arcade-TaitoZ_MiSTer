| RAM test, sub CPU. sub_sci.s and sub_chasehq.s include this, see main.inc
|
| Tests the sub CPU's local RAM, the road RAM and its side of the shared RAM. Like
| the main CPU there is no stack, everything is in registers. The results are
| left in the shared RAM, see report.inc

.ifdef GAME_CHASEHQ
    .equ LOCAL,     0x100000
    .equ SHARED,    0x108000
    .equ ROAD,      0x800000
.else
    .equ LOCAL,     0x200000
    .equ SHARED,    0x208000
    .equ ROAD,      0xa00000
.endif

    .text
    .globl  start
    .long LOCAL + 0x4000
    .long start
    .rept 62
    .long halt
    .endr

    .macro KICK
    .endm

    .include "ramtest/ramtest.inc"
    .include "ramtest/report.inc"

start:
    move.w  #0x2700, %sr

    lea     LOCAL, %a1       | local RAM
    lea     LOCAL + 0x4000, %a2
    moveq   #1, %d4
    CALL    ramtest, %a6
    move.w  %d7, %d2
    swap    %d2
    move.w  %d6, %d2
    movea.l %d2, %a4            | a4 = local bits : count
    move.w  %a3, %d2
    swap    %d2
    movea.l %d2, %a5            | a5 = local first : -

    | The game only ever writes to the road RAM, so it is not certain that the
    | TC0150ROD lets the CPU read it. Find out which bits can be changed. The next
    | word gets the inverse so that a value left on the bus is not mistaken for
    | one that was read from RAM.
    lea     ROAD, %a0
    moveq   #0, %d0
    moveq   #-1, %d1
    moveq   #0, %d7
0:  move.w  %d0, (%a0)
    move.w  %d1, 2(%a0)
    move.w  (%a0), %d2
    move.w  %d1, (%a0)
    move.w  %d0, 2(%a0)
    move.w  (%a0), %d3
    not.w   %d2
    and.w   %d3, %d2            | was 0 and then 1
    or.w    %d2, %d7
    addq.l  #4, %a0
    cmpa.l  #ROAD + 0x1ffc, %a0
    bne.s   0b
    move.l  %a5, %d2
    move.w  %d7, %d2
    movea.l %d2, %a5            | a5 = local first : road probe

    | Road RAM, apart from the control word at the end
    lea     ROAD, %a1
    lea     ROAD + 0x1ffe, %a2
    moveq   #0, %d4
    CALL    ramtest, %a6
    move.w  %d7, %d2
    swap    %d2
    move.w  %d6, %d2
    movea.l %d2, %a7            | a7 = road bits : count
    move.w  %a3, %d2
    swap    %d2                 | d2 = road first : -, ramtest does not use d2

    lea     ROAD, %a0       | do not leave garbage on the screen
    moveq   #0, %d0
0:  move.w  %d0, (%a0)+
    cmpa.l  #ROAD + 0x2000, %a0
    bne.s   0b

    lea     SHARED, %a1       | shared RAM
    lea     SHARED + 0x4000, %a2
    moveq   #1, %d4
    CALL    ramtest, %a6

    | Build the report in d0-d5
    move.w  %d7, %d2
    move.l  %d2, %d3            | d3 = road first : shared bits
    move.w  %d6, %d4
    swap    %d4
    move.w  %a3, %d4            | d4 = shared count : shared first
    move.l  %a4, %d1
    swap    %d1                 | local count : local bits
    move.w  #REPORT_MAGIC, %d0
    swap    %d0
    move.w  %d1, %d0            | d0 = magic : local bits
    move.l  %a5, %d5
    swap    %d5                 | road probe : local first
    move.w  %d5, %d1            | d1 = local count : local first
    move.l  %a7, %d2            | d2 = road bits : road count
    clr.w   %d5                 | d5 = road probe : checksum
    swap    %d5
    move.w  %d5, %d7
    neg.w   %d7
    .irp reg, %d0, %d1, %d2, %d3, %d4
    sub.w   \reg, %d7
    swap    \reg
    sub.w   \reg, %d7
    swap    \reg
    .endr
    swap    %d5
    move.w  %d7, %d5

    lea     SHARED, %a0
    movea.w #REPORT_COPIES, %a1
copy:
    .irp reg, %d0, %d1, %d2, %d3, %d4, %d5
    movea.l \reg, %a2
    moveq   #31, %d7
0:  add.l   \reg, \reg
    scs     %d6
    ext.w   %d6
    move.w  %d6, (%a0)+
    dbra    %d7, 0b
    move.l  %a2, \reg
    .endr
    subq.w  #1, %a1
    move.w  %a1, %d6
    bne     copy

halt:
    stop    #0x2700
    bra     halt
