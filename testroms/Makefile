CC = m68k-elf-gcc
OBJCOPY = m68k-elf-objcopy
OBJDUMP = m68k-elf-objdump
MAME = ../util/taito_emu
PYTHON = uv run --no-project
SPLIT_ROM = $(PYTHON) ../util/split_rom.py
Z80ASM = z80asm
MISTER_HOSTNAME=mister-dev

# Set this to a machine, as user@host, to use the PicoROMs that are connected to it instead of local
# ones. It needs picorom in its path or in ~/.local/bin
PICOROM_HOST =


TARGET = sci_test

SRCS =  init.c main.c util.c page.c
SRCS += interrupts_default.c debug_link.c tilemap.c input.c color.c printf/printf.c
SRCS += audio_240p.c tc0360pri.c crc16.c report.c sub_cpu.c

SRCS += pages/access_timing.c
SRCS += pages/debug_link_test.c
SRCS += pages/ram_mirror.c pages/sub_control.c pages/sprite_ctrl.c
SRCS += pages/shared_timing.c pages/road_test.c pages/video_tune.c
SRCS += pages/sound_test.c

ifeq ($(TARGET),dblaxle_test)
SRCS += pages/general_480scp.c pages/row_480scp.c pages/zoom_480scp.c
else
SRCS += pages/bus_scan.c pages/bus_probe.c pages/general_100scn.c
endif

CHR = font.chr 
ASM = savestate.s shared_access.s
ifneq ($(TARGET),dblaxle_test)
ASM += probe.s
endif
AUDIO_ASM = artemio/sound.asm

# The RAM test can't depend on any RAM working, so it does not use any C.
# The sound CPU is not used, so it does not have a ROM.
ifneq ($(filter %_ramtest,$(TARGET)),)
SRCS =
CHR =
ASM = ramtest/main_$(TARGET:_ramtest=).s
AUDIO_ASM =
endif

# Only needs the main CPU and the sprite RAM
ifeq ($(TARGET),chasehq_sprite)
SRCS =
CHR =
ASM = sprite/main_chasehq.s
AUDIO_ASM =
endif

BUILD_DIR = build/$(TARGET)

# START_PAGE=name selects the first page that is shown, it has its own build directory
ifneq ($(START_PAGE),)
BUILD_DIR := $(BUILD_DIR)_$(START_PAGE)
endif

ROM_DIR = ../roms

OBJS = $(addprefix $(BUILD_DIR)/, $(SRCS:c=o)) \
	   $(addprefix $(BUILD_DIR)/, $(CHR:chr=o)) \
	   $(addprefix $(BUILD_DIR)/, $(ASM:s=o))
BUILD_DIRS = $(sort $(dir $(OBJS))) 
GLOBAL_DEPS = Makefile shared_access.inc probe_access.inc

ifneq ($(filter %_ramtest,$(TARGET)),)
GLOBAL_DEPS += font.chr $(wildcard ramtest/*.inc)
endif

DEFINES = -DPRINTF_SUPPORT_DECIMAL_SPECIFIERS=0 \
	-DPRINTF_SUPPORT_EXPONENTIAL_SPECIFIERS=0 \
	-DPRINTF_SUPPORT_LONG_LONG=0 \
	-DPRINTF_ALIAS_STANDARD_FUNCTION_NAMES=1 \
	-DPRINTF_ALIAS_STANDARD_FUNCTION_NAMES_HARD=1

ifneq ($(START_PAGE),)
DEFINES += -DSTART_PAGE=\"$(START_PAGE)\"
endif

CFLAGS = -march=68000 -ffreestanding $(DEFINES) -O2 --std=c2x -g
LIBS = -lgcc
LDFLAGS = -march=68000 -static -nostdlib -g


ifeq ($(TARGET),sci_test)
GAME = sci
CPU_ROM_LOW   = c09-37.43
CPU_ROM_HIGH  = c09-38.40
AUDIO_CPU_ROM = c09-34.31
CPU_ROM_SIZE  = 0x20000
SUB_ROM_LOW   = c09-33.6
SUB_ROM_HIGH  = c09-32.5
SUB_ROM_SIZE  = 0x10000
SUB_ASM       = sub_main.s
DEFINES += -DGAME_SCI=1
else ifeq ($(TARGET),dblaxle_test)
GAME = dblaxle
CPU_ROM_LOW   = c78_49-1.2
CPU_ROM_HIGH  = c78_51-1.4
AUDIO_CPU_ROM = c78-34.c42
CPU_ROM_SIZE  = 0x20000
SUB_ROM_LOW   = c78-30-1.35
SUB_ROM_HIGH  = c78-31-1.36
SUB_ROM_SIZE  = 0x20000
SUB_ROM_BITS  = 1MBit
MRA           = ../releases/Double Axle (US, Rev 1).mra
SUB_ASM       = sub_main.s
SUB_ASFLAGS   = -Wa,--defsym,GAME_DBLAXLE=1
DEFINES += -DGAME_DBLAXLE=1
else ifeq ($(TARGET),sci_ramtest)
GAME = sci
CPU_ROM_LOW   = c09-37.43
CPU_ROM_HIGH  = c09-38.40
CPU_ROM_SIZE  = 0x20000
SUB_ROM_LOW   = c09-33.6
SUB_ROM_HIGH  = c09-32.5
SUB_ROM_SIZE  = 0x10000
SUB_ASM       = ramtest/sub_sci.s
else ifneq ($(filter chasehq_ramtest chasehq_sprite,$(TARGET)),)
# The names of the US version. The other versions have the same sockets, only IC36 and IC29 are different
GAME = chasehq
CPU_ROM_LOW   = b52-138.36
CPU_ROM_HIGH  = b52-135.29
CPU_ROM_SIZE  = 0x20000
SUB_ROM_LOW   = b52-132.39
SUB_ROM_HIGH  = b52-133.55
SUB_ROM_SIZE  = 0x10000
SUB_ASM       = ramtest/sub_chasehq.s
PICOROM_RESET = cpub_1
else
$(error Unknown TARGET "$(TARGET)")
endif

SUB_ROM_BITS ?= 512KBit

# What to upload for "make picorom", as "device file size". The device in PICOROM_RESET is the one
# with its reset pin connected to the board.
PICOROM_RESET ?= cpua_low0
PICOROM_UPLOADS  = "cpua_low0 $(CPU_ROM_LOW) 1MBit" "cpua_low1 $(CPU_ROM_HIGH) 1MBit"
PICOROM_UPLOADS += "cpub_0 $(SUB_ROM_LOW) $(SUB_ROM_BITS)" "cpub_1 $(SUB_ROM_HIGH) $(SUB_ROM_BITS)"

GAME_DIR = $(BUILD_DIR)/$(GAME)
BUILT_BINS = $(addprefix $(GAME_DIR)/, $(CPU_ROM_LOW) $(CPU_ROM_HIGH) $(AUDIO_CPU_ROM) $(SUB_ROM_LOW) $(SUB_ROM_HIGH))

ROMPATH = ../$(BUILD_DIR);../$(ROM_DIR)

all: $(BUILT_BINS)

# The MRA of the game with the test ROMs in it, for the simulator: ./sim --load-mra ../testroms/build/dblaxle_test/test.mra
ifneq ($(MRA),)
all: $(BUILD_DIR)/test.mra
$(BUILD_DIR)/test.mra: Makefile | $(BUILD_DIRS)
	sed $(foreach rom,$(CPU_ROM_LOW) $(CPU_ROM_HIGH) $(SUB_ROM_LOW) $(SUB_ROM_HIGH),-e 's/crc="[0-9a-f]*" name="$(rom)"/name="$(GAME)\/$(rom)"/') "$(MRA)" > $@
endif

$(BUILD_DIR)/cpu.bin: $(BUILD_DIR)/cpu.elf
	$(OBJCOPY) -O binary $< $@

$(GAME_DIR)/$(CPU_ROM_HIGH): $(BUILD_DIR)/cpu.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 1 $(CPU_ROM_SIZE)

$(GAME_DIR)/$(CPU_ROM_LOW): $(BUILD_DIR)/cpu.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 0 $(CPU_ROM_SIZE)

ifneq ($(SUB_ASM),)
$(BUILD_DIR)/sub.bin: $(SUB_ASM) $(GLOBAL_DEPS) | $(BUILD_DIRS)
	$(CC) -march=68000 $(SUB_ASFLAGS) -nostdlib -Wl,-Ttext=0,--build-id=none -Wl,-e,start -o $(BUILD_DIR)/sub.elf $<
	$(OBJCOPY) -O binary -j .text $(BUILD_DIR)/sub.elf $@

$(GAME_DIR)/$(SUB_ROM_HIGH): $(BUILD_DIR)/sub.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 1 $(SUB_ROM_SIZE)

$(GAME_DIR)/$(SUB_ROM_LOW): $(BUILD_DIR)/sub.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 0 $(SUB_ROM_SIZE)
endif

ifneq ($(AUDIO_ASM),)
$(GAME_DIR)/$(AUDIO_CPU_ROM): $(AUDIO_ASM) $(GLOBAL_DEPS) | $(GAME_DIR)
	$(Z80ASM) -I $(dir $<) -o $@ $<
endif


$(BUILD_DIR)/%.o: %.c $(GLOBAL_DEPS) | $(BUILD_DIRS)
	@echo $@
	@$(CC) -MMD -o $@ $(CFLAGS) -c $<

$(BUILD_DIR)/%.o: %.s $(GLOBAL_DEPS) | $(BUILD_DIRS)
	@echo $@
	@$(CC) -MMD -o $@ $(CFLAGS) -c $<

$(BUILD_DIR)/%.o: %.chr $(GLOBAL_DEPS) | $(BUILD_DIRS)
	$(OBJCOPY) -I binary -O elf32-m68k $< $@

$(BUILD_DIR)/cpu.elf: $(OBJS) $(GAME).ld
	@echo $@
	@$(CC) -T $(GAME).ld -o $@ $(LDFLAGS) $(OBJS) $(LIBS)
	@$(OBJDUMP) -d -S $@ > $(BUILD_DIR)/cpu.asm

$(BUILD_DIRS):
	mkdir -p $@

$(GAME_DIR):
	mkdir -p $@

$(BUILD_DIR)/$(TARGET).zip: $(BUILT_BINS)
	zip -j $(BUILD_DIR)/$(TARGET).zip $^



debug: $(BUILT_BINS)
	mkdir -p mame
	cd mame && ../$(MAME) -window -nomaximize -resolution0 640x480 -prescale 2 -debug -debugscript ../debugscript.txt -rompath "$(ROMPATH)" $(GAME)

run: $(BUILT_BINS)
	mkdir -p mame
	cd mame && ../$(MAME) -window -nomaximize -resolution0 640x480 -rompath "$(ROMPATH)" $(GAME)

# The board is held in reset during the upload, and stays in reset if it fails. The images are not
# stored in flash.
PICOROM_COMMANDS = set -e; picorom reset $(PICOROM_RESET) low; \
	for args in $(PICOROM_UPLOADS); do picorom upload $$args; done; \
	picorom reset $(PICOROM_RESET) z

picorom: $(BUILT_BINS)
ifeq ($(PICOROM_HOST),)
	cd $(GAME_DIR) && sh -c '$(PICOROM_COMMANDS)'
else
	ssh $(PICOROM_HOST) 'mkdir -p picorom_upload'
	scp -q $(BUILT_BINS) $(PICOROM_HOST):picorom_upload/
	ssh $(PICOROM_HOST) 'PATH="$$HOME/.local/bin:$$PATH"; cd picorom_upload && sh -c '"'"'$(PICOROM_COMMANDS)'"'"
endif

mister: $(BUILD_DIR)/$(TARGET).zip

.PHONY: run debug picorom mister

-include $(OBJS:o=d)
