| 68000 RAM test. KICK must be defined, it resets the watchdog.
|
| Nothing here uses RAM, there is no stack. A subroutine is called by putting
| the return address in an address register.

    .macro CALL fn, link
    lea     .Lret\@(%pc), \link
    bra     \fn
.Lret\@:
    .endm

| Compare the word at (a0) with a data register, record any difference
    .macro CHECK expected
    move.w  (%a0), %d3
    eor.w   \expected, %d3
    beq.s   .Lok\@
    or.w    %d3, %d7
    tst.w   %d6
    bne.s   .Lnotfirst\@
    movea.l %a0, %a3
.Lnotfirst\@:
    addq.w  #1, %d6
    bne.s   .Lok\@
    subq.w  #1, %d6             | stay at 0xffff
.Lok\@:
    .endm

| Test a block of RAM, destroys its contents.
|
| in:    a1 start, a2 end (exclusive), d4.w non-zero to also test byte writes
| out:   d7.w failed data bits, d6.w error count, a3 address of first error
| uses:  d0, d1, d3, d5, a0
| link:  a6
|
| March C- with backgrounds of 0000 and 5555, which finds stuck and shorted
| data bits and most addressing faults. Then every word gets its own address,
| and its inverse, to find address lines that are stuck or shorted.
ramtest:
    moveq   #0, %d7
    moveq   #0, %d6
    suba.l  %a3, %a3
    moveq   #0, %d0
    moveq   #1, %d5

.Lmarch:
    move.w  %d0, %d1
    not.w   %d1

    movea.l %a1, %a0            | up: write P
0:  move.w  %d0, (%a0)+
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    movea.l %a1, %a0            | up: read P, write ~P
0:  CHECK   %d0
    move.w  %d1, (%a0)+
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    movea.l %a1, %a0            | up: read ~P, write P
0:  CHECK   %d1
    move.w  %d0, (%a0)+
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    movea.l %a2, %a0            | down: read P, write ~P
0:  subq.l  #2, %a0
    CHECK   %d0
    move.w  %d1, (%a0)
    KICK
    cmpa.l  %a1, %a0
    bne.s   0b

    movea.l %a2, %a0            | down: read ~P, write P
0:  subq.l  #2, %a0
    CHECK   %d1
    move.w  %d0, (%a0)
    KICK
    cmpa.l  %a1, %a0
    bne.s   0b

    movea.l %a1, %a0            | up: read P
0:  CHECK   %d0
    addq.l  #2, %a0
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    move.w  #0x5555, %d0
    dbra    %d5, .Lmarch

    moveq   #0, %d5             | address as data, then inverted
.Laddress:
    movea.l %a1, %a0
0:  move.l  %a0, %d0
    lsr.l   #1, %d0
    eor.w   %d5, %d0
    move.w  %d0, (%a0)+
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    movea.l %a1, %a0
0:  move.l  %a0, %d0
    lsr.l   #1, %d0
    eor.w   %d5, %d0
    CHECK   %d0
    addq.l  #2, %a0
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    not.w   %d5
    bne.s   .Laddress

    tst.w   %d4
    beq.s   .Ldone

    movea.l %a1, %a0            | byte writes must not touch the other byte
0:  move.w  #0, (%a0)+
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

    move.w  #0xa500, %d0
    move.w  #0xa55a, %d1
    movea.l %a1, %a0
0:  move.b  #0xa5, (%a0)
    CHECK   %d0
    move.b  #0x5a, 1(%a0)
    CHECK   %d1
    addq.l  #2, %a0
    KICK
    cmpa.l  %a2, %a0
    bne.s   0b

.Ldone:
    jmp     (%a6)
