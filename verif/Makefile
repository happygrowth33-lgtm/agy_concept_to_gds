VERILATOR ?= verilator
RTL_DIR   := ../rtl
COMMON_SV := \
	$(RTL_DIR)/common/openhbf_pkg.sv \
	$(RTL_DIR)/common/sync_fifo.sv \
	$(RTL_DIR)/common/crc32c_256b.sv \
	$(RTL_DIR)/common/prio_arbiter_4vc.sv \
	$(RTL_DIR)/common/fp4_fp8_mac.sv
UCIE_SV   := $(RTL_DIR)/ucie/ucie_d2d_adapter.sv

WARN_FLAGS := -Wall -Wno-fatal
LINT_FLAGS := -Wall --lint-only

.PHONY: all lint sim_ucie sim_mac clean

all: lint sim_ucie sim_mac

lint:
	$(VERILATOR) $(LINT_FLAGS) --top-module ucie_d2d_adapter $(COMMON_SV) $(UCIE_SV)
	$(VERILATOR) $(LINT_FLAGS) --top-module fp4_fp8_mac $(RTL_DIR)/common/fp4_fp8_mac.sv

sim_ucie:
	$(VERILATOR) -cc --exe --build -j 0 -Wall --Mdir obj_dir_ucie \
		--top-module ucie_d2d_adapter \
		$(COMMON_SV) $(UCIE_SV) ucie/tb_ucie_d2d_adapter.cpp
	./obj_dir_ucie/Vucie_d2d_adapter

sim_mac:
	$(VERILATOR) -cc --exe --build -j 0 -Wall --Mdir obj_dir_mac \
		--top-module fp4_fp8_mac \
		$(RTL_DIR)/common/fp4_fp8_mac.sv ucie/tb_fp4_fp8_mac.cpp
	./obj_dir_mac/Vfp4_fp8_mac

clean:
	rm -rf obj_dir_ucie obj_dir_mac
