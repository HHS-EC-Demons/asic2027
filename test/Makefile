# Makefile
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
PROJECT_SOURCES = top.v core.v thread.v family.v alu.v wires.v host.v tape.v mem.v sram_bb.v

# SIM swaps SRAM macro ports for simulation models
COMPILE_ARGS += -DSIM -DFUNCTIONAL

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(wildcard $(PWD)/sram_model/*.v)
ifeq ($(FULL),yes)
# each free slot takes its turn, as if a program computed there without rest
SIM_BUILD				= sim_build/full
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(filter-out core.v,$(PROJECT_SOURCES))) $(PWD)/full.v
else
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))
endif
ifeq ($(PACE),yes)
# notes how late each burst starts, for paced.py
SIM_BUILD				:= $(SIM_BUILD)_paced
COMPILE_ARGS    += -DPACE
VERILOG_SOURCES += $(PWD)/watch.v
endif

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
# Cell models for the PDK in $(PDK) (ihp-sg13cmos5l or ihp-sg13g2), e.g. sg13cmos5l_stdcell.v
PDK ?= ihp-sg13cmos5l
PDK_CELL_PREFIX = $(patsubst ihp-%,%,$(PDK))
PDK_LIBS_REF = $(PDK_ROOT)/$(PDK)/libs.ref
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_io/verilog/$(PDK_CELL_PREFIX)_io.v
# Newer PDK versions ship the UDP (user-defined primitive) models in a separate file
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_udp.v)
# flops and memories answer 100 ps after their clock, so clock gates cause no races
SLOWED = $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_stdcell.v $(wildcard $(PWD)/sram_model/*.v)
# this gets copied in by the GDS action workflow
GATE_LIST = $(PWD)/gate_level_netlist.v

ifdef CORNER
# delays of layout.sdf in place of 100 ps
SIM_BUILD				= sim_build/$(CORNER)
COMPILE_ARGS    += -DDELAYS -gspecify -ginterconnect
VERILOG_SOURCES += $(PWD)/timed.v
else
VERILOG_SOURCES += $(PWD)/slowed.v $(GATE_LIST)
endif

endif

ifneq ($(EDGES),)
# each edge at an input comes up to this many ps late
SIM_BUILD				:= $(SIM_BUILD)_late
COMPILE_ARGS    += -DEDGES=$(EDGES)
endif

# Allow sharing configuration between design and testbench via `include`:
COMPILE_ARGS 		+= -I$(SRC_DIR)

# Include the testbench sources:
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb

# List test modules to run, separated by commas and without the .py suffix:
COCOTB_TEST_MODULES ?= test

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim

$(PWD)/slowed.v: $(SLOWED)
	(echo '`timescale 1ns/10ps'; cat $^) | sed -E \
	  -e 's/(buf|not) \((raw_Q|int_fwire_IQN), int_fwire_IQ\)/\1 #0.1 (\2, int_fwire_IQ)/' \
	  -e 's/assign A_DOUT *= *dr_r/assign #0.1 A_DOUT = dr_r/' > $@

$(PWD)/timed.v: $(PWD)/layout.sdf $(GATE_LIST) $(SLOWED)
	cd $(PWD) && python3 delays.py $^ $(if $(filter fast,$(CORNER)),--early)

$(PWD)/full.v: $(SRC_DIR)/core.v $(PWD)/full.py
	python3 $(PWD)/full.py $< > $@

# cells and gates with delays, for several simulators which start side by side
models: $(filter $(PWD)/%.v,$(VERILOG_SOURCES))

clean::
	rm -f $(PWD)/slowed.v $(PWD)/timed.v $(PWD)/delays.sdf $(PWD)/full.v
