#!/bin/sh
# Tries the judge on protocols that are not on the list. Seven good programs must pass, the controls must not.
cd "$(dirname "$0")/.."; R=${1:-20}; O=${TMPDIR:-/tmp}/blind_trial.$$; mkdir -p "$O"
run() { python3 judge/judge.py trial/cards/$1.py $2 --rounds $R > "$O/$(basename $2).txt" 2>&1; }
( run uart trial/uart; run usb_packet trial/usb_packet; run i2c trial/i2c; run spi trial/spi ) &
( run radio trial/radio; run radio_fsk trial/radio_fsk; run card_wrong trial/controls/card_wrong ) &
R=3 run uart_slow trial/uart_slow &
for b in bits lane stall store; do run uart trial/controls/bad_$b & done; wait
run uart trial/controls/uart_4pct_fast & run uart trial/controls/uart_host_drawn & run uart trial/controls/uart_host_read &
run i2c trial/controls/i2c_too_fast & run usb_packet trial/controls/usb_wrong_crc & wait
python3 - "$O" <<'P'
import json, sys, os
want = dict(uart="PASS", i2c="PASS", usb_packet="PASS", spi="PASS", radio="PASS", radio_fsk="PASS", uart_slow="PASS", bad_bits="FAIL", bad_lane=None, bad_stall=None, bad_store=None,
            uart_4pct_fast=None, i2c_too_fast="PARTIAL", usb_wrong_crc="FAIL", uart_host_drawn="PARTIAL", uart_host_read="PARTIAL", card_wrong="CARD FAULT")
bad = 0
for n, w in want.items():
    t = open(os.path.join(sys.argv[1], n + ".txt")).read()
    try: r = json.loads(t)
    except ValueError:
        if w == "CARD FAULT" and "CARD FAULT" in t: print("%-16s card fault reported                                   as expected" % n); continue
        print("%-16s BROKE: %s" % (n, t[-300:])); bad += 1; continue
    ok = r["verdict"] == w if w else r["verdict"] != "PASS"
    if n.startswith("uart_host"): ok = ok and any("the host did part" in x for x in r["why"])       # and for that reason
    bad += not ok
    f = r.get("first_failure_talk") or r.get("first_failure_listen") or {}
    print("%-16s talk %-12s listen %-12s %-8s %s  %s" % (n, r["talk"], r["listen"], r["verdict"], "as expected" if ok else "NOT EXPECTED (%s)" % w, "; ".join(r["why"]) or str(f)[:150]))
print("TRIAL", "OK" if not bad else "FAILED"); sys.exit(bool(bad))
P
