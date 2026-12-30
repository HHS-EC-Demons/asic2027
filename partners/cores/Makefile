# make WHO=can CORE=<checkout of freecores/can>, or usb of freecores/usbhostslave, ps2 of freecores/ps2, jtag of freecores/jtag
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
ROOT = $(PWD)/../..
CORE ?= $(ROOT)/core
WHO ?= can

can_FILES = $(filter-out %_defines.v,$(wildcard $(CORE)/rtl/verilog/*.v))
can_FOLDERS = $(CORE)/rtl/verilog $(CORE)/bench/verilog
usb_FILES = $(wildcard $(addprefix $(CORE)/RTL/,buffers/*.v busInterface/*.v host*/*.v serial*/*.v slave*/*.v wrapper/usbHost.v wrapper/usbSlave.v))
usb_FOLDERS = $(CORE)/RTL/include
ps2_FILES = $(CORE)/ps2_keyboard.v
jtag_FILES = $(CORE)/tap/rtl/verilog/tap_top.v
jtag_FOLDERS = $(CORE)/tap/rtl/verilog $(PWD)/jtag

COMPILE_ARGS += -DSIM -DFUNCTIONAL $(addprefix -I,$($(WHO)_FOLDERS))
VERILOG_SOURCES += $(PWD)/old_$(WHO).v
VERILOG_SOURCES += $(wildcard $(ROOT)/test/sram_model/*.v)
VERILOG_SOURCES += $(addprefix $(ROOT)/src/,top.v core.v thread.v family.v alu.v wires.v host.v tape.v mem.v sram_bb.v)
VERILOG_SOURCES += $(PWD)/$(WHO)_tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES ?= test_$(WHO)_core
export PYTHONPATH := $(ROOT)/test:$(PWD):$(PYTHONPATH)

include $(shell cocotb-config --makefiles)/Makefile.sim

# all are older than words such as do, which newer verilog keeps for itself
$(PWD)/old_$(WHO).v: $($(WHO)_FILES)
	printf '`begin_keywords "1364-2001"\n$(foreach f,$^,`include "$(f)"\n)`end_keywords\n' > $@
