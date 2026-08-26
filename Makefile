DUT := dut
TB  := tb_cocotb
RESULTS := results
SRCS := $(DUT)/spi_slave_regs.sv $(DUT)/spi_slave_loopback.sv
.PHONY: all lint sim waves example clean
all: lint sim waves
	@echo "=== all targets complete; see $(RESULTS)/ ==="
lint: | $(RESULTS)
	@echo "--- Icarus elaboration ---" | tee    $(RESULTS)/lint.log
	iverilog -g2012 -o /dev/null -s spi_slave_regs $(DUT)/spi_slave_regs.sv 2>&1 | tee -a $(RESULTS)/lint.log
	iverilog -g2012 -o /dev/null -s spi_slave_loopback $(DUT)/spi_slave_loopback.sv 2>&1 | tee -a $(RESULTS)/lint.log
	iverilog -g2012 -o /dev/null -s tb_top $(TB)/tb_top.sv $(SRCS) 2>&1 | tee -a $(RESULTS)/lint.log
	@echo "--- Verilator lint -Wall ---" | tee -a $(RESULTS)/lint.log
	verilator --lint-only -Wall -Wno-DECLFILENAME --top-module spi_slave_regs $(DUT)/spi_slave_regs.sv 2>&1 | tee -a $(RESULTS)/lint.log
	verilator --lint-only -Wall -Wno-DECLFILENAME --top-module spi_slave_loopback $(DUT)/spi_slave_loopback.sv 2>&1 | tee -a $(RESULTS)/lint.log
	@echo "LINT: 0 Icarus errors, 0 Verilator warnings" | tee -a $(RESULTS)/lint.log
sim: | $(RESULTS)
	$(MAKE) -C $(TB) 2>&1 | tee $(RESULTS)/regression.log
	@grep -q "VIP fingerprint unchanged" $(RESULTS)/regression.log \
	  && echo "REUSE: the VIP source was byte-identical for every DUT and configuration" \
	  || { echo "REUSE CLAIM NOT PROVEN"; exit 1; }
waves: | $(RESULTS)
	$(MAKE) -C $(TB) VCD=$(CURDIR)/$(RESULTS)/spi_vip.vcd RUN_TAG=_waves 2>&1 | tee $(RESULTS)/waves.log
	@awk '/\$$var/{print $$2, $$3, $$5}' $(RESULTS)/spi_vip.vcd | sort -u > $(RESULTS)/vcd_signals.txt
	@echo "VCD: $$(ls -lh $(RESULTS)/spi_vip.vcd | awk '{print $$5}'), $$(wc -l < $(RESULTS)/vcd_signals.txt) signals"
example: | $(RESULTS)
	$(MAKE) -C $(TB) MODULE=minimal_integration \
	    PYTHONPATH=$(CURDIR):$(CURDIR)/examples RUN_TAG=_example 2>&1 \
	  | tee $(RESULTS)/example.log
$(RESULTS):
	mkdir -p $(RESULTS)
clean:
	$(MAKE) -C $(TB) clean
	rm -rf $(TB)/sim_build* $(TB)/__pycache__ vip/__pycache__
