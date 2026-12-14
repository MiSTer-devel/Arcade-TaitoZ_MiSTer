# Tests for rtl/tc0170abt.sv, run with make. The second one needs the m68k-elf tools, as in testroms.
#
#   replay  the module alone, with the selects that were captured on a board
#   cpus    two 68000s running a program that uses the shared RAM

RTL = ../../rtl
FX68K = $(RTL)/fx68k/hdl

VERILATOR = verilator
VERILATOR_ARGS = --cc --exe --build -Wno-TIMESCALEMOD
CC = m68k-elf-gcc
OBJCOPY = m68k-elf-objcopy

CPUS_SRC = $(FX68K)/verilator/fx68k.sv $(FX68K)/verilator/fx68kAlu.sv $(FX68K)/verilator/uaddrPla.sv \
	$(RTL)/savestates.sv $(RTL)/ram.sv

all: replay cpus

replay: obj/replay/replay
	$< captures.txt

cpus: obj/cpus/cpus obj/main.hex obj/sub.hex microrom.mem nanorom.mem
	$<

obj/replay/replay: abt_replay.sv $(RTL)/tc0170abt.sv replay.cpp Makefile
	@mkdir -p $(@D)
	$(VERILATOR) $(VERILATOR_ARGS) -Mdir $(@D) --top abt_replay -o $(@F) $(filter %.sv %.cpp, $^)

obj/cpus/cpus: $(CPUS_SRC) abt_cpus.sv $(RTL)/tc0170abt.sv cpus.cpp Makefile
	@mkdir -p $(@D)
	$(VERILATOR) $(VERILATOR_ARGS) -Wno-fatal -Mdir $(@D) --top abt_cpus -o $(@F) $(filter %.sv %.cpp, $^)

obj/main.elf: FLAGS =
obj/sub.elf: FLAGS = -Wa,--defsym,SUB=1
obj/%.elf: cpus.s ../../testroms/shared_access.inc
	@mkdir -p $(@D)
	$(CC) -march=68000 -nostdlib -Wl,-Ttext=0,--build-id=none -Wl,-e,start $(FLAGS) -o $@ $<

obj/%.hex: obj/%.elf
	$(OBJCOPY) -O binary -j .text $< obj/$*.bin
	xxd -p -c 2 obj/$*.bin > $@

%.mem: $(FX68K)/%.mem
	cp $< $@

clean:
	rm -rf obj microrom.mem nanorom.mem

.PHONY: all replay cpus clean
.SECONDARY:
