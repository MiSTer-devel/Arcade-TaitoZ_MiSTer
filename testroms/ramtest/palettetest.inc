| Test the 4096 colors of a TC0110PCR. The RAM is behind an address and a data register, otherwise this
| is the same test as ramtest.
|
| out:   d7.w failed data bits, d6.w error count, a3 number of the first bad color
| uses:  d0, d1, d3, d5, a0
| link:  a6

    .macro COLOR_WRITE value
    move.w  %a0, PALETTE
    move.w  \value, PALETTE + 2
    KICK
    .endm

    .macro COLOR_CHECK expected
    move.w  %a0, PALETTE
    move.w  PALETTE + 2, %d3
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
    KICK
    .endm

    .macro COLOR_UP
    addq.l  #1, %a0
    cmpa.w  #0x1000, %a0
    bne     0b
    .endm

palettetest:
    moveq   #0, %d7
    moveq   #0, %d6
    suba.l  %a3, %a3
    moveq   #0, %d0
    moveq   #1, %d5

.Lpalette_march:
    move.w  %d0, %d1
    not.w   %d1

    suba.l  %a0, %a0            | up: write P
0:  COLOR_WRITE %d0
    COLOR_UP

    suba.l  %a0, %a0            | up: read P, write ~P
0:  COLOR_CHECK %d0
    COLOR_WRITE %d1
    COLOR_UP

    suba.l  %a0, %a0            | up: read ~P, write P
0:  COLOR_CHECK %d1
    COLOR_WRITE %d0
    COLOR_UP

    movea.w #0x0fff, %a0        | down: read P, write ~P
0:  COLOR_CHECK %d0
    COLOR_WRITE %d1
    subq.l  #1, %a0
    cmpa.w  #-1, %a0
    bne     0b

    movea.w #0x0fff, %a0        | down: read ~P, write P
0:  COLOR_CHECK %d1
    COLOR_WRITE %d0
    subq.l  #1, %a0
    cmpa.w  #-1, %a0
    bne     0b

    suba.l  %a0, %a0            | up: read P
0:  COLOR_CHECK %d0
    COLOR_UP

    move.w  #0x5555, %d0
    dbra    %d5, .Lpalette_march

    moveq   #0, %d5             | color number as data, then inverted
.Lpalette_address:
    suba.l  %a0, %a0
0:  move.w  %a0, %d0
    eor.w   %d5, %d0
    COLOR_WRITE %d0
    COLOR_UP

    suba.l  %a0, %a0
0:  move.w  %a0, %d0
    eor.w   %d5, %d0
    COLOR_CHECK %d0
    COLOR_UP

    not.w   %d5
    bne     .Lpalette_address
    jmp     (%a6)
