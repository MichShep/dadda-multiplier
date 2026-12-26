# make test                       test the 33x33 signed multiplier
# make test N=8 M=8 SIGNED=0      generate (if needed) and test another size
# make gen N=16 M=12              only generate generated_rtl/dadda_16x12_signed.sv
# make clean                      delete obj_dir and output
#
# ARGS goes to the simulation:    make test ARGS="+SEED=7 +COUNT=1000000"
# Generating needs numpy:         pip install -r requirements.txt

N      ?= 33
M      ?= 33
SIGNED ?= 1
PYTHON ?= python3

DUT := dadda_$(N)x$(M)$(if $(filter 1,$(SIGNED)),_signed)
GEN := generated_rtl
SV  := $(GEN)/$(DUT).sv
OBJ := obj_dir/$(DUT)

help:
	@sed -n '/^#/!q;s/^# \{0,1\}//p' Makefile

# Regenerated whenever the generator is newer. The operands only feed the
# generator's own check, they do not change the module
$(SV): scripts/dadda.py
	$(PYTHON) scripts/dadda.py $(N) $(M) 0 0 $(if $(filter 1,$(SIGNED)),--signed) -o $@

gen: $(SV)

test: $(SV)
	@mkdir -p $(OBJ) output
	verilator --binary -j 0 --trace-fst -Wno-fatal -Wno-TIMESCALEMOD \
	  -CFLAGS "-I/opt/homebrew/include" -LDFLAGS "-L/opt/homebrew/lib -llz4" \
	  -y rtl -y $(GEN) -DDUT=$(DUT) -GN=$(N) -GM=$(M) -GSIGNED=$(SIGNED) \
	  --top-module tb_dadda --Mdir $(OBJ) -o sim test/tb_dadda.sv
	./$(OBJ)/sim +WAVES=output/$(DUT).fst $(ARGS)

clean:
	rm -rf obj_dir output

.PHONY: help gen test clean
.DEFAULT_GOAL := help
