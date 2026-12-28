# SPDX-License-Identifier: Apache-2.0
# builds our chip for one board, then runs bench.py on a simulation of this same netlist
# make BOARD=arty, or acorn or basys3, needs yosys, verilator and tools of openxc7

BOARD ?= arty
ifeq ($(BOARD),acorn)
PART := xc7a200tfbg484-3
IN := 200
MUL ?= 6
DIV ?= 40
WIRES := adelaide
else
PART := $(if $(filter basys3,$(BOARD)),xc7a35tcpg236-1,xc7a35tcsg324-1)
IN := 100
MUL ?= 9
DIV ?= 30
WIRES := $(if $(filter basys3,$(BOARD)),desk,chicago)
endif
SEED ?= 1
KHZ := $(shell expr $(IN) \* 1000 \* $(MUL) / $(DIV))
COMMIT := $(shell git rev-parse HEAD | cut -c 1-8)
DB ?= $(HOME)/openxc7/share/nextpnr/external/prjxray-db/artix7
SRC := ram.v bench.v xc7.v $(BOARD).v $(filter-out ../src/sram_bb.v,$(wildcard ../src/*.v))
B := build/$(BOARD)

# checks of one simulation each, so four of these run at once
core := memory,clock,loop,edges,flash,phy,i2c,spi
serial := serial,formats,rate,eeprom,flash-copy
names := names
digits := digits,listen,capture,openocd
desk := loop,flash
SIMS := $(if $(filter desk,$(WIRES)),core digits,core serial names digits)

all: $(B)/bench_$(BOARD).pyz sims
sims: $(SIMS:%=$(B)/%.txt) $(if $(filter arty,$(BOARD)),$(B)/desk.txt $(B)/host.txt)
bit: $(B)/bench_$(BOARD).pyz

$(B)/net.json: $(SRC)
	mkdir -p $(B)
	yosys -p "read_verilog $(SRC); chparam -set MUL $(MUL) -set DIV $(DIV) -set COMMIT 32'h$(COMMIT) $(BOARD); \
	  synth_xilinx -flatten -abc9 -arch xc7 -top $(BOARD); write_json $@; tee -o $(B)/cells.txt stat" \
	  > $(B)/yosys.log 2>&1 || (tail -40 $(B)/yosys.log; exit 1)

$(B)/net.fasm: $(B)/net.json $(BOARD).xdc
	nextpnr-xilinx --device $(PART) -o xdc=$(BOARD).xdc -o fasm=$@ --json $< --report $(B)/report.json --seed $(SEED) \
	  > $(B)/pnr.log 2>&1 || (tail -60 $(B)/pnr.log; exit 1)

$(B)/board.bit: $(B)/net.fasm
	fasm2frames --part $(PART) --db-root $(DB) $< > $(B)/net.frames
	xc7frames2bit --part_file $(DB)/$(PART)/part.yaml --part_name $(PART) --frm_file $(B)/net.frames --output_file $@

$(B)/bench_$(BOARD).pyz: $(B)/board.bit pack.py bench.py checks.py line.py pi.py
	python3 -B pack.py $(BOARD) $< $(KHZ) $@

# netlist from above, with its pads as plain ports
$(B)/world.v: $(B)/net.json sim/pads.py
	python3 sim/pads.py $(BOARD) $< $(B)/sim.json $(B)/pads.h
	yosys -q -p "read_json $(B)/sim.json; read_verilog +/xilinx/cells_sim.v; blackbox RAMB18E1 RAMB36E1; \
	  hierarchy -top $(BOARD); proc; flatten; splitnets; opt_clean -purge; write_verilog -noattr $@"

$(B)/world: $(B)/world.v sim/bram.v sim/world.cpp
	verilator --cc --exe --build -j 3 -O3 --x-assign fast --x-initial fast -Wno-fatal -Wno-lint -Wno-style \
	  --output-split 20000 --top-module $(BOARD) --prefix Vboard -Mdir $(B)/obj -o ../world \
	  -CFLAGS "-O2 -march=native -std=c++17 -I.." $(B)/world.v sim/bram.v $(CURDIR)/sim/world.cpp \
	  > $(B)/verilator.log 2>&1 || (tail -40 $(B)/verilator.log; exit 1)

$(B)/%.txt: $(B)/world bench.py checks.py line.py sim/model.py
	COMMIT=$(COMMIT) python3 -B bench.py --board $(BOARD) --model $(B)/world $(WIRES) --only $($*) --seed $(SEED) \
	  --log $(B)/$*.log > $@ 2>&1; s=$$?; cat $@; exit $$s

# a board with no raspberry pi, tried with our one file build
$(B)/desk.txt: $(B)/world $(B)/bench_$(BOARD).pyz sim/model.py
	PYTHONPATH=sim python3 -B $(B)/bench_$(BOARD).pyz --model $(B)/world desk --only $(desk) --seed $(SEED) \
	  --log $(B)/desk.log > $@ 2>&1; s=$$?; cat $@; exit $$s

# serial and raspberry pi code of our script against headers and a fake board of this linux computer
$(B)/host.txt: $(B)/bench_$(BOARD).pyz sim/host.py
	python3 -B sim/host.py $< > $@ 2>&1; s=$$?; cat $@; exit $$s

clean:
	rm -rf build

.PHONY: all bit sims clean
.DELETE_ON_ERROR:
