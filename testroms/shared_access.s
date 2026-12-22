| void shared_access_loop(uint32_t mode, uint32_t count, volatile void *addr)
|
| The main CPU's loop for the shared RAM timing pages. Without wait states it is 42 clocks long,
| apart from modes 5 and 6.

    .include "shared_access.inc"

    .text
    .globl  shared_access_loop
shared_access_loop:
    movem.l %d2-%d7, -(%sp)
    move.l  28(%sp), %d0
    move.l  32(%sp), %d3
    movea.l 36(%sp), %a0
    lea     1(%a0), %a1
    move.w  #0x55aa, %d2
    subq.w  #1, %d3
    add.w   %d0, %d0
    move.w  table(%pc, %d0.w), %d0
    jmp     table(%pc, %d0.w)

    .altmacro
    .macro LOOPS n
loop_\n:
    ACCESS  \n
    lsl.l   #8, %d0             | 24 clocks
    dbra    %d3, loop_\n        | 10 clocks
    bra.w   finished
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

finished:
    movem.l (%sp)+, %d2-%d7
    rts
