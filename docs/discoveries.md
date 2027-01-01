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

The channel numbers are how the logic analyzer is connected, 2 is not used. Channel 3 is the sub
CPU's reset, at pin 18 of the 68000.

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
| 7     | `TAS` of the even byte             |

In the two `MOVEM` modes the lowest address lines change during the burst.

The core's version of the chip is `rtl/tc0170abt.sv`. `make` in `sim/tc0170abt` checks it against a
part of these captures, and with two 68000s that use the shared RAM at the same time. All of the
captures (265110 accesses) gave the same DTACK and write enable periods as the board.

#### Results of `shared_waits`

Average wait states of the main CPU for each access, without probes on the board. A `MOVEM` is the
total for its 9 or 8 words. The main CPU's RAM gives 0 for all of them.

| Sub CPU does  | Run            | Word or byte | `MOVEM` read | `MOVEM` write | `TAS` |
|---------------|----------------|--------------|--------------|---------------|-------|
| Nothing       | 2026-12-13     | 1.00         | 8.95, 9.74   | 7.94          |       |
| Nothing       | 2026-12-21     | 1.00         | 8.95, 8.97   | 7.94, 7.95    | 1.01  |
| Read word     | 2026-12-13     | 1.24         | 12.03, 12.36 | 10.67         |       |
| Read word     | 2026-12-21     | 1.08         | 11.20, 11.22 | 9.78, 9.80    | 1.17  |
| Write word    | 2026-12-13     | 1.24         | 12.03, 12.20 | 10.67         |       |
| Write word    | 2026-12-21     | 1.08         | 11.20, 11.22 | 9.78, 9.80    | 1.17  |
| `MOVEM` read  | 2026-12-13     | 1.68         | 26.14, 26.59 | 22.87         |       |
| `MOVEM` read  | 2026-12-21     | 1.40         | 20.44, 20.47 | 17.56, 17.58  | 1.53  |
| `MOVEM` write | 2026-12-13     | 1.89         | 26.37, 27.73 | 22.29         |       |
| `MOVEM` write | 2026-12-21     | 1.48         | 19.85, 19.87 | 17.56, 17.58  | 1.27  |

- Each run was done twice, both values are given where they differ.
- Read word, write word, write even byte and write odd byte by the main CPU always gave the same
  value.
- Between the two runs the shared RAM chips were replaced, because the odd byte (IC20) had failed.
  The access loop of the test and the sub CPU's program were also changed, when `TAS` was added. So
  the rows where the sub CPU does something can not be compared between the runs: how often the
  CPUs meet depends on the length of the loops. With the sub CPU doing nothing the result is the
  same.

#### TAS

A `TAS` keeps the select low for its read and its write. The TC0170ABT treats it as one long access
(measured, 174542 of them from both CPUs, alone and against reads, writes, `MOVEM` and `TAS`):

- DTACK goes low once, by the same rule as for other accesses, and stays low until the end. There are
  no wait states for the write.
- The other CPU has to wait until the write is finished, so a `TAS` works as a lock between the CPUs.
- Write enable goes low when the data strobe of the write does.

The core's version gave the same result for all 559428 accesses in these captures.

In these captures 40 to 50% of the main CPU's accesses had the extra wait state, not the 10% from
before. The only known change is that another probe was connected, to the sub CPU's reset.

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
| IC2, C09-21  | 18     | Sub CPU shared RAM select, `208000-20ffff`            |
| IC22, C09-24 | 15     | Main CPU DTACK, low if pin 1, 11, 14, 18 or 23 is low |
| IC3, C09-22  | 15     | Sub CPU DTACK, low if pin 16, 17 or 18 is low         |

Both DTACK outputs also have a term that does not use these inputs: IC22 for
accesses to `fxxxxx`, and IC3 for `000000-0fffff` on the sub CPU, which has its ROM.

IC22 pin 15 was also identified as the main CPU's DTACK in a
[repair log](https://www.arcade-projects.com/threads/fixing-a-chase-hq-s-c-i-pcb-taito-z-system.25695/).
On that board IC22 pin 11 was shorted to ground, which held DTACK low and stopped
the board from booting.

The full equations are in [S.C.I. PAL equations](#sci-pal-equations). They can be
printed with MAME's jedutil and the files in `sci.zip`:

    jedutil -view c09-25_pal20l8b.ic25 PAL20L8

### Wait states

Measured with the `bus_probe` page in `testroms` and `util/bus_probe.py`. The CPU repeats an access
between two writes to the shared RAM, which show up on the logic analyzer, so only the probes from
the table above are needed. About 70000 accesses of each kind.

| CPU  | Area                                                   | Wait states                |
|------|--------------------------------------------------------|----------------------------|
| Main | ROM, main RAM                                          | 0                          |
| Main | TC0220IOC, steering, control register, TC0140SYT       | 0                          |
| Main | `090000`, `240000`, `440000`, where there is no device | 0                          |
| Main | Sprite control, `c08000`                               | 0                          |
| Main | TC0100SCN registers, `a20000`                          | Read 0, write 1            |
| Main | Palette                                                | Read 2-3, write 3-4        |
| Main | TC0100SCN RAM                                          | 3-15, average 7.9          |
| Main | Sprite RAM                                             | 2-9, writes 3-10           |
| Sub  | ROM, local RAM, `080000`                               | 0                          |
| Sub  | Road RAM and its control word                          | 1-9, writes 2-10           |
| Both | Shared RAM                                             | See the TC0170ABT above    |

Byte and word accesses are the same. A long access is two separate ones.

The video areas with more than one value do not have random wait states. Each chip gives DTACK at fixed times, and
the CPU waits for the next one that is far enough away. Times are in pixels of 149.9 ns, 424 to a line:

| Area          | DTACK can come                                                          | Shortest time from the select |
|---------------|-------------------------------------------------------------------------|------|
| Palette       | Every pixel                                                             | 1.3  |
| TC0100SCN RAM | Once every 8 pixels                                                     | 2.0  |
| Sprite RAM    | Every 2 pixels, but for 320 pixels of each line only 3 of every 4 times | 1.5  |
| Road RAM      | Every 4 pixels, but every pixel for about 16 pixels of each line        | 1.3  |

- The time is from the select to when the CPU can see DTACK, so it has the setup time of the 68000 in
  it. For writes it is one CPU clock (0.55 pixels) more, except for the TC0100SCN. That fits chips that
  start on the data strobe, which is one clock later for writes, and a TC0100SCN that starts on the
  select.
- It is the same on every line of the frame. There is no free access during vertical blank.
- For the TC0100SCN it is the same for tilemap, text, character and row scroll RAM, and at `a1f000`
  where there is no RAM.
- Where the times are in a line, in pixels after the vblank interrupt as the CPU sees it (good to about
  half a pixel): TC0100SCN 6.6, 14.6 and so on. Sprite RAM 1.3, 3.3 and so on, without 51.3, 59.3
  up to 363.3. Road RAM 13.1, 17.1 up to 417.1, and all of the pixels from there to 10 in the next
  line.
- For the road RAM the slots were later seen on the RAM's pins: every 4th pixel, and each of 17 pixels
  at the start of the line. See "How the road RAM is read and shared".

**The number of sprites makes no difference** to the sprite RAM. The wait states and the times in a
line were the same with empty lists, 64 sprites, and 512 full size sprites: all over the screen, all on
the same lines, or all at the same place. That was for reads and writes of the list that is shown, and
reads of another list.

The other areas were only measured with little on the screen: text, no sprites, and an empty road.

### Interrupts and frame timing

Also measured with `bus_probe`. Both CPUs wait with `STOP`, with their stack in the shared RAM, so
that the first thing an interrupt does is a write that can be seen. It is before the interrupt
acknowledge, so it does not depend on the E clock.

- A frame is 16651.0 us (60.057 Hz), or 199812 clocks of the CPUs. That is 424 x 262 pixels with a pixel
  clock of 26.686 MHz / 4. The wait states above repeat every 424 pixels.
- The CPU clock has its own crystal, its phase to the pixels is different all the time.
- The level 4 interrupt is at the same time on both CPUs: within 1 clock in 56 of 60 frames, and 3 or 4
  clocks apart in the others, which can come from how `STOP` sees an interrupt.
- **Level 6 on the main CPU is 29 clocks after level 4**, every second frame. That is 2.4 us or 16
  pixels. MAME has it 12.5 ms after level 4, in the second half of the frame. It comes while the CPU is still starting the level 4 interrupt, so the
  level 6 handler runs first, before the first instruction of the one for level 4.
- The number of sprites does not change that. The average was 28.5 to 28.7 clocks with empty lists, 64
  sprites and 512 full size sprites in three layouts, about 90 level 6 interrupts each, and always
  every second frame. So level 6 does not wait for the sprites to be drawn.
- Nothing written to the sprite control register changes it either: values `0000` to `ffff`, the same
  value all the time or a new one every frame or every second frame, and `ffff` at eight other addresses in
  `c08002-c0f000`.

Level 6 marks the sprite hardware's two frame cycle, see below.

### RAM map and mirrors

Measured with the `ram_mirror` page in `testroms`. MAME has 64KB of RAM at
`100000-10ffff` on the main CPU, the board has half of that.

| CPU  | RAM     | Address         | Repeats                                              |
|------|---------|-----------------|------------------------------------------------------|
| Main | Main    | `100000-103fff` | At `104000`                                          |
| Main | Shared  | `108000-10bfff` | At `10c000`                                          |
| Main | Sprite  | `c00000-c03fff` | At `c04000`. `c0f000` is not RAM and reads `ffff`    |
| Main | Palette | `800000-801fff` | At `802000`, `804000`, `810000` and `820000`         |
| Main | SCN     | `a00000-a0ffff` | No RAM at `a1f000`, which reads the last value on the bus |
| Sub  | Local   | `200000-203fff` | At `204000`                                          |
| Sub  | Shared  | `208000-20bfff` | At `20c000`                                          |
| Sub  | Road    | `a00000-a01fff` | At `a02000`, `a04000`, `a08000` and `a10000`         |
| Sub  | ROM     | `000000-01ffff` | At `020000`                                          |

Each address line was tested separately, for a 2KB piece of each RAM (ROM: 96
bytes), so the other combinations are inferred. A write to `10d000` by the main CPU
was also seen by the sub CPU at `209000`.

The sub CPU hangs when it uses an address that is not decoded, because there is no
DTACK. That happened for RAM with any one of A16-A20 high, and for shared and road
RAM with A17 high. `040000` did not hang but does not have the ROM's data.

The RAM test in `testroms/ramtest` does not test the mirrors, because testing across
one would report good RAM as bad.

### Control of the sub CPU

Measured with the `sub_control` page in `testroms`. The only control that was found is
bit 0 of the main CPU's control register at `400000`:

- 0 holds the sub CPU in reset, 1 lets it run. The main CPU can still use the shared
  RAM while the sub CPU is in reset.
- Bits 1 to 7 do nothing to the sub CPU. Each was inverted for 20 frames and then
  toggled 200 times. It ran at the same speed and got no extra interrupts.
- A byte write to `400000` also changes bit 0, so the register ignores the data
  strobes. The 68000 puts the same byte on both halves of the bus.
- The register repeats somewhere in `400002-40001f`. These were not tested one by one.
- **The sub CPU stays in reset after a board reset** until the main CPU writes a 1. It made no
  difference what bit 0 was before that. After power on it is most likely the same (inferred).
- The sub 68000's RESET pin changes at the end of the write cycle, when the strobes go high. This and
  the reset after a board reset fit an ordinary latch with a clear input, like a 74HC273, that is
  clocked by the end of the write (inferred).
- The sub CPU's first access to shared RAM is 76 clocks after its reset goes high. That is with its
  first instructions being `move #,sr`, `move.w #,d0` and `cmpi.w #,(xxx).l`.
- When the reset comes during an access to the shared RAM, the select goes away within 3 clocks. The main
  CPU can carry on using the RAM.
- The board holds both CPUs in reset for about 1 second after its reset input is released.
- The `reset` instruction on either CPU does not restart the sub CPU, and does not
  change bit 0 of the register.

**The TC0170ABT does not raise interrupts for shared RAM accesses.** Both CPUs read and
wrote every word and byte of the shared RAM, and the main CPU its mirror too, with all
interrupt levels enabled on both. Neither got anything other than its normal
interrupts. This would have found a mailbox address, like the ones in some dual port
RAMs, but not one that needs a particular value or sequence. Values written by the main
CPU were `ffff`, `00`, `55` and the original data.

The normal interrupts are level 4 once per frame on both CPUs, and on the main CPU also
level 6 every second frame. Level 6 does not depend on the sub CPU, it carries on while
that is in reset.

### Road RAM

The sub CPU writes the TC0150ROD's road RAM at `a00000-a01fff`. The game only ever
writes whole words to it and never reads it, checked over 90 seconds of attract
mode (code). The sub CPU can read it back though: the RAM test's `ROAD` area passes
on a real board (measured). That covers `a00000-a01ffd`, the control word at
`a01ffe` was not tested.

The RAM is shared in time slots: the chip reads it all the time and leaves one pixel in 4 to the
sub CPU. See "How the road RAM is read and shared" under the TC0150ROD.

### What responds on the bus

Measured with the `bus_scan` page in `testroms` and `util/bus_scan.py`, which read the
first word of every 64KB on both CPUs, then every 4KB of the areas that the PALs decode
for the main CPU. Two runs gave the same results.

| CPU  | Address                                  | Result                                         |
|------|------------------------------------------|------------------------------------------------|
| Main | `080000-0fffff`                          | DTACK, but nothing drives the bus              |
| Main | `200000-23ffff`                          | TC0220IOC and steering, D0-D7 only             |
| Main | `240000-2fffff`                          | DTACK, but nothing drives the bus              |
| Main | `400000-41ffff`                          | Control register, cannot be read               |
| Main | `420000-43ffff`                          | TC0140SYT, D0-D3 only                          |
| Main | `440000-4fffff`                          | DTACK, but nothing drives the bus              |
| Main | `800000-83ffff`                          | Palette                                        |
| Main | `a00000-a1ffff`, `a20000-a2000f`         | TC0100SCN                                      |
| Main | `c00000-c07fff`                          | Sprite RAM                                     |
| Main | `c08000-c0ffff`                          | DTACK, always reads `ffff`                     |
| Sub  | `040000-0fffff`                          | DTACK, but nothing drives the bus              |

ROM, RAM and the road are in the RAM map above. A CPU hangs on everything else that was
read, because there is no DTACK. That includes `c10000-c3ffff`, which the PALs decode for
the video board, and the motor board at `f00000-f3ffff`.

The main CPU stayed hung for a minute, so the watchdog does not reset it, or takes longer
than that.

#### The other custom chips

There is no sign that the CPU can read the TC0370MSO, TC0300FLA, TC0270MOD or
TC0380BSH. They are all on the video board, and the only areas that respond there are the
palette, the TC0100SCN, the sprite RAM and `c08000-c0ffff`. They could still have
registers that can only be written:

- `c08000-c0ffff` is the most likely place. The game only writes the sprite frame at
  `c08000`, as a byte. Whether other addresses there are different registers is not known.
- A read does not show a device that only gives a DTACK for writes.

The game does not access anything that is not in MAME, apart from the motor board. That was
checked by logging both CPUs in MAME for 4 minutes of attract mode and about a minute of
play on the first stage, and by searching the code.

#### Motor board

`f00000` is the interface to the motor board of a moving cabinet (code). Chase H.Q. has
the same at `e00000`, with the same handshake, and MAME has notes on its connector and on
the board, which has its own Z80 and 2KB of RAM.

None of the ROM sets in MAME that were checked use it. The code is in `sci`, `scia` and
`sciu`, but it has to be enabled by the byte at `000305` in the main ROM not being 0. It is
0 in `sci` and `sciu`. `scia` has `ff`, but not the code that checks it. Setting it in MAME
makes the game do this, with bytes on D0-D7:

- Clears `f00001-f007ff`, then waits for `f00203` to be `55`
- Writes `ff` to `f00001`, and does not update the others if it reads back as 0
- Every frame writes `f00003`, `05`, `07`, `09`, `0b`, `11`, `13`, `19`, `1b`, `1d`, `1e`,
  and `f00207`, `209`, `219`
- `f00021` is set to 5-14 for various events, and cleared after a time
- `f00203` is set to `aa` once during startup, after the `55` was received. There is also
  code that clears it, which did not run

### Sprite control register

The game writes one byte to `c08000` at the start of every level 4 interrupt,
and once with 0 during startup. It never reads it, or writes anywhere else in
`c08000-c0ffff` (code, and 2 minutes of attract mode in MAME).

| Bit | Function                                                                      |
|-----|-------------------------------------------------------------------------------|
| 0-1 | Sprite list to show: `c00000`, `c01000`, `c02000` or `c03000`. 4KB each       |
| 2   | Blanks the sprites and the road. The TC0100SCN is not affected                |
| 3-7 | No effect seen                                                                |

Which chip on the S.C.I. video board is the register is not settled. It was first taken to be IC61
(74LS377). IC58 fits better: it is the only 74LS273 on the board, and it is beside the four 74LS157
(IC42-45) that make the address of the sprite RAM, in the same row as IC44. On Double Axle the register
is a 74LS273 (IC61 there, sheet 4 of its schematics) beside the same four 74LS157. IC45 has 3B and 4B on
+5V like Double Axle's IC57, so IC44 would be the one that takes the two list bits, on pins 6 and 10.
None of the pins of IC58 or IC61 are traced in the `pcb/` netlist yet. To check with a meter: IC58 pins
16 and 19 to IC44 pins 6 and 10, and IC58 pin 15 to IC71 pin 15.

On Double Axle:

| Double Axle IC61 | Data | Output goes to | Function |
|---|---|---|---|
| D7, Q7 (pins 17, 16) | `VD0` | 74LS157 that makes A11 of the sprite RAM (`OBA11`) when the hardware reads it | Sprite list, bit 0 |
| D8, Q8 (pins 18, 19) | `VD1` | The same for A12 (`OBA12`) | Sprite list, bit 1 |
| D6, Q6 (pins 14, 15) | `VD2` | `PRI`, A8 of the priority PROM (sheet 15) | See below |
| Clock (pin 11) | | `OBJOUT`, from the PAL next to the sprite RAM | |
| Clear (pin 1) | | `NPRES`, reset | So it is 0 after a reset |

This matches what was measured on S.C.I.: bits 0 and 1 select one of four lists of 4KB, because they
replace A11 and A12 of the sprite RAM for the hardware's own reads. The other five flip-flops are not
connected, so bits 3-7 do nothing.

Bit 2 is called `PRI` but in S.C.I.'s PROM (C09-20) it is not a priority. Every entry with A8 = 1 is 0,
which selects the TC0100SCN for every pixel. That is the blanking of the sprites and the road that was
measured. The rest of the PROM is in "Priority of sprites and the road".

Measured with the `sprite_ctrl` and `sprite_prio` pages in `testroms`, with lists that did
not change and the register written every vblank.

- The register is on D0-D7 and ignores the data strobes. The game's byte write to the even
  address works because the 68000 puts the byte on both halves of the bus. A word write of
  `0400` has no effect, `0004` blanks.
- **It does not change the priority of the layers.** Each bit except bit 2 was set on its own,
  and all of them together, with the sprites (with both values of their priority bit), road, BG0,
  BG1 and FG0 overlapping. Photos of the screen were the same for all of them.
- The game only uses the first two lists, bit 1 is never set.
- MAME shows the wrong list for bit 0, only has two lists, and ignores bit 2.

How the game uses bit 0 is in the next section.

Bit 2 is set by the routine at `0013a0` (`sci`), which also sets the layer disable register
of the TC0100SCN at `a2000c` to 7, turning off all of its layers. The routine at `001396`
clears both, so between them they blank everything. The game does this for 24 to 78 frames
between scenes. MAME shows the car and the road without a sky there. The other bits were
always 0.

### Sprite drawing takes two frames

The sprite hardware works in cycles of two frames, and level 6 is the interrupt for the end of one and
the start of the next. Measured with `bus_probe`, by changing the control register or a sprite's X
position for only a part of each cycle, and looking at the screen with a webcam. Times are from level
6. Where they were calculated from the length of the program's loops they are good to about 20 clocks.

| Time                                       | What happens                                                 |
|--------------------------------------------|--------------------------------------------------------------|
| 0                                          | Level 6, 29 clocks after the vblank interrupt                |
| 3810 clocks, 5 lines                       | The list bits of `c08000` are read, only once in two frames  |
| The same, within 18 clocks                 | The first sprite of that list is read, then the next ones in order |
| Up to about the next level 6, two frames   | Sprites are drawn, the ones that did not fit are missing     |

- An empty entry takes 71 clocks, and a full size sprite (64 x 64) takes 1135 clocks, 95 us. Each entry is
  read when the one before it has been drawn. With 200 full size sprites in front of it, a sprite could
  still be moved 19 ms after level 6.
- 348 full size sprites fit in a cycle. Number 349 was not drawn at all.
- All 512 entries are read. When the list is finished the last one, at `c00ff8`, is read again and again.
  So if it is moved then it shows twice.
- The sprites are drawn into a frame buffer while the previous ones are shown, see the next section.

So a program has 5 lines (318 us) after level 6 to select the list for the next two frames.

#### When changes are visible

Measured with the `q` command of `bus_probe`. Something is changed for a short time in a cycle of 8
frames, and the palette of its layer is only set in one of those frames, so a photo shows what was drawn
in that frame. Frame 0 starts with a level 6, and the changes are made right after the interrupt.

| Change                                      | Made in frames | Visible in frames |
|---------------------------------------------|----------------|-------------------|
| Sprite list, `c08000`                       | 0 and 1        | 2 and 3           |
| BG0 scroll register, `a20000`               | 0              | 0                 |
| BG0 tiles                                   | 0              | 0                 |
| Page of road A, `a01ffe`                    | 0              | 0                 |

- **The sprites have a double frame buffer.** A list is drawn during two frames and is then on the screen for
  the next two. The tilemaps and the road are drawn at 60 Hz as they are shown, without a delay.
- **The flip is automatic**, every second frame at level 6. Sprites that are moved appear without any write to
  `c08000`.
- **No bit of `c08000` stops the flip.** A moved sprite was visible with every value that shows a list: bits
  3-7 one at a time and together, and five values that only use the upper byte. Other addresses were
  not tried for this.
- The priority between the layers is therefore decided when the frame buffer is shown, so it has to store
  the priority bit of each sprite pixel (inferred).

#### How the game uses it

Level 6 is what makes the game run at 30 frames per second (code, `sci`):

- The level 6 handler at `0010c6` sets a flag that it happened (A5 - `69a3`), clears the one that allows a
  new sprite list (A5 - `6b63`), and inverts the list bit (A5 - `69b3`), unless the game is paused.
- The level 4 handler at `001018` starts after that, because level 6 comes before its first instruction
  (measured with the test program's handlers). It writes the list bit to `c08000`, which is well inside
  the 5 lines.
- If there was no level 6 since the last level 4, it sets A5 - `6b63`. So that is 0 in the first frame of a
  cycle and 1 in the second.
- The main loop calls `008152` once per frame. It is a scheduler with 8 tasks: 0-4 run in the first frame and
  5-7 in the second, followed by writing the sprite list at `0022be-0025ca`.

The list that is written is the one that the list bit selects. With the order above that is the list that
the hardware is already using, not the other one, so the new sprites are only drawn when it is selected
again, two cycles later. That follows from the code and the measured times, it was not checked with the
game running on the board.

In MAME level 6 comes between two level 4 interrupts, so the level 4 handler sees the list bit change one
frame later compared to the rest of the cycle. The core has to have level 6 right after level 4.

### Sprite RAM sharing with the TC0370MSO

Measured on 2026-12-21 with 16 probes on the video board, 100 MS/s, and the `bus_probe` page in
`testroms`: idle, and the main CPU repeating a word read or a word write at `c00000`. About 23000
accesses of each. The circuit is the same as on sheets 4 and 5 of the Double Axle video board
schematic. The probes and what they turned out to be:

| Probe         | Signal                                                                  |
|---------------|-------------------------------------------------------------------------|
| IC67 pin 1    | Sprite select from the main board, low for `c00000-c0ffff`              |
| IC67 pin 2    | R/W                                                                     |
| IC67 pin 3    | A data strobe                                                           |
| IC67 pin 11   | The same as SEL                                                         |
| IC67 pin 15   | DTACK                                                                   |
| IC42 pin 1    | SEL, the select of the address mux (LS157). Also IC66 pin 11            |
| IC66 pin 3    | SEL inverted, the clock of the first flip-flop                          |
| IC66 pin 2    | The sprite select again, the D of the first flip-flop                   |
| IC66 pin 5    | Q1, the first flip-flop. Also IC67 pin 14 and IC66 pin 12, the D of the second one |
| IC66 pin 9    | Q2, the second flip-flop. Also IC67 pin 6                               |
| IC66 pin 10   | Preset of the second flip-flop. Low while both data strobes are high, so it is IC67 pin 13 |
| IC46 pin 27   | Write enable of the RAM                                                 |
| IC46 pins 10, 9 | A0 and A1 of the RAM                                                  |
| IC27 pin 5    | 13.343 MHz, two cycles for each pixel                                   |

**SEL decides who has the RAM.** High: the address is the TC0370MSO's. Low: it is the CPU's. It comes
from the TC0370MSO (the netlist has it as `OCNA0`) and it does the same thing on every line, also
during vertical blank and with or without CPU accesses. A line is 424 pixels of 149.9 ns:

| Part of the line | SEL                                                              | Slots for the TC0370MSO |
|------------------|------------------------------------------------------------------|-------------------------|
| 104 pixels       | High for 1 pixel, low for 1 pixel                                | 52                      |
| 320 pixels       | Cycles of 8 pixels: high 1, low 1, high 1, low 1, high 1, low 3  | 120                     |

- In each of its slots the TC0370MSO reads the next word of a sprite: A1 and A0 of the RAM count 0, 1,
  2, 3 and start again, without a break. So a sprite's 4 words are read 43 times in each line.
- Where they are in the line was not measured directly, there was no probe on the sync. It comes from the
  earlier result from the main board, that DTACK is missing once in every 8 pixels of a part of the line.
  Counting pixels from HSYNC, as for the road, SEL is high in every even pixel but 60, 68 and so on up to 372.

**How the CPU gets in.** Both flip-flops of IC66 are held set while both data strobes are high.

1. The first one takes the select at each falling edge of SEL, so Q1 goes low at the first falling
   edge of SEL after the select and a data strobe are low.
2. The low time of SEL that starts there is the CPU's slot. For a write the PAL turns on the write
   buffers (pins 16 and 17: Q1 low, Q2 high, SEL low), and the RAM's write enable goes low for 70 ns,
   60 ns after SEL went low. It is gated with a clock, so in the slot of 3 pixels there are 3 pulses.
3. The second flip-flop takes Q1 at the rising edge of SEL that ends the slot. The netlist has the same
   signal on the clock of IC59 (LS374), which would latch the data of a read there.
4. DTACK goes low 20 to 30 ns after that rising edge and stays low until the select goes high.

So the CPU always waits for one falling edge of SEL and then for the rising edge after it. Measured
from the select going low to DTACK going low:

| Access         | Shortest | Longest | Average | In the 104 pixel part | In the 320 pixel part |
|----------------|----------|---------|---------|-----------------------|-----------------------|
| Read           | 190 ns   | 800 ns  | 470 ns  | 330 ns                | 517 ns                |
| Write          | 270 ns   | 880 ns  | 581 ns  | 428 ns                | 632 ns                |

A write is longer because its data strobe comes about 90 ns after the select.

For `c08000` DTACK goes low 0 to 20 ns after the select, for 10520 reads, and Q2 has nothing to do
with it. That is pin 15 of the PAL: `!P15 = !P1 & P5 # !P1 & !P6`.

#### The order in which the TC0370MSO reads the list

Measured with 4 more probes: A2, A3 and A10 of the RAM (IC46 pins 8, 7 and 21), which are bits 0, 1
and 8 of the sprite number, and IC68 pin 3. The other 6 bits of the sprite number were not probed.
Three captures of 0.2 seconds: empty lists, 64 full size sprites and 512 full size sprites (`f 40 0`
and `f 200 0` of the `bus_probe` page).

**IC68 pin 3 is `OBJINT`**, as on sheet 1 of the Double Axle schematic, where it comes from pin 129
of the TC0370MSO through an LS244 and leaves the board at pin 26 of connector F. It goes high for 6
lines once every 524 lines, which is every second frame. This fits level 6 of the main CPU, but the way
from the connector to the CPU was not followed.

The list is read from sprite 0 upwards, one sprite after the other:

1. When `OBJINT` goes high the chip stops where it is. The sprite it was at is not finished.
2. 6 lines later it starts again at sprite 0. This is the same time as was measured before from the
   screen: a list is taken about 5 lines after level 6.
3. It stays at a sprite and reads its 4 words again and again until it is done with it, then it goes to
   the next one.
4. After sprite 511 it stays there and keeps reading it until the next `OBJINT`.

**The time at a sprite only depends on its vertical zoom.** It is 4 slots, one reading of the 4
words, for each line of its height, and never less than 16 slots:

    slots = 4 * (zoomy + 1), at least 16

where zoomy is bits 9-14 of the first word, so the height on the screen is zoomy + 1 lines. Measured
with the same sprite in all 2048 entries (`z` of the `bus_probe` page, `util/sprite_time.py`):

| Vertical zoom | Slots           |
|---------------|-----------------|
| 0, 1, 2, 3    | 16              |
| 7             | 32              |
| 15            | 64              |
| 31            | 128             |
| 32            | 132             |
| 47            | 192             |
| 62            | 252             |
| 63            | 256, 1.49 lines |

These made no difference, all with vertical zoom 63:

- The horizontal zoom: 0, 15, 31 and 63.
- The position. Y `000`, `0c0`, `0e0`, `100`, `120`, `140`, `180`, `1c0`, `1e0` and `1f8`, X `000`,
  `120`, `138`, `140`, `160`, `1c0` and `1e0`. So a sprite that is off the screen takes as long as one
  that is on it.
- Flip X, flip Y and the priority bit.
- The tile: `04db`, `0001`, `1fff`, and also 0. MAME does not draw a sprite with tile 0, the board
  spends the same time on it.

What this means for a list:

- An entry of all zeros takes 16 slots because its zoom is 0, so 512 of them take 8192 slots, 47.6
  lines.
- There are 518 lines of 172 slots for a list, 89096 slots. A list is finished in time if
  the heights of its sprites add up to no more than 22274 lines, counting 4 for each sprite that is
  smaller than that. That is 348 full size sprites, 0 to 347, and 2 lines of number 348.
- **The time ends exactly there.** With `OBJINT` high for the 6 lines from pixel 34 of one line, the list
  starts at pixel 20, 14 pixels before `OBJINT` goes low, and ends at pixel 20 of the line where
  `OBJINT` goes high. A sprite that is cut off has as many lines on the screen as it had readings of its 4 words.
  Five lists that end in a sprite with 2, 34, 4, 10 and 2 lines left all showed that number.
- **They are the bottom lines.** A sprite is drawn from its last line up.

**Only the first reading of a sprite is used.** The chip reads the 4 words again for every line, but
a word that the CPU changes after the first reading does not change the picture. Tested with 9 full
size sprites, sprites 0 to 8 of the list, where the main CPU writes one word of each at a time after
level 6 and puts it back later (`w` of the `bus_probe` page). The time of each write against the
address that the chip puts on the RAM was measured with the logic analyzer
(`util/sprite_write_time.py`), the screen was read by eye.

| Time of the write                                  | Changed word                     | On the screen       |
|----------------------------------------------------|----------------------------------|---------------------|
| About 830 slots before the chip is at the sprite   | each of the 8 below              | all of it changed   |
| 89, 76, 55, 47, 26 and 17 slots before             | colour                           | all of it changed   |
| 2 and 19 slots after the chip is at the sprite     | colour                           | not changed         |
| 7 to 19 slots after                                | each of the 8 below              | not changed         |
| Line 30 to 32 of the 64                            | each of the 8 below              | not changed         |

The 8 changes: X, Y, zoom X, zoom Y, colour, tile, flip X and flip Y. No sprite was ever changed in
only a part of it.

**Each word is taken at its first read.** When the chip gets to a sprite it reads words 0, 1, 2
and 3 in its first 4 slots, and what it reads there is what it draws. Measured with the same change
in all 8 sprites and the writes 1 slot apart around the time the chip gets to each of them (`w 108 3c
115`, and 112, 111 and 116 for the other words). The time of a write changes by a slot or two from
one pass to the next, so a sprite at the limit flickers. The share of the passes on each side was
measured over 45 passes and compared with how the sprite flickers.

| Word | Changed  | Used if the write is before        | Not used from          |
|------|----------|------------------------------------|------------------------|
| 0    | Y        | the first slot at the sprite       | 1 slot begun           |
| 1    | Colour   | the second slot                    | 2 slots begun          |
| 2    | X        | the third slot                     | 3 slots begun          |
| 3    | Tile     | the fourth slot                    | 4 slots begun          |

- The write is counted at the falling edge of the RAM's write enable.
- The zooms, the flips and the priority bit were not measured this close. They are in the same words,
  and 7 slots after the chip got to the sprite was too late for the zooms and the flips.
- So the game can write a sprite at any time but in the first 4 slots that the chip is at it, without
  a torn sprite. A write in those 4 slots can give a sprite with some words old and some new.
- The chip is at sprite 0 from 7 or 8 slots before `OBJINT` goes low.

In two of the captures IC68 pin 3 also had pulses shorter than one sample (10 ns) at some of the
frames in between. They could be noise on the probe.

### Drawing a sprite

Measured with `util/sprite_test.py`, 59 scenes on the `road_test` page that were captured from the board, and
compared with `util/sprite_model.py`. The model has the same pixels as the board in all of them, apart from
vertical zooms above 95. Line 239 was not compared, it is missing in the captures.

| Word | Bits | Meaning |
|---|---|---|
| 0 | 15 | `VZ6`, the table of 32 lines |
| 0 | 9-14 | Vertical zoom, the height is this + 1 |
| 0 | 0-8 | Y |
| 1 | 15 | Priority, 1 is behind the road |
| 1 | 7-14 | Color |
| 1 | 6 | `HZ6`, the table of 32 pixels |
| 1 | 0-5 | Horizontal zoom, the width is this + 1 |
| 2 | 15 | Flip Y |
| 2 | 14 | Flip X |
| 2 | 0-8 | X |
| 3 | 0-12 | Tile. The bits above it do nothing |

- **Position.** The first column is X, and positions from 320 to 511 wrap around to the left side. The 64
  lines that a sprite can have start at Y - 9, and a smaller sprite is at the end of them, so its
  bottom does not move with the zoom. MAME has it one line higher.
- **Lines.** For each of the 64 lines C09-16 gives the source line, or `ff` for none. A line is also only
  drawn if it is one of the last (vertical zoom + 1). Only the 4 smallest sizes are different because of
  that, C09-16 has 4 lines for all of them.
- **The odd values in the mirrored half of C09-16 are real.** The board draws those lines.
- **Columns.** C09-17 is how far X moves for a slice, and 8 minus C09-18 the number of pixels that are
  drawn. The slices are drawn from 0 to 7, but their number is 4 further in the PROMs (`SC2` is inverted)
  for sprites of 64 pixels, and not for sprites of 32.
- **Which pixels of a slice of 8** are drawn is fixed for each number:

  | Number | Pixels |
  |---|---|
  | 1 | 2 |
  | 2 | 2, 6 |
  | 3 | 0, 2, 6 |
  | 4 | 0, 2, 4, 6 |
  | 5 | 0, 2, 3, 4, 6 |
  | 6 | 0, 2, 3, 4, 6, 7 |
  | 7 | 0, 1, 2, 3, 4, 6, 7 |

- **A flip mirrors all 64 columns of the source**, after the zoom. So a flipped sprite with `HZ6` shows the other half.
- **The 32 x 32 tables work.** They only use the first 32 columns or lines of the tile, and each direction can have its own size.
- With horizontal zoom 96-127, which is 0 in the PROMs, 4 slices of 8 pixels are drawn at the same place.
- With vertical zoom 96-127, which is also 0 in C09-16, most sprites are not drawn, and 96 and 120 draw many lines
  of source line 0 or 63. That is not in the model or the core. The game does not use any zoom above 63.
- A later sprite in the list is in front of an earlier one, also if it has the other priority. A
  sprite behind the road hides one in front of it that is earlier in the list.
- Tile 0 is drawn like any other. MAME does not draw it.

#### In the core

- `rtl/tc0370mso.sv` reads the list and shares the RAM with the CPU, with the timing above. It takes each word
  in the slot where the board does.
- `rtl/sprite_draw.sv` draws the sprites that it read. This has its own speed, with a FIFO for 512 sprites.
  The graphics, the map ROM, the zoom ROMs and the two frame buffers are in DDR.
- `sim/sprite_scenes.py` draws the scenes in the simulator, and some with a list that does not fit in the
  time, and compares them with the model.
- With the same accesses repeated, but at different times, the select of the sprite RAM is low for 637 ns on average
  for a read and 726 ns for a write in the simulator, and 634 ns and 746 ns on the board.

### Capturing the screen

Every picture of the board's screen comes from one program, `util/video_view.py`, which runs on
bench-pc and is the only one that opens the capture card. `util/video_view.sh` copies it there, starts it
through Rex and forwards its port, so it is `http://localhost:8765` on the Mac too. The page there shows
the live picture, and scripts use these:

| Address | Gives |
|---------|-------|
| `/board.png` | The 320x240 pixels of the board, lossless |
| `/image.png` | The frame of the capture card as it is, lossless |
| `/record.npz?frames=N` | N frames in a row as a numpy file with their times. At most 120, or 1200 with `board=1` |
| `/record.mp4?seconds=S` | A video for looking at. At most 10 seconds, or 60 with `board=1` |
| `/stats.json` | The fit of the pixel grid to the `video_tune` page, and its measurements |
| `/status.json` | Frame number, size, and the grid and levels that are remembered |

`fresh=1` gives only frames that the card made after the request came (use it after changing what the
board shows), `mean=N` the mean of N frames, and `full=1` stretches the colours so that the board's black
is 0 and its white is 255. Recordings say in `X-Lost-Frames` how many frames of the card are missing.

The chain, as set on 2026-12-22: the board's RGB goes to a RetroTINK-5X that sends 1080p with 4
capture pixels for each pixel of the board in both directions, and a Magewell USB Capture HDMI takes
that as 1920x1080 RGB without compression.

- **Calibration is from the `video_tune` page.** With that page on the board, `/stats.json` (or the
  web page with Analysis on) finds where the board's pixels are in the capture and what black and white
  are. Both are kept in `video_view_levels.json` and used for `/board.png` and `full=1` whatever the board
  shows afterwards. They have to be found again after any change of the RetroTINK's settings.
- **Where the picture is:** column 0 starts at capture column 252.4 and line 0 at row 73. The same was
  found by the fit and from the centres of single lines, after two resets of the board.
- **Levels:** black is about 3 of 255 and white about 132. Levels 0 to 29 of the 32 of the palette can
  be told apart.
- **Sharpness:** `/board.png` of the `video_tune` page has 25 of 76480 pixels that are more than a
  quarter of the range from what they should be, none in the patterns of lines of one pixel in white,
  red, green or blue. Colour is not subsampled (4:4:4). At 720p the RetroTINK sent 4:2:2 and lines of
  one pixel in colour were smeared.
- **Line 239 is not in the capture.** See the next section.
- For about 2 seconds after a reset of the board the RetroTINK moves the picture: a grid that was fitted
  then was 2.5 capture pixels off. The program only remembers a grid that stood still for 2 seconds.
- **A reset can move the picture by half a pixel or more.** The board's pixel clock comes up in one of
  two places against HSYNC, see "How the road RAM is read and shared". Between 8 resets the picture was
  in three places in the capture: 0, 0.56 and 0.85 pixels to the left. The grid of `video_tune` is only
  right for the place the board was in then. Pictures that are compared pixel by pixel should be from
  one run of the board, with the grid fitted in that run.

### Which pixels are on the screen

Measured on 2026-12-22 with the `video_tune` page of `testroms`, which has a frame of FG0 that is red on
the outermost line of pixels of MAME's 320x240, green on the next and blue on the third, and the same
in yellow, cyan and magenta in the tiles around it. Captured through the RetroTINK and the Magewell
card.

- **The board shows 320 columns that start 2 pixels to the right of MAME's.** With FG0's X scroll at 8
  (the game uses multiples of 8), the left side starts at the blue line and the right side ends with
  yellow and cyan after the red: MAME's columns 2 to 321. Moving the picture in the RetroTINK does not
  bring the two columns back, so it is the board that does not show them. With the scroll at 10 the
  frame is whole on both sides.
- **The board shows all 240 lines, but the capture only has 239.** The first line is MAME's line 0
  (red), the last in the capture is line 238 (green): line 239 is black there, for FG0 and for the road.
  On a CRT line 239 is there (seen by Martin), so the capture chain loses it. Nothing in this file is
  measured on line 239.
- **The road is on the same lines as in MAME:** road RAM line 15 is on the first line of the screen,
  and line 253 on the last one that is in the capture. Seen with a strip of road that has a colour for
  each line, in a gap of the frame.

- **The road is 1 pixel further right against the TC0100SCN than in MAME.** Column `c` of the board's
  screen has MAME's column `c + 2` of the tilemaps, but `c + 1` of the road. In `video_tune` the strip of
  road is on columns 296 to 311, next to a frame that is right to the pixel; MAME's rule gives 295 to 310. The
  450 captures of `road_test` have the same between the road and the marks of FG0: the road fits the model
  at `c + 2` and the marks at `c + 3`. So both are one column further left there. Those captures have no
  frame to show where the screen starts, so `video_tune` is the one to go by.

What is said about columns of the screen in the next section is in the columns of MAME's road.

### TC0150ROD, the road

Measured on 2026-12-21, and all scenes captured again on 2026-12-22 with the sharper video chain (see
"Capturing the screen"). The `road_test` page of `testroms` shows what the host puts in the road RAM,
and `util/road_test.py` has the 450 scenes. Each scene is shown on the board and captured
(`util/road_board.py`, the board's 320x240 pixels from `/board.png` of `util/video_view.py`).
`util/road_model.py` is a model of the chip that draws the same scenes from the road ROM, and
`util/road_compare.py` compares the two, column `c` of the board with column `c + 2` of the model. The
first 157 scenes were also made in MAME (`util/road_mame.lua`). The page's checksum of the road RAM was
right for all of the scenes.

How well they agree, counting the pixels of a scene that have another colour than the model and not
the colour of the model's pixel to the left or right either:

| Scenes | Number | No pixel | 20 or less | 330 or less |
|--------|--------|----------|------------|-------------|
| What the model covers | 436 | 353 | 422 | 434 |
| The same against MAME, where there is a snapshot | 157 | 85 | 91 | 94 |
| The model for those 157 | 157 | 140 | 153 | 156 |

The other 14 scenes are sprites and colour ramps. 170 of the 436 have bit 14 or 15 of the control word
set.

What limits the comparison:

- All of the colours of the scenes are full or off in each channel, and a pixel is only told apart by
  which channels are on.
- White is not always the same: it is 255 after stretching when little of the screen is lit and goes
  down to 195 when all of it is white. Not known if the board or the RetroTINK does this.
- The capture does not have the last line of the screen, line 239, so it is not compared.
- A single pixel between two pixels of other colours does not reach its full level in the capture: a
  black one between two white ones reads about 60 of 255. Every pixel that still differs from the model
  is one of these: 33 to 637 in each of the 7 scenes with tiles of noise (`tiles_000`, `tiles_200`,
  `tiles_300`, `pen_000_0`, `pen_250_0`, `pen_250_1`, `pen_250_3`), and 1 to 105 in 71 other scenes.
  All of them are at a change of colour in the model, and two of them are side by side only in the
  noise (7 times) and in `two_ctrl_15` (4 times). The scenes with control bit 15 have more of them,
  because the picture changes every 8 pixels there.
- A channel that goes from full to off takes a pixel to fall: green in the first red pixel after
  yellow reads 76 to 117 of 255. Where it stays over the half the pixel counts as yellow. That is all
  of the 47 and 63 pixels of `t15a_058` and `t15a_0d8` (105 to 121 there), one on each line. Both
  scenes were captured with the logic analyser too, and every fetch is as the model has it.
  The picture being a part of a pixel off the grid after a reset would do the same, see "Capturing the
  screen". Which run of the board each scene was captured in was not kept.

#### How a line is drawn

Each line of the screen has 4 words in the road RAM. Screen line `r` (0 is the first of the 240 that
MAME shows) uses RAM line `r + 15`: lines 0-14 and 255 of a page are never on the screen. Measured in
captures for screen lines 0 to 238. The capture does not have line 239: on a CRT Martin saw RAM line
15 on the first line and RAM line 254 on the last (2026-12-22, `video_tune` page).

| Word | Bits  | Use                                                        |
|------|-------|------------------------------------------------------------|
| 0    | 0-10  | Width of the left edge                                     |
| 1    | 0-10  | Width of the right edge                                    |
| 0, 1 | 11-12 | Palette offset of that edge                                |
| 0, 1 | 13-14 | Priority of that edge and its background                   |
| 0, 1 | 15    | Draw the background on that side                           |
| 2    | 0-10  | X offset                                                   |
| 2    | 11-12 | Palette offset of the body                                 |
| 2    | 13-14 | Priority of the body                                       |
| 2    | 15    | Nothing seen                                               |
| 3    | 0-9   | Tile                                                       |
| 3    | 10-11 | Nothing: the same picture with each of them set            |
| 3    | 12-15 | Colour bank                                                |

**A line has 2048 places and goes round.** The pixel at screen `x` is at place
`v = (0xa7 + 319 - X offset - x) & 0x7ff`, and the centre of the road is at `600`. With `d` the
distance from the centre as a signed 11 bit number (`v - 0x600`, from `-400` to `3ff`), `d >= 0` is the
left half, which uses word 0, and `d < 0` the right half, which uses word 1. Seen with the X offset
going through all 2048 values (`x_offset`, `wrap_*`, `far_*`): there is no place where the road stops,
the right half of one copy meets the left half of the next 1024 places from the centre.

- Left half: with `e = d - width`, the pixel is edge if `e >= 0`, else body.
- Right half: with `e = -d - 1 - width`, the pixel is edge if `e >= 0`, else body.
- Edge: if `e < 0x200` the pixel comes from the edge's graphic in the tile, at `0x200 + e` for the left
  and `0x1ff - e` for the right. Further out there is only background. Pen 0 of the graphic is also
  background, which is drawn as pen 0 if bit 15 of the word is set, and else not at all.
- Body: the pixel is at `0x400 | left half << 9 | (d & 0x1ff)` of the tile. So each half has 512 pixels
  of body, and a wider body repeats them. All 4 pens of the body are drawn.
- Colour: `((0xc0 + colour bank * 4 + palette offset) << 4) + 4 + pen`.

A tile is 256 words of the road ROM (`c09-07.15`, low byte first), 2 bits for each of its 2048 pixels.
The pixels are exact: for tile `139`, which is the one the game uses most, each pen was made white in
turn and all 22 runs of a pen start at the place the ROM gives (`road_profile.py pens`). For tile
`250` 155 of 180 do, and the others are runs of one or two pixels that the capture loses.

**Bit 10 of a width** is part of the number, so the widest edge is `7ff`. From `400` up the test for
edge against body goes round (it is done with 11 bits, like the rest), and the picture is inside out:
background from the centre to `width & 0x3ff`, and body outside. The game never sets the bit.

**The edges are drawn 8 pixels at a time, and only one of the two at any place.** This is why MAME's
picture is a few pixels off around the centre of a road. Each road has what the model calls a side,
left or right:

- A word of the left edge starts where `(d - left width) & 7 == 7`, one of the right edge where
  `(d + right width) & 7 == 7`. Only the words of the side are started. A word that starts is edge or
  body for all of its 8 pixels, by the test above at its first pixel. After its 8 pixels there is body
  until the next word starts.
- The side is not the half that the pixel is in. It is taken once in 8 pixels of the screen, and is
  the half of the pixel 7 further on: for road A at X = 0, 8, 16..., for road B at X = 4, 12, 20... (X
  as in MAME, the board's column + 2).
- So the side changes 0 to 7 pixels before the centre. The last word of the left edge goes on for its
  8 pixels, which can be past the centre, and the first words of the right edge can start before the
  centre. In between there can be body. The same happens 1024 pixels from the centre, where the right
  half ends and the left one starts.
- Which of the two graphics a word shows does not go by its side but by the half that its first pixel
  is in: the left edge's graphic on the left half, the right edge's on the right half. Its colours
  (palette offset, priority, background bit) are those of its side. Seen with road B alone and a right
  width of `403` to `407`: the word of the right edge that starts before the centre has the left
  edge's pixels, in the right edge's colours (`inv_r_l0_b`). That it is the first pixel that counts,
  and that the 8 pixels are the 8 that follow in the graphic, shows with control bit 15, where the
  place jumps inside a word and the word goes on as it started (`d15a_*`, `d15b_*`).
- There is a simpler way to say that, which fits the fetches in "What the chip fetches" and gives the
  same picture for all 450 scenes in the core: every edge fetch is for the half that its pixel is in, and
  a word that starts takes what was fetched. Where a word starts for which there is no graphic (`e >=
  200`), nothing is loaded, and what is left of the last word runs out.
- The two roads have the same rule and differ only in the 4 pixels between where their sides are
  taken. With the same line in both roads, as in every scene with the control word 0, the picture is
  the two on top of each other: road B's edge where both have an edge, body where one of them has body.
  That looked like a much more complicated rule until each road was measured alone.

For a road of the game this means: with widths that are small against the 8 pixels, up to 7 pixels of
the left edge nearest to the centre are body, and which ones depends on the X of the centre and on the
low 3 bits of both widths. The game does have left edges of 4-7 with a right edge of 0.

What this was measured with, all with one colour for each of left edge, right edge and body: all pairs
of the low 3 bits of both widths at 8 X offsets, with both edges 408-40f wide so that either is
background on both sides of the centre, for the two roads together (`ctr_0`-`ctr_7`), road B alone
(`ctrb_*`) and road A alone (`ctra_*`), the same 1024 pixels from the centre (`actr_*`, `actrb_*`,
`actra_*`), with only one edge that wide (`onel_*`, `oner_*`, `inv_*`), and with left widths 0-15 and
right widths 0-13 (`small_0`-`small_7`). The model gives all of them. That a word ends after 8 pixels
was checked by leaving it out of the model, which then is wrong in most of these scenes.

How many scenes the model gives is at the start of this section.

#### Different from MAME

MAME (`tc0150rod.cpp`) has the same position against FG0 (`x_offs` a7, `y_offs` -1), X offset, widths
up to `3ff`, tiles, colour bank, body palette offset, background bit and pens 4-7. In the `base` scene
the changes of colour are at 56.2, 61.3, 160.6, 166.0, 263.5, 268.9, 274.4 and 279.5 on the board, and
at 56, 62, 160, 166, 263, 268, 274 and 279 in MAME. The differences:

- **The palette offset of an edge is 2 bits**, bits 12-11 of words 0 and 1, like the body's in word 2.
  MAME only uses bit 12 (`edge_palette`). The game sets bit 11 of these words in its attract mode,
  from frame 9504 on in MAME, so MAME has the wrong colour for those edges.
- **A line with both widths 0 is drawn** like any other: the two halves of the body are not there, and
  the edges start at the centre. MAME draws nothing on a line where words 0 and 1 are both 0
  (`empty_rule`).
- **Road B is always drawn.** MAME only draws it if bit 11 of the control word is set. With a road in
  each of the 4 pages, the board shows two roads for every control word that selects two pages:
  bits 8-9 select one and bits 10-11 the other. `0100`, `0200`, `0300` and `0400` show one road in
  MAME and two on the board.
- **The body of road B is drawn at every X offset.** MAME leaves it out where its index into the
  tile is below `400` (scene `b_x_offset`).
- **Tile 0 is drawn**, as the tile at 0 of the ROM. MAME draws no body for tile 0 in road A, and
  nothing in road B (`tile_zero`, `b_tile_zero`).
- **The edge is 512 pixels wide and the body repeats every 512**, with the line going round at 2048.
  MAME's code clips to the screen in another way and does not go round. These scenes (`far_*`, `w_*`,
  `wrap_*`) were not run in MAME, the game has no widths like that.
- **The edges are drawn 8 pixels at a time**, as above, so around the centre the edge and the body are
  up to 7 pixels off from MAME, which has each edge up to the centre.
- **Bit 10 of a width** is not used by MAME.
- **Bits 14 and 15 of the control word change the picture**, and MAME ignores them. See "The control
  word".
- **The priority of the two roads is another rule.** See below.
- **Bits 0-7 of the control word do nothing.** In MAME they are the line where the road's priority
  against the sprites changes.

#### Which road is in front

On the board, a pixel of a road has a priority of 0-3: **bits 14-13 of the word that it comes from.**
Word 0 is for the left edge and the background on its side, word 1 for the right edge and its
background, word 2 for the body.

1. The pixel with the higher value is shown.
2. With the same value, a body is over an edge or a background.
3. With the same value and the same kind, road B is over road A.
4. A pixel that is not drawn (off the edge, without bit 15) lets the other road show, whatever its
   value: also seen with value 3 in the road that is not drawn there, against 0 in the other
   (`two_a_nobg_high`, `two_b_nobg_high`).

So with all of the bits clear the order is B body, A body, B edges, A edges. An edge and the
background on its side are always the same. The scenes for this have one colour for each part of each
road, road A fixed and road B one pixel further on each line, so that every part of one is over every
part of the other, and two more scenes each with one road alone, to know the parts
(`util/road_priority.py`). The rule gives the right road for all 509 pairs of parts in the 29 scenes
that have them (`util/road_priority_check.py`): each of bits 13 and 14 alone in each of the 6 words,
and the 16 pairs of values with all of the words of a road the same.

MAME has another rule: only bit 13, which adds to the level of road A and takes from the level of
road B, and a background that is always at the bottom. Three ways it differs on these scenes:

| Case                                         | Board   | MAME    |
|----------------------------------------------|---------|---------|
| No bits: A body over B edge                  | A       | B       |
| No bits: A edge or background over B background | B    | A       |
| Bit 13 in an edge of B: A body over that edge | B      | A       |
| Bit 14 anywhere                              | as bit 13, and both are more | nothing |

In its attract mode the game does not set any of these bits (MAME, 9000 frames), so the first two
rows are what matters there.

**These bits do nothing against the sprites.** With each of the 4 values in all three words, white
sprites over the left background, the left edge and the body were in front with their priority bit 0
and hidden with it 1, the same for every value (`spr_0_0` to `spr_1_3`). This is what the priority PROM
has, see "Priority of sprites and the road".

**The PROM C09-23 has this rule**, in all of its 256 entries. The addresses follow from the contents:

| Address | Meaning | Output | Meaning |
|---|---|---|---|
| A2, A1 | Priority of road A, bits 14-13 | Q2, Q1 | Priority of the road that is shown |
| A3 | Road A is an edge or background | Q3 | No road is drawn, which is what `RTB10` does |
| A4 | Road A is not drawn | Q4 | Road B is shown |
| A6, A5, A7, A8 | The same for road B | | |

All of the games with a TC0150ROD have the same PROM, but the dump of Racing Beat's (C84-07) is bad: most of its entries
are `f`. MAME has a question mark there too.

#### The control word

| Bits  | Board                                                              | MAME                    |
|-------|--------------------------------------------------------------------|-------------------------|
| 0-7   | Nothing for the road                                               | line where the priority against sprites changes |
| 8-9   | Page of road A                                                     | the same                |
| 10-11 | Page of road B, which is always drawn                              | bit 11 also turns road B on |
| 12-13 | Nothing seen                                                       | not used                |
| 14    | All of a line shows 8 pixels of the road, again and again          | not used                |
| 15    | The line repeats every 32 pixels. Nothing if bit 14 is set         | not used                |

The game writes `0000`, `0500`, `0900` and `0c00` in its attract mode. With `0500` both roads are
page 1 on the board, so road B being on does not show. Bits 14 and 15 are test modes of the counter
along the line, and the game does not use them.

The place of a pixel comes from a counter of 11 bits that is loaded on each line and counts down by
one for each pixel: `v = 1e6 - X offset - x`, with `600` the centre of the road. Both bits change how
the upper 8 bits of it count, and leave the low 3 bits alone. So in both modes the picture is made of
blocks of 8 pixels, each of which is 8 pixels of the road in the right order, and a block starts where
`v & 7` is 7, as without the bits. All of this is in the model, and was measured with each road alone
(control `4400`, `4800`, `8400`, `8800`) because the two roads differ.

**Bit 14: the upper 8 bits do not count.** They stay at the value of the road's first fetch of the
line (see "What the chip fetches"): that of 25 pixels before the first pixel of the screen for road A,
and of 21 pixels before it for road B. For road B that is `v = ((1fb - X offset) & 7f8) | (normal v &
7)`, for road A with `1ff`. Every block of 8 pixels of a line is the same piece of the road. This was
first fitted from the pictures as 21 for both roads, which left one line wrong (the first of
`c14_fine4`, where the two roads differ and one has body, the other edge). The capture of the ROM's
address showed the two values, and with them the model has every pixel of the scenes with the bit.

**Bit 15: the upper 8 bits take 4 values in turn**, so the line repeats every 32 pixels. With `k`
the number of the block of 8 pixels, and `v0` the normal value of the first block:

| Block `k & 3` | Upper bits of `v` |
|---------------|-------------------|
| 0             | `v0`              |
| 1             | `v0 - 88`         |
| 2             | `v0 - 100`        |
| 3             | `v0 - 188`        |

That is bit 0 of `k` taking `88` and bit 1 taking `100`, in place of `8` for each block. It reads like
a test mode where the stages of the counter are clocked together, but which stages was not worked
out. Road B has all 4 values `40` lower than road A.

Where the blocks are also differs for the two roads, and for the body and the edges:

- For the body the next value comes where the low 3 bits wrap. The first block `k = 0` is the one
  that starts at pixel `7 - (X offset & 7)` for road A, and at `4 + 7 - ((X offset + 4) & 7)` for road
  B (MAME columns). `k` counts from there, so a block before that pixel is `k = -1`, which is block 3.
- The logic that fetches the edges gets the next value at a fixed pixel, whatever the X offset: at
  X = 0, 8, 16... for road A and at X = 4, 12, 20... for road B. That is the same pixel where the side
  is taken (see "The edges are drawn 8 pixels at a time"), and the side is the half of the last of
  those 8 pixels, as the edge logic has it. So up to 7 pixels before a block of the body ends, the
  edges already are at the place of the next block. A word of an edge that starts there is drawn with
  the next block's width test and graphic, on top of the old block's body.

This was read from scenes where the edges get wider on each line, so that the line where a pixel
changes from edge to body gives its place (`t15a_*`, `d15a_*`, `d15b_*`), at X offsets with the low
bits 0, 3, 6 and 7. The model then gives every scene with the bit to the single pixels named above:
the X offset in steps of 1 and 8 (`c15*`), widths 0 to 1199 at 6 X offsets for each road alone and
both together (`d15*`), the game's own road (`base_ctrl_8000`) and two roads (`two_ctrl_15*`).

**With both bits set the picture is that of bit 14 alone** (`base_ctrl_c000`, `control_f000`).

#### What the chip fetches

Measured on 2026-12-22 with the logic analyser on A0-A7 of the road ROM (pins 9 to 2 of `c09-07`),
HSYNC and VSYNC at the connector, 100 MS/s, for 23 scenes (`util/road_la.py`). `util/road_fetch.py`
works out the address of every fetch from the scene's road RAM with the rules of the model and compares:
all 1,170,792 fetches of the 23 scenes agree, 252 lines of each, with and without control bits 14 and
15, each road alone and both. So what the model says about the place counter and the edges is now also
measured at the chip's pins and not only fitted to the picture.

- **The address changes every 2 pixels**, 4 fetches in 8 pixels, always in this order: road A body,
  road A edge, road B body, road B edge. Both roads are fetched on every line, whatever the control
  word.
- **Timing along a line.** Counting slots of 2 pixels from the rising edge of HSYNC (which is high for
  16 pixels), slots 0 to 8 hold one address, slot 9 is a fetch of an edge, slot 10 is the first body
  of road A and slot 12 the first body of road B. Then it goes on to the end of the line, slot 211:
  about 50 words for each road, so also for 80 pixels that are not on the screen.
- **A fetch is for a fixed pixel, not for a word.** The body fetch in slot `s` has the upper 8 bits
  of the place counter of pixel `x = 2s - 45` (MAME columns): -25, -17, -9... for road A and -21, -13,
  -5... for road B. These are the pixels 7, 15, 23... and 3, 11, 19... of the 8-pixel grid that the
  model has for the side, which was fitted from the picture. The word that is fetched is the one that
  holds that pixel, wherever the word starts.
- **The body's address** is `80 | (v >> 3 & 7f)` when `v` is within 512 of the centre: `A7` is 1 for
  the body, `A6` the half and `A5-A0` the place.
- **The edge's address** is for the same pixel as the body fetch before it, and is that of the edge
  of the half that this pixel is in. Left edge, `e = (d - left width) & 7ff`: `A6` is 1 if `e < 400`
  and `A5-A0` are `e >> 3`. Right edge, `e = (-d - 1 - right width) & 7ff`: `A6` is 1 if `e >= 400` and
  `A5-A0` are the inverse of `e >> 3`. So `A6` is the test for edge or body, and outside of an edge
  the chip reads the other edge's part of the tile. This is the rule of "The edges are drawn 8 pixels
  at a time" seen from the pins: one edge word for each 8 pixels, the one of the side.
- **With bit 15** the body fetch has the values of the table above, with the blocks where the low 3
  bits wrap, and the edge fetch has them with the blocks at the fixed pixels. Both as the model.
- **With bit 14** every body fetch of a road has the same address, that of its first fetch without
  the bit.
- **The road RAM line counts on all 262 lines.** Line `n` after the end of the VSYNC pulse (4 lines
  low) fetches for road RAM line `n + 1`, so the first line of the screen, RAM line 15, is the 14th.
  It goes round after 255, and during the 4 lines of VSYNC the fetches are those of RAM line 0.
- **The chip reads the ROM the other way round than MAME and the model**, and it makes no difference.
  Where the model reads word `a` of a tile's 256, the pins A0-A6 have `a ^ 7f` (A7 is the same). The
  probes were on the pins of the ROM itself. Every one of the 1024 tiles in `c09-07` is its own
  mirror image: word `a ^ 7f` is word `a` with its 8 pixels in the opposite order. So the chip's
  counter counts up along the line where the model's counts down, the address on the pins goes up by
  one every 8 pixels, and the word's pixels come out in the other order, for the same picture. In
  the chip's terms the body's address is `80 | (u >> 3 & 7f)` with `u = 7ff - v`, and the left and
  right edge have swapped places in the tile: `A6` is 0 in the left edge and 1 in the right edge.
  The addresses in the list above are the model's, as `util/road_fetch.py` compares them. An FPGA
  copy that is to work with other data than this ROM has to use the chip's.

#### How the road RAM is read and shared

Measured on 2026-12-22 with 8 more probes: /OE, /WE, A0, A1, A10 and A11 of one of the road RAM chips,
the road's select (IC2 pin 19) and what was meant to be its DTACK. A0 and A1 are the word of a line,
A10 and A11 the page. `util/road_ram.py` checks the captures. Pixels are counted from where HSYNC
rises, 424 in a line, as for the fetches: the fetch that starts at pixel `p` is for the screen's pixel
`x = p - 45`.

**The chip does not keep a line's words. It reads them again for every 8 pixels**, all through every
line, and uses what it reads at once:

| Pixel | 0-16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | ... |
|-------|------|----|----|----|----|----|----|----|----|-----|
| Road  | A | A | A | A | B | B | B | B | A | and so on to 423 |
| Word  | 3 | 2 | 1 | 0 or 3 | 3 | 2 | 1 | 0 or 3 | 3 | |
| Free for the CPU | yes | | | | yes | | | | yes | |

- The page bits are those of the road that is read. The 4 address bits of all 1,027,776 pixels of 4
  scenes are as this table has them.
- **Word 2, 1 and 0 are read just before the fetches they are for.** The body fetch that starts at
  pixel `2s` and the edge fetch after it use the X offset read at `2s - 3`, the right width read at
  `2s - 2` and the left width read at `2s - 1`. So the place counter of the model is not a counter
  that is loaded once: for every fetch it is made new from the X offset in the RAM and the pixel.
  Only with control bit 14 do its upper bits stay, from the first read at pixel 17 or 21.
- **The left width is only read in the left half.** Where the pixel of the fetch is in the right half
  the chip has address 3 in that slot instead of 0. So by then, 2 pixels after reading the X offset, it
  knows the half.
- **A write is used at once.** The sub CPU changed one word of line `80` as fast as it could, between
  two values, and the fetches of that line changed with it along the line. Each fetch has the value
  that was in the RAM after the last slot of the CPU before its reads, for the X offset (505 fetches),
  the left width (105) and the right width (400). The other lines were not changed.
- **The control word is kept in the chip** and is also written to the RAM at `fff`. A new page for
  road B was on the address pins in the next slot of road B, 10 ns after the end of /WE.
- The RAM's /OE is always low.

**The sub CPU gets the slot of word 3**, the one with the tile and the colours: every 4th pixel from
20 to 420, in turn that of road A and of road B. In pixels 0 to 16 every pixel is such a slot (of road
A), so the CPU can have any of them. All of 544,074 accesses in 23 captures were in these pixels:
words, bytes, longs, reads and writes, RAM and control word.

- An access takes one pixel. The RAM has the CPU's address for that pixel, and for a write /WE is low
  for its second half (70 ns). A byte write only gives /WE to its own chip: the probed one is the
  upper byte.
- **The chip is not disturbed.** When the CPU has the slot the chip does not read word 3 then, and it
  does not take what the CPU has on the bus either: with 11,000 writes in every frame of values that
  would be other tiles and colours, no pixel outside of the changed line differed by more than 4 of
  255 in the picture.
- **Which slot the CPU gets:** the first one that starts at least 0.12 pixels after the select falls
  for a read and 0.62 for a write (one CPU clock more, as the data strobe is later). The longest wait
  was 4.2 and 4.7 pixels.
- The select rises 1.7 to 2.4 pixels after the slot starts. The CPU takes the data that long after the
  RAM has moved on to the chip's next read, so the chip holds the data for it (inferred). DTACK itself
  was not seen: from when the CPU ends the cycle it comes near the end of the slot (inferred).
- The channel on the DTACK pin never moved in any capture. If it was on IC3 pin 16, that pin is not
  the road's DTACK.
- This is the same on all lines, in vertical blank too.

How soon a changed tile or colour (word 3) is used was not measured: the upper address bits of the ROM
are not probed.

**The pixel clock has two places against HSYNC.** In 19 resets and loads of the board the chip's pixels
started either 0.6 samples (of 10 ns) after HSYNC rises (11 times) or 7.0 before (8 times): half a
pixel apart, and it stayed for as long as the board ran. The text of the tilemap and the
road move together with it: in the capture of the screen the whole picture was 0.6 to 0.85 pixels
further left in one than in the other. So it is HSYNC that is early or late against all of the pixels.
The tools find which it is from the captures.

#### In the core

`rtl/tc0150rod.sv` is the core's version. `make` in `sim/tc0150rod` draws the 450 scenes with it, through
the CPU interface, and compares them with `util/road_model.py`. `sim/road_scenes.py` does that with the
whole system in the simulator. Both give the same picture as the model for every scene. The one
difference from the chip that is known: the road comes out 8 pixels later, to have time for the SDRAM.

#### Not known

- How soon a new tile or colour of a line is used, see above.
- Which stages of the counter bit 15 clocks.
- Bits 12-13 of the control word and bit 15 of word 2 showed nothing, but only with still pictures.

### Priority of sprites and the road

Measured with the `sprite_ctrl` and `sprite_prio` pages in `testroms`. The order is fixed,
only the priority bit of the sprite (bit 15 of its second word) changes it. From front to back:

1. FG0
2. Sprites with priority bit 0
3. Road
4. Sprites with priority bit 1
5. BG1 and BG0

A sprite with priority bit 1 is behind every road pixel that is drawn, including pen 0 and the
background beside the road. It shows where the road draws nothing, which is above the road, and
beside it if bit 15 of the edge's word is 0.

The priority PROM C09-20 (IC71, 256 x 4) gives the same order. Its inputs are taken from the Double Axle
schematic (sheet 15), where the PROM is a 7611 with the same pinout. Outputs Q1 and Q2 are the select
lines of the six 74LS153: 0 = TC0100SCN, 1 = road, 2 = sprites.

| Address | Signal on Double Axle | Effect in C09-20 |
|---|---|---|
| A1 | NOR of `OBB0-3`, 1 = the sprite pixel is transparent | Used |
| A2 | `OBB12`, the priority bit of the sprite | Used |
| A3 | `RTB10` | Used. 1 = the road draws nothing here (inferred from the table) |
| A4 | `RTB11` | None |
| A5 | `SCB13` | None |
| A6, A7 | `SCB14`, `SCB15` | 0 and 1 = the TC0100SCN is in front of everything, which is FG0 |
| A8 | `PRI`, bit 2 of the sprite control register | 1 = TC0100SCN only |

With A8 = 0 and A7, A6 not 01:

| Sprite pixel | `RTB10` = 0 | `RTB10` = 1 |
|---|---|---|
| Priority bit 0 | Sprite | Sprite |
| Priority bit 1 | Road | Sprite |
| Transparent | Road | TC0100SCN |

Q3 is bit 2 of the road's color: on sheet 15 it goes to the road input of the 74LS153 for color bits 2 and 3
(IC76), where the input for bit 3 is grounded. That is the 01 in bits 3-2 of every road color. The road inputs for
bits 10 and 11 are on +5V, and `RTB2-7` are bits 4-9. Q3 is 1 wherever a PROM selects the road. Q4 is not connected.

The PROMs of the other games, with the same wiring:

| Game | PROM | Different from C09-20 |
|---|---|---|
| Double Axle | C78-21 | `SCB15-13` is the layer of the TC0480SCP. 4 and 5 are in front of everything |
| Racing Beat | C84-09 | 5 is in front of everything, 4 is behind sprites with priority 0 and in front of the road, 3 is in front of sprites with priority 1. With `RTB11` = 1 the road is in front of 4 |
| Battle Shark | C34-19 | With A8 = 1 the sprites are still shown. There is no road, so `RTB10` has to be 1 (inferred) |

Continental Circus, Aqua Jack and Enforce share a PROM (B33-17), and so do Chase H.Q. and Night Striker (B52-01).
They are for other boards, their wiring is not known. Space Gun has no PROM for this in the MAME set, only PALs.

The S.C.I. netlist is not complete here and does not agree in one place. Pin 11 (Q2) is traced to a
select input of IC70, and pins 7, 4 and 3 go to connector F, where the road comes from. Pin 15 (A8) is
traced to F.36 and not to the register (IC58 or IC61). Either that trace is not found yet, or S.C.I. is
wired differently.

These were changed one at a time and do not change the order of the road and the sprites:

- The low byte of the road control word at `a01ffe`. MAME has this as the line where the
  priority changes, with sprites that have their priority bit set in front of the road above it.
  On the board it did nothing, for 9 values from `00` to `ff`. The game always has 0 there, which
  gives the right result in MAME too. Other games and boards could be different.
- Bits 12-15 of the first two words of a road line, bits 11-15 of the third, and bits 10 and 11
  of the last one. Apart from bit 15 of the first word, which turns the background off.

This was only done with road A. Road B was empty, so nothing is known about the priority between
the two roads.

Other differences from MAME that were seen:

- The board draws the body of a road line that uses tile 0. MAME does not draw it.
- Bits 14 and 15 of the road control word change which road graphics are drawn. MAME has
  them as not used, and the game always has 0 there. Bits 12 and 13 did nothing.

### Sprite zoom table, C09-16

C09-16 (IC17, 64 KB, next to C09-05 and the TC0370MSO) is a zoom table. It holds no graphics and no tile
numbers. For each zoom size it lists the source lines to draw.

How a sprite is drawn with it was measured later, see "Drawing a sprite".

**It is only for the vertical zoom.** The tables below were first read as one horizontal and one vertical
table. The Double Axle schematics (sheet 7) show that the whole ROM is vertical, see "How C09-16 is used
on Double Axle". What is called the horizontal table here is the table for sprites of 64 lines, and
the vertical one is for sprites of 32 lines. The horizontal zoom is done by C09-17 and C09-18, see the
next section. MAME loads it as not used
and works out the zoom with its own formula. The same ROM is on Battle Shark (C34-18), Double Axle
(C78-25) and Racing Beat (C84-19), with the same data.

Only `0000-17ff` and `2000-37ff` are used. `1800-1fff` is all `00` and the rest is all `ff`.

| Address | Meaning |
|---|---|
| A13 | 0 = normal, 1 = mirrored, for sprites that are flipped vertically (`VZ7`, the pin is `VINV` on the TC0370MSO) |
| A12 | 0 = table with 64 sizes for 64 lines, 1 = table with 32 sizes for 32 lines (first read as horizontal and vertical) |
| A6-A11 | Zoom size, one row of 64 bytes for each size |
| A0-A5 | Output position |

| Data | Meaning |
|---|---|
| Bits 0-5 | Source pixel (0-63) or source line (0-31) for this output position |
| Bits 6-7 | `11` (`ff`): no pixel at this position. The 2nd and 3rd pixel of each row always have `01` and `10`, purpose not known |

- The used entries of a row are at its end. Row n has n+1 pixels in its last n+1 bytes, with `ff` before
  them. So the chip probably counts through all 64 positions and skips the `ff` ones.
- From size 4 up, each size adds exactly one source pixel to the size before it, and the pixels already
  there do not change. The added pixel is spread over the sprite. For the horizontal table the order is
  32, 24, 8, 48, 56, 0, 40, 16, 60, 20, 52, 12, 28, 44, 4, 36, 38, 14, 30, 46, 6, 62, 54, 22, 58, 34, 10,
  50, 26, 2, 42, 18, 59, 47, 35, 51, 23, 11, 31, 3, 55, 39, 15, 27, 43, 63, 19, 7, 53, 45, 37, 13, 61, 21,
  29, 5, 49, 33, 17, 1, 57, 9, 41, 25.
  For the vertical table it is 10, 26, 18, 2, 22, 6, 14, 30, 0, 16, 24, 8, 12, 28, 4, 20, 11, 27, 19, 3,
  7, 23, 31, 15, 1, 17, 25, 9, 5, 21, 13, 29.
  No simple formula gives this, so MAME's scaling does not match the board pixel for pixel. The core
  should use the ROM.
- The 4 smallest sizes all have 4 entries, some of them repeated.
- The mirrored half has each value inverted (63 - x, or 31 - x for vertical), in the same order. 9
  horizontal rows (19, 20, 27, 28, 29, 31, 37, 41, 45) and 1 vertical row (17) have a few values that
  do not match, for example 33 and 3 where 17 and 15 belong. A flipped sprite on the board has these lines
  out of place, so it is not a bad dump.

#### How C09-16 is connected

Read from `video_board_front.png` and `video_board_rear.png`, not measured. Traces under the sockets of
IC16 and IC17 are hidden in the photos, so only part of it can be followed. IC17 is a 27512 in a socket,
pin 1 is at the bottom left when the board is seen from the front.

| IC17 pin | Goes to | How sure |
|---|---|---|
| 24 (A9) | TC0370MSO pin 3 | Followed, apart from a straight run under IC16 |
| 21 (A10) | TC0370MSO pin 4 | Same |
| 23 (A11) | TC0370MSO pin 5 | Same |
| 2 (A12) | TC0370MSO pin 6 | Same |
| 26 (A13) | TC0370MSO pin 7 | Same |
| 3 (A7), 4 (A6) | Two of a group of 9 traces that go up past the left end of IC16, toward the TC0370MSO | The end is not followed |
| 22 (OE) | Joined to pin 20 (CE) on the rear | Clear. Where the pair goes is hidden |
| 19 (D7), 18 (D6) | Vias under IC17, below pins 22 and 21 | The front side is hidden |
| 11 (D0), 12 (D1) | Vias just below pins 7 and 8, then down on the front between the pins of IC18 and under it | Not followed past IC18 |
| 13 (D2) | A via under IC17 | The front side is hidden |
| 5-10 (A5-A0), 25 (A8), 27 (A14), 1 (A15), 15-17 (D3-D5) | No trace on the rear | Hidden under the socket |

- The 5 address lines go from IC17 to the rear, through a via to the front, and straight up under IC16
  between its pins, 2 traces in each gap. They are not connected to IC16.
- TC0370MSO pins 10, 11 and 12 also go down under IC16 and reach the left end of IC17. They could be
  A8, A14 or A15.
- So the upper address bits (zoom size, horizontal or vertical table, and the mirrored half) come from
  the TC0370MSO. This matches the layout of the data.
- Three traces come out from under IC17 near pins 7, 8 and 9 and go to pins 18, 17 and 16 of IC18
  (LS377). If they start at those pins, A3-A1 are on IC18. This is a guess from the positions.

To finish this, IC17 has to be taken out of its socket for a photo, or the hidden pins have to be
checked with a meter against the TC0370MSO, IC18 and IC19.

### Sprite frame buffer (theory)

This is a theory, not a measurement. It comes from the Double Axle schematics
(`DoubleAxleSchematics.pdf`, video board sheets 5 to 15), which use the same custom chips, and from the
traces of the S.C.I. video board that are in `pcb/`. Sheet 14, with the TC0270MOD, is missing from the scan.

**It is two frames of 512 x 256 pixels with 13 bits per pixel, stored 8 pixels wide.**

What the schematic shows:

- 16 RAMs of 32K x 8 in 8 groups, A to H. A group is one pixel position in a word of 8 pixels. S.C.I.
  has the same 16 RAMs (IC5-8, IC11-14, IC20-23, IC30-33).
- A group has two RAMs and stores 13 bits. One RAM only uses D0-D3 and D7 and is on the TC0380BSH. The
  other uses all 8 bits and goes to sheet 14. On S.C.I. IC22, IC30 and IC32 are traced to the TC0380BSH
  on D0-D3 and D7, and nothing else.
- A0-A5 is separate for each group, 48 outputs of the TC0300FLA (`FRAA0-5` to `FRAH0-5`). A6-A13 is the
  same for all of them (`FRAV6-13`), and A14 is one output of the TC0370MSO (`FRAM14`).
- Each group has its own write enable from the TC0380BSH (pins 51-58). Output enable and chip select
  are common and come from the TC0370MSO.

So a frame is 64 words x 8 pixels wide and 256 lines tall, and A14 selects one of two frames. That
agrees with the double frame buffer that was measured, see "When changes are visible".

What each chip does:

| Chip | Function |
|---|---|
| TC0370MSO | Reads the sprite list. Outputs the position, color and zoom of a sprite, and the lines that all the RAMs share: output enable, chip select and A14 |
| TC0300FLA | Makes A0-A5 of each group, for drawing and for showing, and the shift for the TC0380BSH (the low 3 bits of X) |
| TC0380BSH | Gets the data of the sprite ROMs, applies the horizontal zoom and the flip, shifts it, and writes the pixel and one more bit (probably the priority) to its RAMs. Makes the write enable of each group, for both RAMs of the group. Reads its RAMs back to show them |
| TC0270MOD | A guess, sheet 14 is missing: writes the 8 palette bits to the other RAM of each group and reads them back |

The TC0380BSH has no address outputs for the sprite ROMs. Their address comes from the sprite map ROM
(`STY ROM` on Double Axle, C09-06 on S.C.I.) through latches.

How a sprite is probably drawn:

1. The TC0370MSO reads the sprite list and outputs the position (`HPOS`, `VPOS`), the color (`CM0-8`) and
   the zoom. The vertical zoom is done here, before the ROMs: with C09-16 it selects the source lines
   that are read at all. The two small PROMs (C09-17, C09-18) turn the horizontal zoom into the number
   of pixels to draw from each slice of 8.
2. The four sprite ROMs output 64 bits together, one row of 16 pixels of a chunk.
3. The TC0380BSH is a barrel shifter. It leaves out pixels to get the number that the PROM gives (`9P`),
   mirrors the row for a flip, and rotates it by the low 3 bits of X (`HPA0-2` from the TC0300FLA).
4. The TC0300FLA gives each group its own word address. The groups to the left of the shift write to
   word X+1 and the others to word X. That is why the addresses are separate: 8 pixels that cross a word
   boundary are written in one cycle, and a row of 16 pixels takes two. Because the zoom is given for
   slices of 8, it could also work on 8 pixels at a time.
5. The TC0380BSH only enables the write of a group if its pixel is not transparent. Nothing has to be
   read first, and a later sprite overwrites an earlier one.

A full size sprite has 256 rows of 16 pixels and takes 1135 CPU clocks, which is about 350 ns per row.
That is enough for a ROM access and two RAM writes.

What the 13 bits probably are:

| Bits | From | Meaning |
|---|---|---|
| 4 | TC0380BSH | The pixel, 4 bits per pixel |
| 8 | TC0270MOD (guess, sheet 14) | Palette, `CM0-7`. 256 palettes of 16 colors, which is all 4096 entries |
| 1 | TC0380BSH | Priority, `CM8`. It is an input of the TC0380BSH next to bit 8 of each group |

The TC0270MOD would then be the same multiplexer for 8 groups as the TC0380BSH, without the shifter.
64 RAM bits, 8 in and 8 out fit its 100 pins.

To show it, a word is read and its 8 pixels are sent out one after the other. The TC0380BSH outputs
`OBB0-3` and `OBB12`, and `OBB4-11` would come from the TC0270MOD. The schematic shows the RAM data and
these outputs on the TC0380BSH, and the TC0300FLA is the only source of A0-A5, so both work in both
directions. For the TC0270MOD that is a guess too.

The priority mixer is not one chip. On S.C.I.:

| Part | Function |
|---|---|
| IC40, 74LS260 | NOR of `OBB0-3`, finds a transparent sprite pixel |
| IC71, C09-20 (PROM) | Takes that, `OBB12` and bits of the tilemap and the road, and outputs the select lines. Its contents agree, see "Priority of sprites and the road" |
| IC69, IC70, IC72-75, 74LS153 | Select the color of one layer, 2 bits each, for the TC0260DAR |

`OBB2` is traced from the TC0380BSH to an input of IC70.

Not known:

- How drawing and showing share the RAMs. Both frames are in the same chips, so they have to take turns.
  The names `DISPCL` and `NFRWST` suggest that a word is cleared right after it is shown.
- If S.C.I. is the same as Double Axle in all of this. One trace does not agree: TC0300FLA pin 5 (bit 3
  of the address of group A) ends at A9 of IC11. That could be a wrong join in the netlist.

#### How C09-16 is used on Double Axle

From sheet 7 of the Double Axle schematics, where it is a 27512 (IC15) with the same data.

| Pins | Signal | Function |
|---|---|---|
| A0-A5 | `VC0-5` from the TC0370MSO | A counter, the output position |
| A6-A13 | `VZ0-7` from the TC0370MSO | The vertical zoom. `VZ6` selects the table and `VZ7` the mirrored half |
| A14, A15 | Ground | |
| D0-D2 | `1VX`, `2VX`, `4VX`, latched to `CHA0-2` | The line in a chunk of 8 lines, A0-A2 of the sprite ROMs |
| D3-D5 | `8VX`, `16VX`, `32VX`, to A2-A4 of the sprite map ROM | Which of the 8 rows of chunks |
| D6 | `LD64`, back to the TC0370MSO | With D7 this is `11` where there is no line, so the TC0370MSO can skip it |
| D7 | `LD32`, back to the TC0370MSO | |

The sprite map ROM (`STY ROM`, C09-06 on S.C.I.) has `SC1` and `SC2` on A0 and A1, each through an XOR with
`HINVX` for a horizontal flip, the three bits above on A2-A4, and the sprite number (`OBJD0-12`) on
A5-A17. Its 16 bits are the chunk number, `CHA3-18` of the sprite ROMs. So a sprite is 4 chunks wide and
8 chunks tall, and the source line is the only thing that C09-16 selects.

### Horizontal zoom PROMs, C09-17 and C09-18

Two PROMs of 1024 x 4 (IC24 and IC25 on S.C.I., 7643 on Double Axle, sheet 8). MAME loads them and does
not use them. They do the horizontal zoom: a row of 64 pixels is taken as 8 slices of 8 pixels, and
the PROMs say how many pixels of each slice are drawn.

| Address | Signal | Meaning |
|---|---|---|
| A0-A2 | `SC0-2` from the TC0370MSO | The slice, 0-7 |
| A3-A9 | `HZ0-6` from the TC0370MSO | The horizontal zoom |

| PROM | Data |
|---|---|
| C09-17 | The number of pixels of this slice to draw, 0-8 |
| C09-18 | 8 minus that, in every entry that is used |

- For zoom 0-63 the 8 slices add up to the zoom + 1, so a sprite is 1 to 64 pixels wide. That is the same
  as the number of lines that C09-16 gives for a size.
- The pixels are spread over the slices. Zoom 0 has 1 pixel in slice 4, zoom 1 adds one in slice 1, zoom 2
  one in slice 3, zoom 3 one in slice 6.
- Zoom 64-95 (`HZ6` = 1) only uses slices 0-3 and adds up to 1 to 32 pixels. With the table of 32 lines in
  C09-16 this is a mode for sprites of 32 x 32. It works on the board.
- Everything above 95 is 0 in both PROMs.

On Double Axle one PROM goes through a 74LS377 to the TC0380BSH as `9P-0` to `9P-3`. The other goes
through two stages of a 74LS377, so one clock later, to the TC0300FLA as `COMP0-3`.

- The TC0380BSH only gets a number, so which pixels of a slice it leaves out has to be a fixed pattern
  inside the chip, one for each of the 9 values. That would be the name `9P`. The patterns were
  measured, see "Drawing a sprite".
- The TC0300FLA has to move its X position by the number of pixels that were written.
- Which PROM is on which bus was not traced. The schematic has no ROM numbers and the data pins of IC24 and
  IC25 are not traced. With zoom 96-127, where both have 0, whole slices of 8 pixels are drawn at the same place. That
  fits C09-18 on `9P`, as 8 minus the number, and C09-17 on `COMP`.

### Address lines for the 32 x 32 tables

The address lines that select the tables for 32 x 32 exist, and the TC0370MSO drives them.

| Line | From | To | Selects |
|---|---|---|---|
| `HZ6` | TC0370MSO, the top one of its 7 zoom outputs `HZ0-6` (pins 77-83) | A9 of C09-17 and C09-18 | The tables of 1 to 32 pixels |
| `VZ6` | TC0370MSO pin 6 | A12 of C09-16 | The table of 32 lines |

- This is from the Double Axle schematic. On S.C.I. A12 of C09-16 is traced to pin 6 of the TC0370MSO
  (and A13 to pin 7, the vertical flip). A9 of the PROMs (pin 15 of IC24 and IC25) is not traced.
- A sprite entry has one free bit beside each zoom field. MAME reads 6 bits of zoom for S.C.I. and does
  not use these two bits:

  | Word | Zoom in MAME | Free bit |
  |---|---|---|
  | 0 | Y zoom, bits 9-14 | Bit 15 |
  | 1 | X zoom, bits 0-5 | Bit 6, between the zoom and the palette |

- **They work on S.C.I.** Bit 6 of word 1 is `HZ6` and bit 15 of word 0 is `VZ6`, see "Drawing a
  sprite". The older Taito Z boards have a 7th zoom bit in the same places.

### Still to find out

- When bit 2 of `c08000` has an effect.
- What bits 14 and 15 of the road control word do, and the bits of a road line that set the
  priority between road A and road B.
- What the rest of `c08000-c0ffff` does when it is written.

- Whether IC25 pin 18 is the select for IC36 and IC39.
- Which RAM is the even byte, for the RAMs that are not shared.
- The rest of the TC0170ABT pinout, including its clock.
- Which chip stores bit 0 of the control register, the sub CPU's reset. The way to find out is to follow
  pins 17 (HALT) and 18 (RESET) of the sub 68000 back.
- Where the vblank interrupt is in the picture. That needs the video sync on the logic analyzer.
- The way of `OBJINT` from connector F pin 26 to level 6 of the main CPU, and if the sprite cycle of two
  frames is selected by a pin of the TC0370MSO.
- What bits 6 and 7 of C09-16 mark on the 2nd and 3rd line (they are `LD64` and `LD32` on Double Axle).
- The timing of the sprite frame buffer: the write enable, output enable and A14 of one of its RAMs on
  the logic analyzer would show how drawing and showing share it. And what the TC0270MOD does.

## Double Axle

Measured on 2026-12-23 on a US board, with the `dblaxle_test` test ROMs in the sockets of both CPUs and the capture
card. Racing Beat is taken to be the same in the core, it was not measured.

### Shared RAM

- **The sub CPU has 1 wait state in shared RAM, not 2 as on S.C.I.** Its idle loop in `sub_control` makes 5642
  rounds in a frame. The core had 5099 with 2 wait states and has 5642 with 1. All the other rows of the page are
  the same too, also with both CPUs using the RAM, but for one that differs by 1.
- It is 64 KB, and both CPUs see all of it.
- Average wait states of the main CPU, from `shared_waits` as on S.C.I.:

| Sub CPU does  | Word or byte | `MOVEM` read | `MOVEM` write | `TAS` |
|---------------|--------------|--------------|---------------|-------|
| Nothing       | 0.98         | 8.96         | 7.98          | 1.00  |
| Read word     | 1.07         | 11.13        | 9.79          | 1.15  |
| Write word    | 1.07         | 11.13        | 9.79          | 1.15  |
| `MOVEM` read  | 1.37         | 20.51        | 17.40         | 1.50  |
| `MOVEM` write | 1.46         | 19.76        | 17.53         | 1.23  |

### RAM mirrors

From the `ram_mirror` page. A hang is an access without DTACK, the watchdog resets the board then.

| CPU  | RAM             | Again at                                   | Hangs              |
|------|-----------------|--------------------------------------------|--------------------|
| Main | Work, `200000`  | `204000`                                   |                    |
| Main | Sprite, `c00000` | `c04000`. Nothing at `c0f000`              |                    |
| Main | Palette, `800000` | `802000`, `804000`, `810000`, `820000`   |                    |
| Main | TC0480SCP, `a00000` |                                        | `a1f000`, `90f000` |
| Sub  | Work, `100000`  | `104000`                                   | `109000`           |
| Sub  | Road, `300000`  | `302000`, `304000`, `308000`, `310000`     |                    |
| Sub  | Network, `500000` |                                          | `501000`           |

MAME has the TC0480SCP's RAM at `900000` too. The core does not hang at `900000`, `a1f000` and `500000`.

### Where the layers are

The columns are from raw captures. The road fills the lines from the first to the last column that the board shows,
which gives where the screen starts: 320 columns of 3.996 capture pixels.

- **The text of the TC0480SCP is where MAME has it. The backgrounds are 1 pixel left of MAME**, all four of them.
- **Sprites are in the same columns and lines as in MAME.**
- **The road is 1 pixel left of MAME**, as on S.C.I. when it is seen from the edge of the screen.
- BG2 with row zoom and the sprites behind the road are as in the core, and different in MAME.
- The fit of `/stats.json` is not good for this board (3.96 capture pixels for a pixel, match 0.7), so `/board.png`
  can be off by a pixel. Use `/image.png` for positions.

## Chase H.Q.

The sprites were measured on a US board (`chasehqu`) with a test ROM on the main CPU and an HDMI capture. That board is
damaged, see the end of this section. The rest is from the data of the ROMs and PROMs, the PALs of the CPU board and MAME. Where nothing
is known, the core does what was measured on S.C.I.

### Drawing a sprite

The words of a sprite are those of S.C.I., with 7 bits for both zooms (bits 9-15 of the first word, 0-6 of the second) and 11 for
the tile. Bits 9-13 of the third word and 11-15 of the last one do nothing. There are 256 sprites at `d00000`-`d007ff`, and they repeat every
2 KB. There is no end mark. Only pen 0 is transparent.

| Horizontal zoom | Size | Map ROM (B52-38) | Chunks of 16 x 16 | Graphics |
|---|---|---|---|---|
| 64-127 | 128 x 128 | `00000` + tile * 128 | 8 x 8 | B52-34 to 37 |
| 32-63 | 64 x 128 | `40000` + tile * 64 | 4 x 8 | B52-30 to 33 |
| 0-31 | 32 x 128 | `60000` + tile * 32 | 2 x 8 | B52-30 to 33 |

- **Position.** The first column is at X, and the 128 lines start at Y - 9, both as on S.C.I. (if the TC0100SCN has the same offset). A smaller
  sprite is at the end of the 128 lines. X and Y wrap at 512.
- **B52-49 is the horizontal zoom.** 16 bytes for each zoom, one for each slice of 8 pixels, and only the first 4 or 8 are used by
  the smaller sprites. A bit is 1 for a pixel that is left out, bit 0 is the left one. The rows have zoom + 1 pixels, and
  every byte is one of the patterns that the TC0380BSH of S.C.I. has for that number of pixels. A flip mirrors the sprite before this.
- **The groups of 4 bytes start with the second one** and end with the first, for 64 and 128 pixels. This is an inference: address A2 of the ROM is
  stuck low on the board, and it reads the groups 0, 2, 2, 0 (128 pixels) and 0, 0 (64). A3 is then the one of 1, 2, 3, 0. S.C.I. has the same for 64 pixels.
- **B52-50 is the vertical zoom.** The address is flip Y, 7 bits of zoom and 7 bits of position, like C09-16 but twice as
  large. There are always zoom + 1 lines, the last ones of the 128, also where the ROM has 4 for less. `ff` is none in S.C.I., but here it can be line 127 with bit
  7, which is set in the first line that is used. All 128 zooms were compared with the board, for sprites of 32 pixels.
- B52-51 has only flags for the 2nd and 3rd line, like bits 6 and 7 of C09-16.
- A later sprite is in front of an earlier one, also with another priority bit. Both priorities are in front of the tilemaps and behind the text. The road was
  not tested.

### Sprite timing

The level 4 interrupt is at the end of the picture, at line 240 (measured with a palette change, to half a line).

- **A new list is drawn and shown in every frame**, not in every second one.
- **The list is not copied.** The chip reads a sprite just before it is drawn. The first one is read 35.9 lines after the interrupt, at 13.7.
- **The rate is that of S.C.I.**, 2752 pixels in a line (43 readings of 64 pixels). A sprite of 128 x 128 takes 5.97 lines.
- **A sprite takes its width, 32, 64 or 128, times its lines, and at least 4 lines.** A smaller horizontal zoom, or not being on the screen, saves nothing.
- **The drawing ends at 7.6**, 256 lines after it started. That is 43 sprites of 128 x 128. The lines are drawn from the last one up, so a sprite that is not
  finished has only its lower part, and the ones after it are not drawn.
- **The frame buffers change between lines 7 and 8.** Lines 0 to 7 of the picture have the sprites of the frame before. A list that is
  written right after the interrupt before picture 1 is shown in lines 8 to 239 of picture 2, and in lines 0 to 7 of picture 3.
- A read of the sprite RAM takes the main CPU 13.2 clocks on average (`tst.w (a2)`), and 8 of the other RAMs. It does not depend on the drawing.

**Faults of the board:** A2 of B52-49 is stuck low, the road RAM is bad, and because of a fault at the palette bits 2, 3 and 7 of the colour
could not be measured.

A model with these rules, and with A2 low, has the same pixels as the board in 10 scenes: all sizes, flips, zooms, screen edges and sprites on top of each
other. So only the order of the groups is not confirmed. `util/sprite_model.py` has the model with the inferred order, and the sprites of the core are the same as it.

### Priority

The PROM B52-01 (IC7, 256 x 4) has 0 or 3 at each address, and only uses the lower half. It is
`(A0 | A1 & A6) & ~A4`. That is the order of S.C.I. if A0 and A1 are a pixel of a sprite with priority bit 0 and 1,
A4 is the text of the TC0100SCN and A6 is `RTB10`. The wiring is inferred from this. What selects between the road and
the tilemaps was not found.

### In the core

- The CPU gets to the sprite RAM with the timing of the TC0370MSO.
- The screen starts at the same column of the sprites, the road and the tilemaps as on S.C.I. So the tilemaps are 2 columns
  and the road is 1 column further left than in MAME.
- Ports 8 to 11 of the TC0040IOC are read by the game and give `ff`.
- The game copies its sprite list in the first 3 lines of vertical blank, in every second frame of play (in MAME).
- The game sets the volumes at `e400`-`e403` of the sound CPU much higher than the other games. The core has a lower gain for it, to be as loud as MAME.
- With DIP switch A:2 on the pedals are analog, with 3 bits of Gray code from `000` to `100`. The speed that the car
  gets to is different for each of the 8 positions (in MAME).
- There is no motor board. On the board nothing gives DTACK at `e00000` then (PAL B52-118), the core does. It also reads `55` at
  `e00203`, which the game waits for with the setting for the deluxe cabinet. The core uses some of the writes for rumble.

### Motor board commands

With both DIP switches A:1 and A:2 on, the game writes to `e00000`-`e003ff`. This is from the game code and a log of play in MAME, the
program of the motor board is not known. Bytes at odd addresses, a word has its low byte first:

| Address | Value |
|---|---|
| `e00001` | `ff` when the game starts to use the motors. The game only sends the rest while this is not 0 |
| `e00011`, `e00013` | Speed |
| `e00021` | What happens to the car. `08` on the road and `07`, `0c`, `0d` or `0e` off it, in every frame. `05` a bump, `0a` a crash. `09` was not seen |
| `e00203` | The game writes `aa`, the board answers `55` |

## Vibration outputs

Bits of the main CPU's control register, from the game code and logs of play in MAME:

| Game | Bit | |
|---|---|---|
| S.C.I. | 7 | On for 2 frames at a time while the car hits something. The service mode has a test for it, and one for the lamps on bits 5 and 6 |
| Double Axle | 2 | On for 60 frames or more. DIP switch B:5, where the version has it, turns it off. Power Wheels did not turn it on in a test drive on the core |
| Battle Shark | 2 | Only seen in the code. The service mode turns it on while the fire button is pressed |
| Chase H.Q. | none | Bits 5 and 6 are lamps |
| Racing Beat | none | |

## Sprite frame rate of the other Taito Z games

Only S.C.I. and the sprites of Chase H.Q. were measured on a board. The rest is from the board notes in MAME, the game code, and logs of
the sprite RAM for the first two minutes of each game's attract mode in MAME. So the rates in the last
column are what the **games** do. They show what the hardware does only where this is stated.

| Game               | Sprite hardware                          | Level 6                       | Sprites move every |
|--------------------|------------------------------------------|-------------------------------|--------------------|
| Continental Circus | TC0020VAR, 3x TC0050VDZ                  | Vblank, both CPUs             | frame              |
| Enforce            | TC0020VAR, 3x TC0050VDZ                  | Vblank, both CPUs             | frame              |
| Aqua Jack          | TC0020VAR, 3x TC0050VDZ                  | No handler                    | frame              |
| Space Gun          | Not listed, same list format as Aqua Jack | No handler                   | frame              |
| Chase H.Q.         | TC0020VAR, discrete logic, 16x 32K RAM   | Not used                      | second frame       |
| Night Striker      | Not listed, same zoom ROM as Chase H.Q.  | Reads the analog inputs       | frame              |
| Battle Shark       | TC0370MSO, TC0300FLA, TC0270MOD, TC0380BSH | Reads the analog inputs     | frame              |
| S.C.I.             | Same four as Battle Shark, 16x 32K RAM   | Start of a sprite cycle       | second frame       |
| Double Axle        | Same four as Battle Shark                | Writes the list to `c08000`   | second frame       |
| Racing Beat        | Same four as Battle Shark, 16x 32K RAM   | Start of a sprite cycle       | second frame       |

- **The boards with the TC0050VDZ cannot have a 30 Hz frame buffer.** The RAM on the video boards of
  Continental Circus and Enforce (ten 2K and two 8K chips) is too small for one, so the sprites must be drawn line
  by line, at 60 Hz. Aqua Jack has the same chips.
- **Only S.C.I., Double Axle and Racing Beat have a level 6 for the sprites** and a list select register. In
  Racing Beat level 6 (`007a98`) sets a counter to -1, and the level 4 handler (`00819a`) uses it to tell
  the two frames apart, like S.C.I. It then writes the list number to `b08000`.
- **Double Axle** copies `200058` to `c08000` in level 6 (`000c34`), but nothing in the code was found that
  sets `200058`, so it only uses one list. The counter that it increments is not read either.
- **Chase H.Q. limits itself to 30 Hz.** `040022` counts vblanks and only copies the list in even frames
  while the game is running. The count starts at any frame, so it does not know the phase of the
  hardware. On other screens it copies the list every frame. The hardware does flip every frame, that was measured.
- **Battle Shark and Night Striker** write one list every frame, without any reference to a cycle of two frames.
  Battle Shark has the same sprite chips as S.C.I., so either the flip rate is an option of the board or half
  of its positions are never shown. At the speed measured on S.C.I., 174 full-size sprites fit in one frame and
  the most that Battle Shark used was 137.

**No software configuration for the rate was found.** All writes of Battle Shark and S.C.I. outside of
plain RAM, palette and tilemap RAM were logged in MAME from reset and through two minutes of attract mode.

- Battle Shark writes nothing to the video board apart from the palette, the TC0100SCN and the 4KB of sprite RAM. It
  has no equivalent of `c08000`.
- The control register of the main CPU is different, but this does not select the rate. Battle Shark
  writes `0003` to `600000`, S.C.I. `001f` to `400000`. Racing Beat uses `01` and Double Axle `03`. On
  the S.C.I. board `0003` and `0001` change neither level 6 nor the frames where a sprite is visible
  (measured with the `q` command of `bus_probe`).
- The sub CPU of Battle Shark writes 0, 8 and 12 to `60000c` and 0 to `60000e`, which S.C.I. does not
  have. It clears and sets bit 3 at the end of its level 4 handler, so this looks like an interrupt acknowledge.
- **There are no commands in the sprite list**, unlike F2. The bits that MAME does not use (bits 9-13 of the third
  word, 13-15 of the fourth) are 0 in every entry of S.C.I., Night Striker and Racing Beat. In
  Battle Shark they are only set in entries with tile `7fff`, which are a grid of full-size
  sprites that covers the screen for 19 frames at a time, so probably a mask.
- Battle Shark and Night Striker fill the list from the end towards the start, and leave the last entry empty.
  Unused entries are `017f 0000 017f 0000`, which is tile 0 outside of the screen. Double Axle has the same
  ones, so this is not special to the 60 Hz games.

So if the Battle Shark board does flip every frame, that has to come from the board: a pin of one of the custom chips, a
PAL, or a different revision of a chip.

Not known: the flip rate of the Night Striker and Battle Shark boards, and which chip on the S.C.I.
board divides the frame rate by two. The source of level 6 on the S.C.I. board should lead to it.

## S.C.I. PAL equations

From the PAL dumps in `sci.zip`. There is no original source, the equations are
from MAME's jedutil with the signal names added. Every output is active low and
always enabled.

`!` is NOT, `&` is AND and `#` is OR. Names that start with `n` are active low, so
`!nAS` means that the address strobe is active.

Where the names come from:

- **Traced**: the connection was checked on a real board
- **Measured**: the only choice that fits the results of a test on a real board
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
| 22 | nLOCAL | Guess | `0xxxxx`, `2xxxxx`, `4xxxxx` and main RAM. Everything on the CPU board except shared RAM. It must be one of the DTACK inputs of IC22, because the main CPU gets a DTACK in exactly these areas even where there is no device (measured) |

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
| 16 | nEXT_EN | Guess | Allows automatic DTACK for `fxxxxx`. High without a motor board, because `fxxxxx` hangs (measured) |
| 18 | nDTACK_C | Guess | DTACK from an unknown source |
| 23 | nDTACK_D | Guess | DTACK from an unknown source |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nDTACK | Determined | To the main CPU, confirmed by the repair log |
| 17 | nVIDEO | Determined | `800000`, `a00000` and `c00000`, 256KB each. Everything on the video board |
| 19 | nEXT | Determined | `f00000-f3ffff`, the motor board of a moving cabinet. Not in MAME |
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
A14 is not connected, so each pair of 16KB blocks is the same RAM.

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | FC0 | Guess | FC0-FC2 could be in any order |
| 2 | A16 | Measured | Not used for ROM or road RAM, which both repeat when it is high |
| 3 | A15 | Determined | Splits local and shared RAM |
| 4 | A23 | Determined |  |
| 5 | A22 | Guess | Pins 5, 7, 8, 9 and 11 are always low, so they could be in any order |
| 6 | A21 | Determined |  |
| 7 | A20 | Guess |  |
| 8 | A19 | Guess |  |
| 9 | A18 | Guess |  |
| 10 | A17 | Measured | Not used for ROM, which repeats at `020000` |
| 11 | nAS | Guess |  |
| 13 | FC1 | Guess |  |
| 14 | FC2 | Guess |  |
| 23 | RW | Guess | High for reads, only used for ROM |

| Output | Signal | Source | Notes |
|---|---|---|---|
| 15 | nIACK | Determined | Low when FC0-FC2 are all high |
| 16 | nRAM0 | Determined | `200000-207fff`, local RAM |
| 18 | nSHARED | Traced | `208000-20ffff`, to TC0170ABT pin 95 |
| 19 | nROAD | Determined | `a00000-a1ffff`, TC0150ROD |
| 20 | nRAM1 | Determined | The same as nRAM0, possibly one for each 6264, or for the DTACK in IC3 |
| 21 | nROM | Determined | `000000-03ffff`, reads only |

```
!nIACK = FC0 & FC1 & FC2

!nRAM0 = !FC0 & !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS
       # !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC1
       # !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC2

!nSHARED = !FC0 & !A16 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS
         # !A16 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC1
         # !A16 & A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC2

!nROAD = !FC0 & A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS
       # A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC1
       # A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC2

!nRAM1 = !FC0 & !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS
       # !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC1
       # !A16 & !A15 & !A23 & !A22 & A21 & !A20 & !A19 & !A18 & !A17 & !nAS & !FC2

!nROM = !FC0 & !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & RW
      # !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & !FC1 & RW
      # !A23 & !A22 & !A21 & !A20 & !A19 & !A18 & !nAS & !FC2 & RW
```

### IC3, C09-22 (PAL16L8): sub CPU DTACK

A20 to A23 have to be low for an automatic DTACK. The sub CPU gets one at every address in
`000000-0fffff`, even where there is no ROM, and hangs at `100000` (measured). Local RAM then
has to get its DTACK from pin 16 or 18, probably from nRAM1 of IC2 (inferred).

| Input | Signal | Source | Notes |
|---|---|---|---|
| 1 | nIACK | Guess | From IC2 pin 15 |
| 2 | A20 | Measured | A20-A23 could be in any order |
| 3 | A21 | Measured | Same |
| 4 | A22 | Measured | Same |
| 5 | A23 | Measured | Same |
| 9 | nAS | Guess |  |
| 14 | RW | Guess |  |
| 16 | nDTACK_A | Guess | DTACK from an unknown source. A probe that was meant to be on this pin did not move for accesses to the road RAM |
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
        # nIACK & !A20 & !A21 & !A22 & !A23 & !nAS

!nVPA = !nIACK & !nAS & RW
```

### IC67, C09-19 (PAL16L8): video board, sprite section

The equations use pin numbers. Most of the signals are known now, see "Sprite RAM sharing with the
TC0370MSO": pin 1 is the sprite select, 2 is R/W, 3 and 4 are the data strobes, 5 is A15, 6 is Q2,
11 is SEL, 13 is the preset of the flip-flops, 14 is Q1 and 15 is DTACK.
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

Checked for continuity on the board (2026-12-21):

- IC67 pin 14 is IC66 (LS74) pin 5, the Q of its first flip-flop. IC67 pin 6 is IC66 pin 9, the Q of
  the second one. IC66 pins 6 and 8, the inverted outputs, go nowhere on IC67.
- IC66 pins 1 and 13, the clears of both flip-flops, are tied to +5 V.
- IC42 (LS157) pin 1, the select of the sprite RAM's address mux, is IC66 pin 11, the clock of the
  second flip-flop. It is not IC66 pin 3.
- IC46 (sprite RAM) pin 20, its chip enable, is tied to ground.
