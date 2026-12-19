# Formal proofs for lab-b (SymbiYosys). Needs sby, yosys, yices, bitwuzla and abc,
# e.g. from the OSS CAD Suite. `make` runs all of them; each prints PASS or FAIL.
PROOFS = engine cluster top roundtrip spi i2c interposer

all: uart-check $(PROOFS)

$(PROOFS):
	sby -f $@.sby

# formal/<prog>.mem is test/programs/<prog>.mem padded to 256 rows: keep them in step
uart-check:
	@for p in uart spi_mode0 i2c_write; do \
	  n=$$(wc -l < ../test/programs/$$p.mem); \
	  head -n $$n $$p.mem | cmp -s - ../test/programs/$$p.mem \
	    || { echo "formal/$$p.mem is out of date with test/programs/$$p.mem"; exit 1; }; \
	done

.PHONY: all uart-check $(PROOFS)
