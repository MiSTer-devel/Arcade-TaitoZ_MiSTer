| The main CPU's part of the bus_probe page

    .include "probe_access.inc"

    .equ SHARED,    0x108000
    .equ CTRL,      0x400000

    .text
    .altmacro

| void probe_loop(uint32_t kind, uint32_t count, volatile void *addr, uint32_t data)
    .globl  probe_loop
probe_loop:
    movem.l %d2-%d4/%a2, -(%sp)
    move.l  20(%sp), %d0
    move.l  24(%sp), %d4
    movea.l 28(%sp), %a0
    move.l  32(%sp), %d3
    lea     SHARED, %a1
    lea     SHARED + 1, %a2
    moveq   #0x55, %d2
    subq.w  #1, %d4
    add.w   %d0, %d0
    move.w  table(%pc, %d0.w), %d0
    jmp     table(%pc, %d0.w)

    .macro LOOPS n
loop_\n:
    .irp shift, 1, 6, 3, 8, 2, 5, 7, 4
    PROBE   \n, \shift
    .endr
    dbra    %d4, loop_\n
    bra.w   finished
    .endm

    .macro ENTRY n
    .word   loop_\n - table
    .endm

table:
    .set n, 0
    .rept PROBE_KINDS
    ENTRY   %n
    .set n, n + 1
    .endr

    .set n, 0
    .rept PROBE_KINDS
    LOOPS   %n
    .set n, n + 1
    .endr

finished:
    movem.l (%sp)+, %d2-%d4/%a2
    rts

| void probe_stop(void *stack, bool level6)
|
| Wait for an interrupt with the stack somewhere else. If it is in the shared RAM then the first
| write, of the low word of PC, is at a fixed time after the interrupt. It is before the acknowledge
| cycle, which has to wait for the E clock. With level6 set the other levels have to wait.
    .globl  probe_stop
probe_stop:
    move.l  4(%sp), %d0
    move.l  8(%sp), %d1
    movem.l %a2, -(%sp)
    movea.l %sp, %a2
    movea.l %d0, %sp
    tst.l   %d1
    bne.s   0f
    stop    #0x2000
    bra.s   1f
0:  stop    #0x2500
1:  movea.l %a2, %sp
    move.w  #0x2000, %sr
    movem.l (%sp)+, %a2
    rts

| void probe_ctrl(uint32_t value)
|
| Write to the control register, right after an even byte write to the shared RAM
    .globl  probe_ctrl
probe_ctrl:
    move.l  4(%sp), %d0
    lea     SHARED, %a0
    lea     CTRL, %a1
    move.b  %d0, (%a0)
    move.w  %d0, (%a1)
    rts

| void probe_reset()
|
| The reset instruction, with a shared RAM write before and after it
    .globl  probe_reset
probe_reset:
    lea     SHARED, %a0
    move.b  %d0, (%a0)
    reset
    move.b  %d0, 1(%a0)
    rts

| void probe_window(volatile uint16_t *addr, uint32_t values, uint32_t delay, uint32_t length)
|
| Wait for level 6, write the upper word of values after delay and the lower one length after that.
| Delays are in units of 18 clocks. The first write has to be before the next level 6.
    .globl  probe_window
probe_window:
    movem.l %d2-%d3, -(%sp)
    movea.l 12(%sp), %a0
    move.l  16(%sp), %d0
    move.l  20(%sp), %d1
    move.l  24(%sp), %d2
    move.w  %d0, %d3
    swap    %d0
    stop    #0x2500
    move.w  #0x2700, %sr
0:  subq.l  #1, %d1
    bne.s   0b
    move.w  %d0, (%a0)
1:  subq.l  #1, %d2
    bne.s   1b
    move.w  %d3, (%a0)
    move.w  #0x2000, %sr
    movem.l (%sp)+, %d2-%d3
    rts

| void probe_multi(const void *table, uint32_t count, uint32_t delay, uint32_t gap, uint32_t fine)
|
| Wait for level 6 and write count words, the first one after delay and then one every gap. The table has
| an address and a word for each. Delays are in units of 18 clocks, gap has about 50 clocks more and 4 for
| each of fine, which is up to 15.
    .globl  probe_multi
probe_multi:
    movem.l %d2-%d3/%a2, -(%sp)
    movea.l 16(%sp), %a1
    move.l  20(%sp), %d0
    move.l  24(%sp), %d1
    move.l  28(%sp), %d2
    move.l  32(%sp), %d3
    add.w   %d3, %d3
    lea     4f(%pc), %a2
    suba.w  %d3, %a2
    stop    #0x2500
    move.w  #0x2700, %sr
0:  subq.l  #1, %d1
    bne.s   0b
1:  movea.l (%a1)+, %a0
    move.w  (%a1)+, (%a0)
    move.l  %d2, %d1
2:  subq.l  #1, %d1
    bne.s   2b
    jmp     (%a2)
    .rept   15
    nop
    .endr
4:  subq.l  #1, %d0
    bne.s   1b
    move.w  #0x2000, %sr
    movem.l (%sp)+, %d2-%d3/%a2
    rts
