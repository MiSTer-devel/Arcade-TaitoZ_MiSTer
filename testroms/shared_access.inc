| Accesses for the shared RAM timing pages, used by both CPUs. See pages/shared_timing.c
|
| %a0 is the address, %a1 is %a0 + 1. The data registers that are written are whatever the CPU
| has in them. Mode 0 takes as long as modes 1 to 4 do without wait states, 8 clocks.

    .equ ACCESS_MODES,  8

    .macro ACCESS mode
    .if \mode == 0
    nop
    nop
    .elseif \mode == 1
    move.w  (%a0), %d1          | read a word
    .elseif \mode == 2
    move.w  %d2, (%a0)          | write a word
    .elseif \mode == 3
    move.b  %d2, (%a0)          | write the even byte
    .elseif \mode == 4
    move.b  %d2, (%a1)          | write the odd byte
    .elseif \mode == 5
    movem.l (%a0), %d4-%d7      | 9 reads in a row, the 68000 reads one word too many
    .elseif \mode == 6
    movem.l %d4-%d7, (%a0)      | 8 writes in a row
    .elseif \mode == 7
    tas.b   (%a0)               | a read and a write of the even byte, in one bus cycle
    .endif
    .endm
