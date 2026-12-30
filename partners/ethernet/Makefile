# make CORE=<checkout of nipo/nsl>, needs ghdl beside icarus and cocotb
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(PWD)/../..
CORE ?= $(ROOT)/core

COMPILE_ARGS += -DSIM -DFUNCTIONAL
VERILOG_SOURCES += $(PWD)/port.v
VERILOG_SOURCES += $(wildcard $(ROOT)/test/sram_model/*.v)
VERILOG_SOURCES += $(addprefix $(ROOT)/src/,top.v core.v thread.v family.v alu.v wires.v host.v tape.v mem.v sram_bb.v)
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES ?= test_port
export PYTHONPATH := $(ROOT)/test:$(PWD):$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim

$(PWD)/port.v: port.vhd verilog.py
	python3 verilog.py $(CORE) $@
