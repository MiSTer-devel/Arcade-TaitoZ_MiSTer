CC = m68k-elf-gcc
OBJCOPY = m68k-elf-objcopy
OBJDUMP = m68k-elf-objdump
MAME = ../util/taito_emu
PYTHON = uv run --no-project
SPLIT_ROM = $(PYTHON) ../util/split_rom.py
VASM = ../util/vasmz80_oldstyle
MISTER_HOSTNAME=mister-dev


TARGET = sci_test

SRCS =  init.c main.c util.c page.c
SRCS += interrupts_default.c debug_link.c tilemap.c input.c color.c printf/printf.c
SRCS += obj_test.c audio_240p.c tc0360pri.c crc16.c

SRCS += pages/access_timing.c
SRCS += pages/debug_link_test.c
SRCS += pages/sound_test.c
SRCS += pages/finalb_obj.c
SRCS += pages/general_360pri.c
SRCS += pages/row_480scp.c
SRCS += pages/zoom_480scp.c
SRCS += pages/general_480scp.c
SRCS += pages/align_430grw.c
SRCS += pages/obj_cmd_test.c
SRCS += pages/general_100scn.c
SRCS += pages/obj_test1.c
SRCS += pages/obj_test2.c
SRCS += pages/obj_latching.c
SRCS += pages/obj_test3.c
SRCS += pages/obj_position.c
SRCS += pages/obj_spooky.c

# These need a TC0200OBJ, which is only on F2 boards
TC0200OBJ_SRCS =  obj_test.c pages/finalb_obj.c pages/obj_cmd_test.c pages/obj_test1.c
TC0200OBJ_SRCS += pages/obj_test2.c pages/obj_latching.c pages/obj_test3.c
TC0200OBJ_SRCS += pages/obj_position.c pages/obj_spooky.c

ifeq ($(TARGET),sci_test)
SRCS := $(filter-out $(TC0200OBJ_SRCS), $(SRCS))
endif

CHR = font.chr 
ASM = savestate.s
AUDIO_ASM = artemio/sound.asm

# The RAM test can't depend on any RAM working, so it does not use any C.
# The sound CPU is not used, so it does not have a ROM.
ifeq ($(TARGET),sci_ramtest)
SRCS =
CHR =
ASM = ramtest/main_sci.s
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
GLOBAL_DEPS = Makefile

ifeq ($(TARGET),sci_ramtest)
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
SUB_ASM       = sub_sci.s
DEFINES += -DGAME_SCI=1
else ifeq ($(TARGET),sci_ramtest)
GAME = sci
CPU_ROM_LOW   = c09-37.43
CPU_ROM_HIGH  = c09-38.40
CPU_ROM_SIZE  = 0x20000
SUB_ROM_LOW   = c09-33.6
SUB_ROM_HIGH  = c09-32.5
SUB_ROM_SIZE  = 0x10000
SUB_ASM       = ramtest/sub_sci.s
else ifeq ($(TARGET),finalb_test)
GAME = finalb
CPU_ROM_LOW   = b82-09.ic23
CPU_ROM_HIGH  = b82-17.ic11
AUDIO_CPU_ROM = b82_10.ic5
CPU_ROM_SIZE  = 0x40000
DEFINES += -DGAME_FINALB=1
else ifeq ($(TARGET),ssi_test)
GAME = ssi
CPU_ROM_LOW   = c64_15-1.ic9 
CPU_ROM_HIGH  = c64_16-1.ic8
AUDIO_CPU_ROM = c64-09.13
CPU_ROM_SIZE  = 0x40000
DEFINES += -DGAME_SSI=1
else ifeq ($(TARGET),qjinsei_test)
GAME = qjinsei
CPU_ROM_LOW   = d48-09 
CPU_ROM_HIGH  = d48-10
AUDIO_CPU_ROM = d48-11 
CPU_ROM_SIZE  = 0x40000
DEFINES += -DGAME_QJINSEI=1
else ifeq ($(TARGET),driftout_test)
GAME = driftout
CPU_ROM_LOW   = ic46.rom
CPU_ROM_HIGH  = ic45.rom
AUDIO_CPU_ROM = do_50.rom
CPU_ROM_SIZE  = 0x40000
DEFINES += -DGAME_DRIFTOUT=1
else ifeq ($(TARGET),deadconx_test)
GAME = deadconxj
CPU_ROM_LOW   = d28-06.3
CPU_ROM_HIGH  = d28-07.5
AUDIO_CPU_ROM = d28-10.6
CPU_ROM_SIZE  = 0x40000
DEFINES += -DGAME_DEADCONX=1
else
error
endif

GAME_DIR = $(BUILD_DIR)/$(GAME)
BUILT_BINS = $(addprefix $(GAME_DIR)/, $(CPU_ROM_LOW) $(CPU_ROM_HIGH) $(AUDIO_CPU_ROM) $(SUB_ROM_LOW) $(SUB_ROM_HIGH))

ROMPATH = ../$(BUILD_DIR);../$(ROM_DIR)

all: $(BUILT_BINS)

$(BUILD_DIR)/cpu.bin: $(BUILD_DIR)/cpu.elf
	$(OBJCOPY) -O binary $< $@

$(GAME_DIR)/$(CPU_ROM_HIGH): $(BUILD_DIR)/cpu.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 1 $(CPU_ROM_SIZE)

$(GAME_DIR)/$(CPU_ROM_LOW): $(BUILD_DIR)/cpu.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 0 $(CPU_ROM_SIZE)

ifneq ($(SUB_ASM),)
$(BUILD_DIR)/sub.bin: $(SUB_ASM) $(GLOBAL_DEPS) | $(BUILD_DIRS)
	$(CC) -march=68000 -nostdlib -Wl,-Ttext=0,--build-id=none -Wl,-e,start -o $(BUILD_DIR)/sub.elf $<
	$(OBJCOPY) -O binary -j .text $(BUILD_DIR)/sub.elf $@

$(GAME_DIR)/$(SUB_ROM_HIGH): $(BUILD_DIR)/sub.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 1 $(SUB_ROM_SIZE)

$(GAME_DIR)/$(SUB_ROM_LOW): $(BUILD_DIR)/sub.bin | $(GAME_DIR)
	$(SPLIT_ROM) $@ $< 2 0 $(SUB_ROM_SIZE)
endif

ifneq ($(AUDIO_ASM),)
$(GAME_DIR)/$(AUDIO_CPU_ROM): $(AUDIO_ASM) $(GLOBAL_DEPS) | $(GAME_DIR)
	$(VASM) -Fbin -nosym -chklabels -o $@ $<
endif


$(BUILD_DIR)/%.o: %.c $(GLOBAL_DEPS) | $(BUILD_DIRS)
	@echo $@
	@$(CC) -MMD -o $@ $(CFLAGS) -c $<

$(BUILD_DIR)/%.o: %.s $(GLOBAL_DEPS) | $(BUILD_DIRS)
	@echo $@
	@$(CC) -MMD -o $@ $(CFLAGS) -c $<

$(BUILD_DIR)/%.o: %.chr $(GLOBAL_DEPS) | $(BUILD_DIRS)
	$(OBJCOPY) -I binary -O default $< $@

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

picorom: $(BUILT_BINS)
	picorom reset cpu_high low
	picorom upload cpu_low $(GAME_DIR)/$(CPU_ROM_LOW)
	picorom upload cpu_high $(GAME_DIR)/$(CPU_ROM_HIGH)
	#picorom upload audio_cpu $(GAME_DIR)/$(AUDIO_CPU_ROM) 1mbit
	picorom reset cpu_high z

mister: $(BUILD_DIR)/$(TARGET).zip

.PHONY: run debug picorom mister

-include $(OBJS:o=d)
