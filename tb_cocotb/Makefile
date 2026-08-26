SIM            ?= icarus
TOPLEVEL_LANG  ?= verilog
HERE           := $(shell pwd)
DUT            := $(HERE)/../dut
RUN_TAG        ?=
VCD            ?=
# the VIP is a package one directory up; users of the VIP add it to PYTHONPATH
# exactly like this, which is the point
export PYTHONPATH := $(HERE)/..:$(PYTHONPATH)

VERILOG_SOURCES := $(DUT)/spi_slave_regs.sv $(DUT)/spi_slave_loopback.sv \
                   $(HERE)/tb_top.sv
TOPLEVEL := tb_top
MODULE   := test_spi_vip
COMPILE_ARGS += -g2012


ifneq ($(VCD),)
PLUSARGS += +VCD=$(VCD)
endif
SIM_BUILD := $(HERE)/sim_build$(RUN_TAG)
export RESULTS_DIR=$(HERE)/../results
export RUN_TAG
COCOTB_RESULTS_FILE ?= $(HERE)/../results/results$(RUN_TAG).xml
include $(shell cocotb-config --makefiles)/Makefile.sim
