| Program for both CPUs of the TC0170ABT test, assembled once with SUB defined. No RAM is used apart
| from the shared RAM, so there is no stack.
|
| Both CPUs fill the same part of the shared RAM at the same time and check it. For words they use
| every second word, for bytes the main CPU has the even and the sub CPU the odd ones. After that
| they read what the other one wrote. Between that they repeat each access in shared_access.inc, with
| times between them that let the two CPUs meet in every way.
|
| Results are written to ROM, the testbench looks for that: 0 for done, 2 for an error.

    .include "../../testroms/shared_access.inc"

    .equ RESULT_DONE,  0
    .equ RESULT_ERROR, 2
    .equ SIZE,         0x400        | Words that each CPU uses

    .ifdef SUB
    .equ SHARED,  0x208000
    .equ MINE,    2
    .equ SEED,    0x1357
    .equ OTHER,   0x8bad
    .equ LOOP_AT, 0x3fee            | the end, like in testroms
    .else
    .equ SHARED,  0x108000
    .equ MINE,    0
    .equ SEED,    0x8bad
    .equ OTHER,   0x1357
    .equ LOOP_AT, 0x3f00
    .endif
    .equ FLAGS,   0x3e00            | two words, one for each CPU

    .macro NEXT reg                 | the next value of a sequence
    mulu.w  #0x6255, \reg
    addq.w  #7, \reg
    .endm

| Wait for the other CPU to get here as well
    .macro MEET n
    move.w  #\n, SHARED + FLAGS + MINE
0:  cmpi.w  #\n, SHARED + FLAGS + 2 - MINE
    bne.s   0b
    .endm

    .text
    .globl  start
    .long   0
    .long   start
start:
    move.w  #0x2700, %sr
    move.w  #0, SHARED + FLAGS + MINE

| Words
    MEET    1
    lea     SHARED + MINE, %a0
    move.w  #SEED, %d1
    move.w  #SIZE - 1, %d7
1:  move.w  %d1, (%a0)
    cmp.w   (%a0), %d1
    bne.w   error
    NEXT    %d1
    addq.l  #4, %a0
    dbra    %d7, 1b

    MEET    2
    lea     SHARED + 2 - MINE, %a0  | what the other CPU wrote
    move.w  #OTHER, %d1
    move.w  #SIZE - 1, %d7
1:  cmp.w   (%a0), %d1
    bne.w   error
    NEXT    %d1
    addq.l  #4, %a0
    dbra    %d7, 1b

| Bytes
    MEET    3
    lea     SHARED + MINE / 2, %a0
    move.w  #SEED, %d1
    move.w  #SIZE * 2 - 1, %d7
1:  move.b  %d1, (%a0)
    cmp.b   (%a0), %d1
    bne.w   error
    NEXT    %d1
    addq.l  #2, %a0
    dbra    %d7, 1b

    MEET    4
    lea     SHARED + 1 - MINE / 2, %a0
    move.w  #OTHER, %d1
    move.w  #SIZE * 2 - 1, %d7
1:  cmp.b   (%a0), %d1
    bne.w   error
    NEXT    %d1
    addq.l  #2, %a0
    dbra    %d7, 1b

| Every pair of accesses. The main CPU goes through all of its own for each one of the sub CPU
    .altmacro
    .macro  LOOP mode
    lea     SHARED + LOOP_AT, %a0
    lea     1(%a0), %a1
    move.w  #300, %d3               | D3 is not used by the accesses
1:  ACCESS  \mode
    move.w  %d3, %d0
    andi.w  #7, %d0
    lsl.l   %d0, %d2                | 8 to 22 clocks
    .ifdef SUB
    nop
    .endif
    dbra    %d3, 1b
    .endm

    .macro  PAIR n
    .set    phase, 16 + \n
    MEET    %phase
    .ifdef SUB
    .set    mode, \n / ACCESS_MODES
    .else
    .set    mode, \n % ACCESS_MODES
    .endif
    LOOP    %mode
    .endm

    .set    pair, 0
    .rept   ACCESS_MODES * ACCESS_MODES
    PAIR    %pair
    .set    pair, pair + 1
    .endr

    MEET    5
    move.w  #0, RESULT_DONE
0:  bra.s   0b

error:
    move.w  %d1, RESULT_ERROR
0:  bra.s   0b
