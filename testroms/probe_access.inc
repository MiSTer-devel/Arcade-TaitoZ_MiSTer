| Accesses for the bus_probe page, used by both CPUs. See pages/bus_probe.c
|
| Each access is between two writes to the shared RAM, an even byte before it and an odd byte after.
| From the end of the first write to the start of the second one, the CPU does one fetch for the
| write instruction, plus the bus cycles that are listed here.
|
| %a0 is the address and %d3 the data. %a1 is an even byte in shared RAM and %a2 an odd one.

    .equ PROBE_KINDS,   9

    .macro PROBE_ACCESS kind
    .if \kind == 1
    nop                         | 2 fetches
    nop
    .elseif \kind == 2
    move.w  (%a0), %d1          | read, fetch
    .elseif \kind == 3
    move.w  %d3, (%a0)          | write, fetch
    .elseif \kind == 4
    move.b  %d3, (%a0)          | write, fetch
    .elseif \kind == 5
    move.b  (%a0), %d1          | read, fetch
    .elseif \kind == 6
    move.l  (%a0), %d1          | 2 reads, fetch
    .elseif \kind == 7
    move.l  %d3, (%a0)          | 2 writes, fetch
    .elseif \kind == 8
    move.w  (%a0), (%a0)        | read, write, fetch
    .endif
    .endm

| One access and its markers. The time until the next one changes, so that all of this starts at every
| possible offset to anything else on the board.
    .macro PROBE kind, shift
    move.b  %d2, (%a1)
    PROBE_ACCESS \kind
    move.b  %d2, (%a2)
    lsl.l   #\shift, %d0
    .endm
