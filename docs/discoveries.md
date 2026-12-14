# Discoveries

Things learned about the Taito Z hardware that are not documented elsewhere.
Each item says how it is known:

- **Traced**: continuity checked on a real board
- **PAL**: from the equations in the PAL dumps
- **Measured**: by a test program running on a real board
- **Code**: from the game's program or from running it in MAME
- **Inferred**: fits the evidence but has not been checked

## S.C.I. (Chase HQ 2)

CPU board K1100490A J1100209A.

### Shared RAM and the TC0170ABT

The two 68000s share 16KB of RAM. It is a pair of ordinary 6264s, not dual port
RAM. The TC0170ABT sits between the RAM and both CPUs and arbitrates each access,
making a CPU wait by holding off its DTACK. MAME lists this chip as part of the
motion object hardware, or as unknown, which is wrong for this board.

```
Main 68000 -- addr/data --+                +-- IC19 (6264)
      IC25.15 --> pin 94 -+                |
      IC22.14 <-- pin 90 -+-- TC0170ABT ---+
       IC2.18 --> pin 95 -+                |
       IC3.17 <-- pin 18 -+                +-- IC20 (6264)
 Sub 68000 -- addr/data --+
```

TC0170ABT pins found so far. All of these are active low.

| Pin | Dir | Signal                 | Connects to           | Source |
|-----|-----|------------------------|-----------------------|--------|
| 18  | out | Sub CPU DTACK          | IC3 (C09-22) pin 17   | Traced |
| 90  | out | Main CPU DTACK         | IC22 (C09-24) pin 14  | Traced |
| 94  | in  | Main CPU shared select | IC25 (C09-25) pin 15  | Traced |
| 95  | in  | Sub CPU shared select  | IC2 (C09-21) pin 18   | Traced |

The connections are traced, the signal names and directions come from the PAL
equations.

The address and data lines of IC19 and IC20 go to the TC0170ABT, and so do the
address and data lines of both CPUs, on separate pins (traced, but not pin by
pin). The CPU buses are never joined, so a CPU only has to wait when both want the
RAM at the same time.

The RAM and the clock, checked with a meter:

- Pin 27 (write enable) of IC19 and IC20 are not connected to each other, so each byte has its
  own write enable.
- Pin 22 (output enable) is grounded, so a read is chip enable low with write enable high.
- Both 68000s have the same clock, pin 15 of each is connected.

- IC19 is the even byte (D8-D15) and IC20 the odd byte (D0-D7), from which write enable each byte
  write uses.

#### Arbitration and wait states

Measured with a logic analyzer at 250 MS/s, see below. The rule fits 254774 of the 254784 accesses
that were checked, and the other 10 are at the ends of the captures where it could not be applied.

**Both 68000s run at 12 MHz**, not at 16 MHz as in MAME (clock measured at IC27 pin 15, and the main
CPU does 0.75 times as many loops per frame as in MAME).

With each event given the number of the clock period that it is in, from one falling edge of the
clock to the next:

    DTACK period = max(period of its own select, period in which the other select goes high) + 2

- An access is never interrupted. The other CPU waits until the select of the first one is high,
  and then gets its DTACK two clocks later, just like a new access.
- If both select it in the same period the main CPU goes first, 2388 of 2388 times. That was with
  the sub CPU's select going low 4 to 8 ns before the main CPU's, so it is a fixed priority.
- There is no other priority. When both use it all the time they alternate, because the 68000 has its
  select high between two accesses for long enough for the other one to get in.
- Reads, writes and byte writes are the same, and which clock period it is does not matter.

DTACK goes low 64-72 ns after the falling edge of the clock, 11-19 ns before the falling edge
where the 68000 samples it. There is still a PAL in between, and the two CPUs do not get the same
number of wait states from it:

| CPU  | Select is low | Wait states without a collision |
|------|---------------|---------------------------------|
| Main | 3.5 clocks    | 1, sometimes 2                  |
| Sub  | 4.5 clocks    | 2                               |

The main CPU only just makes it: 10% of its accesses in the captures had one more wait state. The
amount changed from one run to the next. That could be different on other boards, and the probes add
some load. For the core 1 for the main CPU and 2 for the sub CPU is a good choice.

With a collision, the wait states of the CPU that comes second depend on how much later it was:

| Second CPU selects after | Main waits for sub | Sub waits for main |
|--------------------------|--------------------|--------------------|
| 0 clocks                 | Never happens      | 6                  |
| 1 clock                  | 5                  | 5                  |
| 2 clocks                 | 4                  | 4                  |
| 3 clocks                 | 3                  | 3                  |
| 4 clocks                 | 2                  | No collision       |

One more when the main CPU has the extra wait state from above.

RAM signals, as seen at IC19 and IC20:

- The address changes about 24 ns after the select, when the RAM is free.
- Chip enable goes low 12 ns before DTACK and high 16 ns after the select goes high.
- Write enable goes low one clock after DTACK and high 8-12 ns after the select goes high. It is low
  for 48 ns for the main CPU and 132 ns for the sub CPU.
- So a write always ends with the CPU's own bus cycle. Nothing is written after the CPU is released.

#### Measuring the timing

The TC0170ABT is hard to probe. These are easier places for the same signals:

| Channel | Signal                                 | Probe at             |
|---------|----------------------------------------|----------------------|
| 0       | Sub CPU shared DTACK                   | IC3 pin 17           |
| 1       | Sub CPU shared select                  | IC2 pin 18           |
| 4       | RAM address, high: sub CPU has the RAM | IC19 pin 10          |
| 5       | CPU clock                              | IC27 pin 15, a 68000 |
| 6       | RAM write enable                       | IC19 pin 27          |
| 7       | RAM chip enable                        | IC19 pin 20          |
| 8       | RAM write enable                       | IC20 pin 27          |
| 9       | Main CPU shared DTACK                  | IC22 pin 14          |
| 10      | Main CPU shared select                 | IC25 pin 15          |

The channel numbers are how the logic analyzer is connected, 2 and 3 are not used.

On bench-pc the analyzer is a DSLogic U3Pro32, used with `dsl-capture` from DSView. 250 MS/s works
for these 9 channels, 500 MS/s does not because of the limit on USB memory. Device 0 is the demo.

There are two test pages in `testroms`, which also work if the shared RAM has faulty data bits:

- `shared_timing` is for the capture. Each CPU repeats one kind of access, the main CPU only
  at the first word of the RAM and the sub CPU only at the last, so every address line shows who
  has the RAM. The time between the accesses differs, so the two meet at many offsets in one
  capture. Button 1 changes the main CPU's access and button 2 the sub CPU's, or the host sends
  both as digits, like `12` and a newline.
- `shared_waits` shows the average wait states of the main CPU, with nothing connected.

| Digit | Access                             |
|-------|------------------------------------|
| 0     | None                               |
| 1     | Read word                          |
| 2     | Write word                         |
| 3     | Write even byte                    |
| 4     | Write odd byte                     |
| 5     | `MOVEM` read, 9 words in a row     |
| 6     | `MOVEM` write, 8 words in a row    |

In the two `MOVEM` modes the lowest address lines change during the burst.

The core's version of the chip is `rtl/tc0170abt.sv`. `make` in `sim/tc0170abt` checks it against a
part of these captures, and with two 68000s that use the shared RAM at the same time. All of the
captures (265110 accesses) gave the same DTACK and write enable periods as the board.

Not known, and not needed for the game: what happens during a `TAS`, where the select stays low for
the read and the write. The core keeps the RAM for both and has no wait states for the write.

#### How the game uses it

There is no software arbitration (code):

- There are no locks or requests for ownership. `tas` is not used.
- The main CPU keeps its global variable pointer (A5) at `108000`, the start of
  shared RAM, and uses it all the time.
- The main CPU writes a command word to `108000`, 0 or -1, which the sub CPU reads
  in its vblank interrupt. Other values are exchanged by just writing them.
- In the first 7200 frames of attract mode the main CPU averaged 612 shared RAM
  accesses per frame and the sub CPU 165. Both used it in 5101 of the frames.

Nothing was found that relies on several accesses being locked together, so
arbitrating each bus cycle should be enough for the core.

### Address decoding and DTACK

From the PAL equations. Pin functions were worked out by matching the equations to
the memory map. Selects are active low.

| PAL          | Output | Function                                              |
|--------------|--------|-------------------------------------------------------|
| IC25, C09-25 | 18     | Main RAM select, `100000-107fff`                      |
| IC25, C09-25 | 15     | Shared RAM select, `108000-10ffff`                    |
| IC2, C09-21  | 18     | Sub CPU shared RAM select, `208000-20bfff`            |
| IC22, C09-24 | 15     | Main CPU DTACK, low if pin 1, 11, 14, 18 or 23 is low |
| IC3, C09-22  | 15     | Sub CPU DTACK, low if pin 16, 17 or 18 is low         |

Both DTACK outputs also have a term that does not use these inputs: IC22 for
accesses to `fxxxxx`, and IC3 for the sub CPU's ROM and probably its local RAM.

IC22 pin 15 was also identified as the main CPU's DTACK in a
[repair log](https://www.arcade-projects.com/threads/fixing-a-chase-hq-s-c-i-pcb-taito-z-system.25695/).
On that board IC22 pin 11 was shorted to ground, which held DTACK low and stopped
the board from booting.

The full equations are in [S.C.I. PAL equations](#sci-pal-equations). They can be
printed with MAME's jedutil and the files in `sci.zip`:

    jedutil -view c09-25_pal20l8b.ic25 PAL20L8

### Main CPU RAM map

MAME has 64KB of RAM at `100000-10ffff`. The board appears to have half of that.

| Address         | MAME   | Board                                   |
|-----------------|--------|-----------------------------------------|
| `100000-103fff` | RAM    | Main RAM, probably IC36 and IC39        |
| `104000-107fff` | RAM    | Probably a mirror of main RAM           |
| `108000-10bfff` | Shared | Shared RAM, IC19 and IC20               |
| `10c000-10ffff` | RAM    | Probably a mirror of shared RAM         |

This is inferred from:

- IC25 does not separate either pair of 16KB blocks (PAL).
- The game's power on test only covers `100000-103ffd` and `108000-10bfff`, and the
  game did not access the other two blocks in 7200 frames of attract mode (code).
- There are only nine 6264s in MAME's drawing of the CPU board. The repair log
  above lists IC19, IC20, IC36 and IC39 as the main CPU's RAM.

The RAM test in `testroms/ramtest` only tests the two of these blocks that the game
uses, because testing across a mirror would report good RAM as bad.

### Road RAM

The sub CPU writes the TC0150ROD's road RAM at `a00000-a01fff`. The game only ever
writes whole words to it and never reads it, checked over 90 seconds of attract
mode (code). The sub CPU can read it back though: the RAM test's `ROAD` area passes
on a real board (hardware). That covers `a00000-a01ffd`, the control word at
`a01ffe` was not tested.

### Still to find out

- Whether main CPU A14 (68000 pin 42) reaches the TC0170ABT. If it does not then
  `10c000-10ffff` is a mirror.
- Whether IC25 pin 18 is the select for IC36 and IC39.
- Which RAM is the even byte, for the RAMs that are not shared.
- The rest of the TC0170ABT pinout, including its clock.
- Where bit 0 of the control register, the sub CPU's reset, is stored. It could be in the TC0170ABT
  or in a separate latch. The way to find out is to follow pins 17 (HALT) and 18 (RESET) of the sub
  68000 back. Also whether the sub CPU is in reset after power on.

## S.C.I. PAL equations

From the PAL dumps in `sci.zip`. There is no original source, the equations are
from MAME's jedutil with the signal names added. Every output is active low and
always enabled.

`!` is NOT, `&` is AND and `#` is OR. Names that start with `n` are active low, so
`!nAS` means that the address strobe is active.

Where the names come from:

- **Traced**: the connection was checked on a real board
- **Determined**: the only choice that fits the memory map or the equations
- **Guess**: plausible, but has not been checked

### IC25, C09-25 (PAL20L8): main CPU address decoder

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | RW | Guess | High for reads, only used for ROM |
| 2 | nAS | Guess | Needed by every output |
| 5 | A23 | Determined |  |
| 6 | A22 | Determined |  |
| 7 | A21 | Determined |  |
| 8 | A20 | Determined |  |
| 9 | A19 | Determined |  |
| 10 | A18 | Determined | Splits the two pairs of ROMs |
| 11 | A17 | Guess | Could be swapped with A16 |
| 13 | A16 | Guess | Could be swapped with A17 |
| 14 | A15 | Determined | Splits main and shared RAM |
| 23 | nIACK | Guess | From IC26 pin 12 |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nSHARED | Traced | `108000-10ffff`, to TC0170ABT pin 94 |
| 16 | nSCN | Determined | `a00000-a3ffff`, TC0100SCN |
| 18 | nRAM | Determined | `100000-107fff`, main RAM |
| 19 | nSPRITE | Determined | `c00000-c0ffff`, sprite RAM and frame select |
| 20 | nROM0 | Determined | `000000-03ffff`, reads only |
| 21 | nROM1 | Determined | `040000-07ffff`, reads only |
| 22 | nLOCAL | Guess | `0xxxxx`, `2xxxxx`, `4xxxxx` and main RAM. Everything on the CPU board except shared RAM. Use not known |

```
!nSHARED = !nAS & !A23 & !A22 & !A21 & A20 & !A19 & !A18 & !A17 & !A16 & A15 & nIACK

!nSCN = !nAS & A23 & !A22 & A21 & !A20 & !A19 & !A18 & nIACK

!nRAM = !nAS & !A23 & !A22 & !A21 & A20 & !A19 & !A18 & !A17 & !A16 & !A15 & nIACK

!nSPRITE = !nAS & A23 & A22 & !A21 & !A20 & !A19 & !A18 & !A17 & !A16 & nIACK

!nROM0 = RW & !nAS & !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & nIACK

!nROM1 = RW & !nAS & !A23 & !A22 & !A21 & !A20 & !A19 & A18 & nIACK

!nLOCAL = !nAS & !A23 & !A22 & !A21 & A20 & !A19 & !A18 & !A17 & !A16 & !A15 & nIACK
        # !nAS & !A23 & !A22 & !A20 & nIACK
        # !nAS & !A23 & A22 & !A21 & !A20 & nIACK
```

### IC22, C09-24 (PAL20L8): main CPU DTACK and I/O decoder

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | nDTACK_A | Guess | DTACK from an unknown source |
| 2 | nAS | Guess |  |
| 5 | A23 | Determined |  |
| 6 | A22 | Determined |  |
| 7 | A21 | Determined |  |
| 8 | A20 | Determined |  |
| 9 | A19 | Guess | Could be swapped with A18 |
| 10 | A18 | Guess | Could be swapped with A19 |
| 11 | nDTACK_B | Guess | DTACK from an unknown source. Shorted on the board in the repair log |
| 13 | nIACK | Guess | From IC26 pin 12 |
| 14 | nDTACK_SHARED | Traced | From TC0170ABT pin 90 |
| 16 | nEXT_EN | Guess | Allows automatic DTACK for `fxxxxx` |
| 18 | nDTACK_C | Guess | DTACK from an unknown source |
| 23 | nDTACK_D | Guess | DTACK from an unknown source |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nDTACK | Determined | To the main CPU, confirmed by the repair log |
| 17 | nVIDEO | Determined | `800000`, `a00000` and `c00000`, 256KB each. Everything on the video board |
| 19 | nEXT | Determined | `f00000-f3ffff`. Not in MAME, but the game has code that uses bytes in `f000xx` and `f002xx`. Possibly an optional or development board |
| 20 | nCTRL | Determined | `400000-43ffff`, CPU control register and TC0140SYT |
| 21 | nIO | Determined | `200000-23ffff`, TC0220IOC and steering |
| 22 | nPALETTE | Determined | `800000-83ffff`, TC0260DAR |

```
!nDTACK = !nDTACK_C
        # !nDTACK_A
        # !nDTACK_B
        # !nDTACK_SHARED
        # !nDTACK_D
        # !nAS & A23 & A22 & A21 & A20 & nIACK & !nEXT_EN

!nVIDEO = !nAS & A23 & !A21 & !A20 & !A19 & !A18 & nIACK
        # !nAS & A23 & !A22 & !A20 & !A19 & !A18 & nIACK

!nEXT = !nAS & A23 & A22 & A21 & A20 & !A19 & !A18 & nIACK

!nCTRL = !nAS & !A23 & A22 & !A21 & !A20 & !A19 & !A18 & nIACK

!nIO = !nAS & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & nIACK

!nPALETTE = !nAS & A23 & !A22 & !A21 & !A20 & !A19 & !A18 & nIACK
```

### IC26, C09-26 (PAL16L8): main CPU interrupt acknowledge

The two halves of this PAL are unrelated. Pins 9, 11, 18 and 19 are just an AND gate and a buffer.

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | FC0 | Guess | FC0-FC2 could be in any order |
| 2 | FC1 | Guess |  |
| 3 | FC2 | Guess |  |
| 4 | RW | Guess |  |
| 5 | nAS | Guess |  |
| 6 | A1 | Guess |  |
| 7 | A2 | Guess | Selects between the two levels that the game uses, 4 and 6 |
| 8 | A3 | Guess |  |
| 9 | IN9 | Guess | Not known |
| 11 | IN11 | Guess | Not known |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 12 | nIACK | Determined | Low when FC0-FC2 are all high |
| 15 | nVPA | Guess | Autovector the interrupt |
| 16 | nIACK6 | Guess | Clears the level 6 interrupt |
| 17 | nIACK4 | Guess | Clears the level 4 interrupt |
| 18 | OUT18 | Guess | IN9 AND IN11 |
| 19 | OUT19 | Guess | Buffered copy of IN11 |

```
!nIACK = FC0 & FC1 & FC2

!nVPA = FC0 & FC1 & FC2 & RW & !nAS

!nIACK6 = FC0 & FC1 & FC2 & RW & !nAS & !A1 & A2 & A3

!nIACK4 = FC0 & FC1 & FC2 & RW & !nAS & !A1 & !A2 & A3

!OUT18 = !IN11
       # !IN9

!OUT19 = !IN11
```

### IC2, C09-21 (PAL20L8): sub CPU address decoder

Every select is also blocked during an interrupt acknowledge, which is why they have three terms.

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | FC0 | Guess | FC0-FC2 could be in any order |
| 2 | A14 | Determined |  |
| 3 | A15 | Determined | Splits local and shared RAM |
| 4 | A23 | Determined |  |
| 5 | A22 | Guess | Pins 5, 7, 8, 9 and 11 are always low, so they could be in any order |
| 6 | A21 | Determined |  |
| 7 | A20 | Guess |  |
| 8 | A19 | Guess |  |
| 9 | A18 | Guess | Could be A17, one of A17-A20 is not connected |
| 10 | A16 | Guess | Not used for ROM, which is 128KB |
| 11 | nAS | Guess |  |
| 13 | FC1 | Guess |  |
| 14 | FC2 | Guess |  |
| 23 | RW | Guess | High for reads, only used for ROM |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nIACK | Determined | Low when FC0-FC2 are all high |
| 16 | nRAM0 | Determined | `200000-203fff`, local RAM |
| 18 | nSHARED | Traced | `208000-20bfff`, to TC0170ABT pin 95 |
| 19 | nROAD | Determined | `a00000`, TC0150ROD |
| 20 | nRAM1 | Determined | The same as nRAM0, possibly one for each 6264 |
| 21 | nROM | Determined | `000000-01ffff`, reads only |

```
!nIACK = FC0 & FC1 & FC2

!nRAM0 = !FC0 & !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS
       # !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC1
       # !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC2

!nSHARED = !FC0 & !A14 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS
         # !A14 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC1
         # !A14 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC2

!nROAD = !FC0 & A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS
       # A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC1
       # A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC2

!nRAM1 = !FC0 & !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS
       # !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC1
       # !A14 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A16 & !nAS & !FC2

!nROM = !FC0 & !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & RW
      # !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & !FC1 & RW
      # !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & !FC2 & RW
```

### IC3, C09-22 (PAL16L8): sub CPU DTACK

ADDR_A to ADDR_D have to be low for ROM, and probably for local RAM too. Which lines they are is not known.

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | nIACK | Guess | From IC2 pin 15 |
| 2 | ADDR_A | Guess | Address line, always low for an automatic DTACK |
| 3 | ADDR_B | Guess | Same |
| 4 | ADDR_C | Guess | Same |
| 5 | ADDR_D | Guess | Same |
| 9 | nAS | Guess |  |
| 14 | RW | Guess |  |
| 16 | nDTACK_A | Guess | DTACK from an unknown source, perhaps the TC0150ROD |
| 17 | nDTACK_SHARED | Traced | From TC0170ABT pin 18 |
| 18 | nDTACK_B | Guess | DTACK from an unknown source |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nDTACK | Guess | To the sub CPU |
| 19 | nVPA | Guess | Autovector the interrupt |

```
!nDTACK = !nDTACK_SHARED
        # !nDTACK_A
        # !nDTACK_B
        # nIACK & !ADDR_A & !ADDR_B & !ADDR_C & !ADDR_D & !nAS

!nVPA = !nIACK & !nAS & RW
```

### IC67, C09-19 (PAL16L8): video board, sprite section

The signals on this one have not been worked out, so the equations use pin numbers.
It is next to the TC0380BSH. Pins 16 and 17, 18 and 19 are pairs that only differ in
using pin 4 or pin 3, so those two inputs could be the upper and lower data strobes
and the outputs could be byte write enables. Pin 1 would then be a chip select.

```
!P12 = !P1 & !P2 & P3 & P5

!P13 = P3 & P4

!P15 = !P1 & P5
     # !P1 & !P6

!P16 = !P1 & !P2 & !P4 & !P5 & P6 & !P11 & !P14

!P17 = !P1 & !P2 & !P3 & !P5 & P6 & !P11 & !P14

!P18 = !P1 & P2 & !P4 & !P5

!P19 = !P1 & P2 & !P3 & !P5
```
