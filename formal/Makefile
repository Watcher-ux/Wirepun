# Formal proofs for lab-b (SymbiYosys). Needs sby, yosys, yices, bitwuzla and abc,
# e.g. from the OSS CAD Suite. `make` runs all of them; each prints PASS or FAIL.
PROOFS = engine cluster top roundtrip

all: uart-check $(PROOFS)

$(PROOFS):
	sby -f $@.sby

# formal/uart.mem is test/programs/uart.mem padded to 256 rows: keep them in step
uart-check:
	@head -n 4 uart.mem | cmp -s - ../test/programs/uart.mem \
	  || (echo "formal/uart.mem is out of date with test/programs/uart.mem"; exit 1)

.PHONY: all uart-check $(PROOFS)
