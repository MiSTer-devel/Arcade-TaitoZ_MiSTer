# Taito Z System MiSTer Core

This is an FPGA implementation of the Taito Z arcade system for the MiSTer platform. The Taito Z system was used for arcade games from the late 1980s to early 1990s, most of them driving games. It has two 68000 CPUs, and features a road layer, large zoomed sprites, multiple scroll layers and ADPCM sample playback.

It is work in progress. Sprites only work on the boards with a TC0370MSO: S.C.I., Battle Shark, Double Axle and Racing Beat. The others have different sprite chips.

## Games

The hardware is different for each game. What is different is selected by the first byte of the MRA, see `rtl/game_board_config.sv`.

| Game | Status |
|------|--------|
| **Special Criminal Investigation** (1989) | Starts stage 1. Has an MRA |
| **Continental Circus** (1987) | Boots, but does not have its own buttons yet |
| **Chase H.Q.** (1988) | Boots, but does not have its own buttons yet |
| **Enforce** (1988) | Boots, but does not have its own buttons yet |
| **Battle Shark** (1989) | Boots, needs an ADC |
| **Night Striker** (1989) | Boots, needs an ADC |
| **Aqua Jack** (1990) | Boots, but does not have its own buttons yet |
| **Space Gun** (1990) | Stops at its EEPROM check, also needs an ADC |
| **Double Axle** (1991) | Black screen, needs a TC0480SCP |
| **Racing Beat** (1991) | Black screen, needs a TC0480SCP |

### MRAs

`make releases` writes the MRAs to `releases`, for the games in `util/mame2mra.toml` that are not commented out. The simulator can use them too:

    cd sim && make && ./sim "../releases/Special Criminal Investigation (World set 1).mra"

### Save States

Save states have the registers of both 68000s and of the chips, and all the RAM. The core stops at the first line after the picture, copies everything to DDR, and continues there. The 68000s save their own registers, with a level 7 interrupt (`rtl/savestate_m68k.sv`). The screen is black while the RAM is copied. The sprite frame buffers are saved too, they are most of the size.

## System Components

### CPU Architecture
- **Main and sub CPU**: Two Motorola 68000 running at 12MHz
- **Audio CPU**: Zilog Z80 for sound processing. Battle Shark and Space Gun do not have one
- **Sound Chips**: Yamaha YM2610 (OPNB) for FM synthesis and ADPCM playback

### Graphics Subsystem
- **TC0100SCN**: Tilemapping
- **TC0150ROD**: Road
- **TC0370MSO**: Reads the sprite list. `sprite_draw.sv` does the work of the TC0300FLA, TC0270MOD and TC0380BSH, with the frame buffers in DDR
- **TC0110PCR** or **TC0260DAR**: Palette
- **TC0170ABT**: Shares RAM between the two CPUs

### Audio Processing
- **TC0140SYT**: Sound communication interface between CPUs
- **YM2610**: 4-channel FM + 6-channel ADPCM-A + 1-channel ADPCM-B

## Credits

Many people, knowingly or not, contributed to this work.

- MAME project and all those who contributed to the Taito Z and F2 drivers: David Graves, Bryan McPhail, Brad Oliver, Andrew Prime, Brian Troha, Nicola Salmoria
- @sorgelig, for developing and maintaining MiSTer.
- @jotego, for the YM2610 implementation, various utility modules and lots of examples of 68000 usage.
- @ArtemioUrbina, for their support building MDfourier tests.
- The MiSTer FPGA discord server for support, advice and testing.

