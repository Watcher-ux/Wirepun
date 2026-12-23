# SPDX-FileCopyrightText: © 2026 Ansh Choubey
# SPDX-License-Identifier: Apache-2.0
# Formal proofs (SymbiYosys). Needs sby, yosys, yices, bitwuzla and abc,
# e.g. from the OSS CAD Suite. `make` runs all of them; each prints PASS or FAIL.
PROOFS = engine cluster top roundtrip spi i2c interposer identify onewire

all: uart-check identify-check onewire-check $(PROOFS)

$(PROOFS):
	sby -f $@.sby

# formal/<prog>.mem is test/programs/<prog>.mem padded to 256 rows: keep them in step
uart-check:
	@for p in uart spi_mode0 i2c_write; do \
	  n=$$(wc -l < ../test/programs/$$p.mem); \
	  head -n $$n $$p.mem | cmp -s - ../test/programs/$$p.mem \
	    || { echo "formal/$$p.mem is out of date with test/programs/$$p.mem"; exit 1; }; \
	done

# per-program checks (not run by `make` or CI): every example program, then the bad ones,
# which must each FAIL. See prove_program.py and docs/verification.md.
programs:
	python3 prove_program.py --all
bad-programs:
	python3 prove_program.py --expect-fail --out programs_bad bad_programs/*.pasm

# formal/identify.mem is the image driver/identify.py loads (P14): keep them in step
identify-check:
	@python3 gen_identify_mem.py --check

# the onewire proofs are what fit/prove.py writes from the example programs (P15): keep them in step
onewire-check:
	@python3 ../fit/prove.py --formal --check

.PHONY: all uart-check identify-check onewire-check programs bad-programs $(PROOFS)
