# Test for rtl/tc0150rod.sv, run with make. It draws the scenes of util/road_test.py and compares them
# with util/road_model.py, which is what was measured on a board. It needs uv, for numpy, and the road
# ROM in roms/sci.zip.

RTL = ../../rtl
UTIL = ../../util
ROMS = ../../roms/sci.zip

VERILATOR = verilator
VERILATOR_ARGS = --cc --exe --build -O3 -CFLAGS -O2 -Wno-TIMESCALEMOD
PYTHON = uv run --no-project --with numpy

all: obj/rod_test obj/scenes.bin
	obj/rod_test obj/road.rom obj/scenes.bin

obj/rod_test: rod_test.sv $(RTL)/tc0150rod.sv $(RTL)/savestates.sv $(RTL)/ram.sv rod_test.cpp Makefile
	@mkdir -p $(@D)
	$(VERILATOR) $(VERILATOR_ARGS) -Wno-fatal -Mdir $(@D) --top rod_test -o $(@F) $(filter %.sv %.cpp, $^)

obj/scenes.bin: scenes.py $(UTIL)/road_test.py $(UTIL)/road_model.py $(ROMS)
	@mkdir -p $(@D)
	$(PYTHON) scenes.py $(ROMS) obj/road.rom $@

clean:
	rm -rf obj

.PHONY: all clean
