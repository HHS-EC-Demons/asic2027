# SPDX-License-Identifier: Apache-2.0
# builds our chip for one board, reads its bitstream back, then runs bench.py on a simulation of this circuit
# make BOARD=arty, or acorn, basys3 or pair, needs yosys, verilator and tools of openxc7
# pair is an acorn with two of our chips, each on a clock of its own
# make BOARD=acorn DIV=40 NAME=acorn30 runs our chip at 30 and not 60 mhz

BOARD ?= arty
NAME ?= $(BOARD)
ifneq ($(filter acorn pair,$(BOARD)),)
PART := xc7a200tfbg484-3
IN := 200
MUL ?= 6
DIV ?= 20
WIRES := adelaide
else
PART := $(if $(filter basys3,$(BOARD)),xc7a35tcpg236-1,xc7a35tcsg324-1)
IN := 100
MUL ?= 9
DIV ?= 30
WIRES := $(if $(filter basys3,$(BOARD)),desk,chicago)
endif
SEED ?= 1
# placements to try, pick.py keeps one of these
TRY ?= 1 2 3 4
KHZ := $(shell expr $(IN) \* 1000 \* $(MUL) / $(DIV))
COMMIT := $(shell git rev-parse HEAD | cut -c 1-8)
DB ?= $(HOME)/openxc7/share/nextpnr/external/prjxray-db/artix7
TOP := $(if $(filter pair,$(BOARD)),pair/mate.v pair/pair.v,$(BOARD).v)
XDC := $(if $(filter pair,$(BOARD)),acorn,$(BOARD)).xdc
CLOCKS := $(KHZ) $(if $(filter pair,$(BOARD)),59649)
SRC := ram.v bench.v xc7.v $(TOP) $(filter-out ../src/sram_bb.v,$(wildcard ../src/*.v))
B := build/$(NAME)
PACK := $(B)/bench_$(NAME).pyz
DRAWN := lottery.py lottery.csv ../signals/cases.py ../signals/readers.py ../signals/traffic.py \
  pair.py frames.py pair.csv tight.py tight.csv ears.py ../learn/tracks.py ../invented/draw.py ../tools/describe.py ../tools/lines.py ../tools/sheet.py

# LONG=1 plays all senders and not just a few, a third of these in each of three simulations
LONG ?=
PARTS := $(if $(LONG),0 1 2)

# circuit to simulate, readback comes from a finished bitstream and world from a netlist before placement
SIM ?= readback
# processor which runs this simulation
CPU ?= native

# checks of one simulation each, so four of these run at once
core := memory,host,clock,loop,edges,pads,flash,silent,phy,i2c,spi
serial := serial,formats,rate,eeprom,flash-copy
names := names
nine := nine,reply
played := played
lottery := lottery,lottery-inside
tight := tight
$(foreach p,$(PARTS),$(eval played_$(p) := played))
digits := digits,listen,capture,jtag,swd
desk := loop,flash,silent,usb,ps2
$(foreach p,1 2 3 4,$(eval pair_$(p) := pair))
# longest first
ACORN := $(filter acorn,$(NAME))
SIMS := $(if $(LONG),$(PARTS:%=played_%),played) $(ACORN:%=lottery) $(ACORN:%=tight) nine core serial names digits $(filter desk,$(WIRES))
PAIR := $(filter pair,$(NAME))
ifneq ($(PAIR),)
SIMS := pair_1 pair_2 pair_3 pair_4 core
endif

# a table, and all of its raw log if a check failed
show = s=$$?; cat $@; test $$s = 0 || cut -c 1-300 $(1); exit $$s

all: $(PACK) sims
sims: $(if $(LONG),$(ACORN:%=$(B)/visit.txt)) $(SIMS:%=$(B)/%.txt) $(ACORN:%=$(B)/miss.txt) $(ACORN:%=$(B)/odd.txt) $(ACORN:%=$(B)/slow.txt) $(PAIR:%=$(B)/wrong.txt) $(if $(filter arty,$(NAME)),$(B)/desk.txt $(B)/host.txt)
bit: $(PACK)

$(B)/net.json: $(SRC)
	mkdir -p $(B)
	yosys -p "read_verilog $(SRC); chparam -set MUL $(MUL) -set DIV $(DIV) -set COMMIT 32'h$(COMMIT) $(BOARD); \
	  synth_xilinx -flatten -abc9 -arch xc7 -top $(BOARD); write_json $@; tee -o $(B)/cells.txt stat" \
	  > $(B)/yosys.log 2>&1 || (tail -40 $(B)/yosys.log; exit 1)

# nextpnr does not count how far clocks of two regions drift apart, so a path between regions keeps 0.7 ns more hold time,
# just over 0.67 ns, which is openxc7's largest measured need
HOLD := -o clock-tree=force -o hold-fix -o hold-region-margin=0.7 -o hold-detour-max=1

$(B)/net_%.fasm: $(B)/net.json $(XDC)
	nextpnr-xilinx --device $(PART) -o xdc=$(XDC) -o fasm=$@ --json $< --seed $* $(HOLD) \
	  -o hold-dump=$(B)/hold_$*.tsv > $(B)/pnr_$*.log 2>&1 || { tail -40 $(B)/pnr_$*.log; rm -f $@; }

$(B)/net.fasm: $(TRY:%=$(B)/net_%.fasm) pick.py
	python3 -B pick.py $(B) $(TRY) > $(B)/tries.txt; s=$$?; cat $(B)/tries.txt; exit $$s

# each pull up of our pin list must arrive in a bitstream
$(B)/board.bit: $(B)/net.fasm
	test `grep -c "PULLTYPE.PULLUP" $<` = `grep -c "PULLTYPE PULLUP" $(XDC)`
	fasm2frames --part $(PART) --db-root $(DB) $< > $(B)/net.frames
	xc7frames2bit --part_file $(DB)/$(PART)/part.yaml --part_name $(PART) --frm_file $(B)/net.frames --output_file $@

# senders of our tests, as levels a board can play
build/waves.json: sim/waves.py $(wildcard ../test/*.py)
	mkdir -p build
	python3 -B $< $@

$(PACK): $(B)/board.bit build/waves.json pack.py bench.py checks.py draw.py line.py look.py pi.py $(DRAWN)
	python3 -B pack.py $(BOARD) $< $(KHZ) $@

# a number for each pad
$(B)/pads.h: $(B)/net.json sim/pads.py
	python3 sim/pads.py $(BOARD) $< $(B)/sim.json $@

$(B)/readback.v: $(B)/board.bit $(B)/pads.h sim/readback.py
	python3 sim/readback.py $(DB) $(PART) $< $(XDC) $(B)/pads.h $@ $(BOARD) > $(B)/readback.txt 2>&1; \
	  s=$$?; (head -2 $(B)/readback.txt; tail -30 $(B)/readback.txt) | cut -c 1-300; \
	  for k in $(CLOCKS); do grep -q "^clock is $$k khz" $(B)/readback.txt || s=1; done; exit $$s

$(B)/world.v: $(B)/pads.h
	yosys -q -p "read_json $(B)/sim.json; read_verilog +/xilinx/cells_sim.v; blackbox RAMB18E1 RAMB36E1; \
	  hierarchy -top $(BOARD); proc; flatten; splitnets; opt_clean -purge; write_verilog -noattr $@"

$(B)/world $(B)/readback: $(B)/%: $(B)/%.v sim/bram.v sim/world.cpp
	verilator --cc --exe --build -j 3 -O3 --x-assign fast --x-initial fast -Wno-fatal -Wno-lint -Wno-style \
	  --output-split 20000 --top-module $(BOARD) --prefix Vboard -Mdir $(B)/obj_$* -o ../$* \
	  -CFLAGS "-O2 -march=$(CPU) -std=c++17 -I.." $< sim/bram.v $(CURDIR)/sim/world.cpp \
	  > $(B)/verilator.log 2>&1 || (tail -40 $(B)/verilator.log; exit 1)

$(B)/%.txt: $(B)/$(SIM) build/waves.json bench.py checks.py line.py look.py sim/model.py $(DRAWN)
	COMMIT=$(COMMIT) KHZ=$(KHZ) LONG=$(LONG) PART=$(patsubst played_%,%,$(filter played_%,$*)) \
	  PARTS=$(words $(PARTS)) python3 -B bench.py --board $(BOARD) --model $< $(WIRES) --only $($*) \
	  $(patsubst pair_%,--numbers %/4,$(filter pair_%,$*)) --seed $(SEED) --log $(B)/$*.log > $@ 2>&1; $(call show,$(B)/$*.log)

# identify hears raw wires from our tape
$(B)/names.txt: WIRES := $(WIRES:adelaide=quiet)

# two faults of our first run on hardware come back on purpose, each beside its repair
$(B)/visit.txt: $(B)/$(SIM) build/waves.json sim/visit.py bench.py checks.py line.py look.py sim/model.py
	COMMIT=$(COMMIT) KHZ=$(KHZ) python3 -B sim/visit.py $(B)/visit.log --board $(BOARD) --model $< $(WIRES) \
	  --seed $(SEED) > $@ 2>&1; $(call show,$(B)/visit.log)

# one name is hidden from our script, which must count this miss and go on
$(B)/miss.txt: $(B)/$(SIM) sim/miss.py bench.py checks.py line.py look.py sim/model.py
	COMMIT=$(COMMIT) KHZ=$(KHZ) python3 -B sim/miss.py $(B)/miss.log --board $(BOARD) --model $< $(WIRES) \
	  --seed $(SEED) > $@ 2>&1; $(call show,$(B)/miss.log)

# levels of two hidden devices and one expected answer are changed, and lottery must report these three and no other
$(B)/odd.txt: $(B)/$(SIM) sim/odd.py bench.py checks.py line.py look.py sim/model.py $(DRAWN)
	COMMIT=$(COMMIT) KHZ=$(KHZ) python3 -B sim/odd.py $(B)/odd.log --board $(BOARD) --model $< $(WIRES) \
	  --seed $(SEED) > $@ 2>&1; $(call show,$(B)/odd.log)

# four faults, each in a tight program of its own, and tight must report these and no other
$(B)/slow.txt: $(B)/$(SIM) sim/slow.py bench.py checks.py line.py look.py sim/model.py $(DRAWN)
	COMMIT=$(COMMIT) KHZ=$(KHZ) python3 -B sim/slow.py $(B)/slow.log --board $(BOARD) --model $< $(WIRES) \
	  --seed $(SEED) > $@ 2>&1; $(call show,$(B)/slow.log)

# eight faults, each in a protocol of its own, and pair must report these and no other
$(B)/wrong.txt: $(B)/$(SIM) sim/wrong.py bench.py checks.py line.py look.py sim/model.py $(DRAWN)
	COMMIT=$(COMMIT) KHZ=$(KHZ) python3 -B sim/wrong.py $(B)/wrong.log --board $(BOARD) --model $< $(WIRES) \
	  --seed $(SEED) > $@ 2>&1; $(call show,$(B)/wrong.log)

# a board with no raspberry pi, tried with our one file build
$(B)/desk.txt: $(B)/$(SIM) $(PACK) sim/model.py
	PYTHONPATH=sim KHZ=$(KHZ) python3 -B $(PACK) --model $< desk --only $(desk) --seed $(SEED) \
	  --log $(B)/desk.log > $@ 2>&1; $(call show,$(B)/desk.log)

# serial and raspberry pi code of our script against headers and a fake board of this linux computer
$(B)/host.txt: $(PACK) sim/host.py
	python3 -B sim/host.py $< > $@ 2>&1; s=$$?; cat $@; exit $$s

clean:
	rm -rf build

.PHONY: all bit sims clean
.DELETE_ON_ERROR:
