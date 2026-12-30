# make CORE=<checkout of freecores/can>
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(PWD)/../..
CORE ?= $(ROOT)/core

COMPILE_ARGS += -DSIM -DFUNCTIONAL -I$(CORE)/rtl/verilog -I$(CORE)/bench/verilog
VERILOG_SOURCES += $(filter-out %_defines.v,$(wildcard $(CORE)/rtl/verilog/*.v))
VERILOG_SOURCES += $(wildcard $(ROOT)/test/sram_model/*.v)
VERILOG_SOURCES += $(addprefix $(ROOT)/src/,top.v core.v thread.v family.v alu.v wires.v host.v tape.v mem.v sram_bb.v)
VERILOG_SOURCES += $(PWD)/can_tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES ?= test_can_core
export PYTHONPATH := $(ROOT)/test:$(PWD):$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim
