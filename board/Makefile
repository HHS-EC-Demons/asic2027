# SPDX-License-Identifier: Apache-2.0
# builds our chip for an arty a7 35t, then runs bench.py on a simulation of this same netlist
# needs yosys, verilator and tools of openxc7

MUL ?= 9
DIV ?= 30
SEED ?= 1
KHZ := $(shell expr 100000 \* $(MUL) / $(DIV))
COMMIT := $(shell git rev-parse HEAD | cut -c 1-8)
PART := xc7a35tcsg324-1
DB ?= $(HOME)/openxc7/share/nextpnr/external/prjxray-db/artix7
SRC := ram.v bench.v xc7.v arty.v $(filter-out ../src/sram_bb.v,$(wildcard ../src/*.v))
B := build

# checks of one simulation each, so four of these run at once
core := memory,clock,loop,edges,flash,phy,i2c,spi
serial := serial,formats,rate,eeprom,flash-copy
names := names
digits := digits,listen,capture,openocd
desk := loop,flash
SIMS := core serial names digits desk

all: $(B)/bench.pyz sims
sims: $(SIMS:%=$(B)/%.txt) $(B)/host.txt
bit: $(B)/bench.pyz

$(B)/arty.json: $(SRC)
	mkdir -p $(B)
	yosys -p "read_verilog $(SRC); chparam -set MUL $(MUL) -set DIV $(DIV) -set COMMIT 32'h$(COMMIT) arty; \
	  synth_xilinx -flatten -abc9 -arch xc7 -top arty; write_json $@; tee -o $(B)/cells.txt stat" > $(B)/yosys.log 2>&1 \
	  || (tail -40 $(B)/yosys.log; rm -f $@; exit 1)

$(B)/arty.fasm: $(B)/arty.json arty.xdc
	nextpnr-xilinx --device $(PART) -o xdc=arty.xdc -o fasm=$@ --json $< --report $(B)/report.json --seed $(SEED) \
	  > $(B)/pnr.log 2>&1 || (tail -60 $(B)/pnr.log; rm -f $@; exit 1)

$(B)/arty.bit: $(B)/arty.fasm
	fasm2frames --part $(PART) --db-root $(DB) $< > $(B)/arty.frames
	xc7frames2bit --part_file $(DB)/$(PART)/part.yaml --part_name $(PART) --frm_file $(B)/arty.frames --output_file $@

$(B)/bench.pyz: $(B)/arty.bit pack.py bench.py checks.py line.py pi.py
	python3 pack.py $< $(KHZ) $@

# netlist from above, with its pads as plain ports
$(B)/world.v: $(B)/arty.json sim/pads.py
	python3 sim/pads.py arty $< $(B)/sim.json $(B)/pads.h
	yosys -q -p "read_json $(B)/sim.json; read_verilog +/xilinx/cells_sim.v; blackbox RAMB18E1 RAMB36E1; \
	  hierarchy -top arty; proc; flatten; splitnets; opt_clean -purge; write_verilog -noattr $@"

$(B)/world: $(B)/world.v sim/bram.v sim/world.cpp
	verilator --cc --exe --build -j 3 -O3 --x-assign fast --x-initial fast -Wno-fatal -Wno-lint -Wno-style \
	  --output-split 20000 --top-module arty -Mdir $(B)/obj -CFLAGS "-O2 -march=native -std=c++17 -I.." -o ../world \
	  $(B)/world.v sim/bram.v $(CURDIR)/sim/world.cpp > $(B)/verilator.log 2>&1 || (tail -40 $(B)/verilator.log; exit 1)

$(B)/%.txt: $(B)/world bench.py checks.py line.py sim/model.py
	COMMIT=$(COMMIT) python3 -B bench.py --model $(B)/world chicago --only $($*) --seed $(SEED) --log $(B)/$*.log \
	  > $@ 2>&1; s=$$?; cat $@; exit $$s

# a board with no raspberry pi, tried with our one file build
$(B)/desk.txt: $(B)/world $(B)/bench.pyz sim/model.py
	PYTHONPATH=sim python3 -B $(B)/bench.pyz --model $(B)/world desk --only $(desk) --seed $(SEED) --log $(B)/desk.log \
	  > $@ 2>&1; s=$$?; cat $@; exit $$s

# serial and raspberry pi code of our script against headers and a fake board of this linux computer
$(B)/host.txt: $(B)/bench.pyz sim/host.py
	python3 -B sim/host.py $(B)/bench.pyz > $@ 2>&1; s=$$?; cat $@; exit $$s

clean:
	rm -rf $(B)

.PHONY: all bit sims clean
.DELETE_ON_ERROR:
