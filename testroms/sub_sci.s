| Sub CPU program for SCI. The road chip RAM is only accessible to the sub CPU
| and it contains garbage at power on, which would be drawn over the tilemaps.
| This clears it and then stops. It does not use any RAM.

    .text
    .globl  start
    .long 0x00204000
    .long start

start:
    move.w  #0x2700, %sr
    lea     0xa00000, %a0
    move.w  #0x0fff, %d0
    moveq   #0, %d1
clear:
    move.w  %d1, (%a0)+
    dbra    %d0, clear
halt:
    stop    #0x2700
    bra     halt
