# Second set: ten invented protocols, P01 to P10

Written by DeepSeek and passed on by Ansh on Dec 24, 2026, in four messages. The text between the two rules is DeepSeek's, word for word; only the code fences around each message are left out. SHA-256 of the four parts: a85616f1b6947e370b62485d1070b594b3907defcd1cd60fe82fcec03bb3428c, 77057977f550c35b846b8a3fc437ca03299e73bf8a1aa2a8c84585686f325f02, c8047aa50a13bae7a07d42377f42cc509af0c12f60a92c1caa6b78213bccb8ee, e72b13f3bfc309888cd8289fb8c98c991e7a7e443f19ca6191d79c26c37b7b80.

General allowances: clock up to 1% off either way, each edge up to 40 ns off, receiver reaction 0 to 200 ns, messages of 1 to 16 data bytes.

---

All times below are nominal. The only allowed deviations are the stated ±1% clock and ±40 ns edge jitter. In worked examples, edge jitter is 0 and any receiver reaction is 0 ns unless stated.

## P01 — Glyph

### 1. Wires, drivers, resting levels
- `CLK`: sender-driven. Resting level `0`.
- `DAT`: sender-driven. Resting level `0`.
- No receiver-driven wire.
- Nominal `CLK` period is 400 ns: high 200 ns, low 200 ns.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** At t=0 sender drives `CLK` high and starts free-running `CLK` with rises at 0, 400, 800, … and falls at 200, 600, 1000, …. Sender drives `DAT=1` for three consecutive `CLK` periods, t=0 to t=1200. First bit begins at t=1200.
- **Bit 0:** Two `CLK` periods. First period `DAT=0`; second period `DAT=1`. Duration 800 ns.
- **Bit 1:** Two `CLK` periods. First period `DAT=1`; second period `DAT=0`. Duration 800 ns.
- **Byte order:** Each byte is sent bit 0 through bit 7, LSB first; each bit is one glyph.
- **Byte gap:** None. The next byte begins at the next `CLK` rising edge immediately after the previous byte’s eighth glyph.
- **Check:** CRC-8 with polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended and encoded exactly like a data byte. The receiver knows the check byte is the byte immediately before the end marker.
- **End:** Immediately after the check byte’s last glyph, sender drives `DAT=0` for three consecutive `CLK` periods, 1200 ns. Then `DAT` remains `0` and `CLK` is held `0`. Message ends at the end of the third low `DAT` period.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
CRC-8/ATM, poly `0x07`, init `0x00`, MSB-first: check byte = `0x72`.

Before t=0: `CLK=0`, `DAT=0`.

`CLK: 1@0, 0@200, 1@400, 0@600, 1@800, 0@1000, 1@1200, 0@1400, 1@1600, 0@1800, 1@2000, 0@2200, 1@2400, 0@2600, 1@2800, 0@3000, 1@3200, 0@3400, 1@3600, 0@3800, 1@4000, 0@4200, 1@4400, 0@4600, 1@4800, 0@5000, 1@5200, 0@5400, 1@5600, 0@5800, 1@6000, 0@6200, 1@6400, 0@6600, 1@6800, 0@7000, 1@7200, 0@7400, 1@7600, 0@7800, 1@8000, 0@8200, 1@8400, 0@8600, 1@8800, 0@9000, 1@9200, 0@9400, 1@9600, 0@9800, 1@10000, 0@10200, 1@10400, 0@10600, 1@10800, 0@11000, 1@11200, 0@11400, 1@11600, 0@11800, 1@12000, 0@12200, 1@12400, 0@12600, 1@12800, 0@13000, 1@13200, 0@13400, 1@13600, 0@13800, 1@14000, 0@14200, 1@14400, 0@14600, 1@14800, 0@15000`

`DAT: 0 before 0; 1@0, 0@1600, 1@2400, 0@3200, 1@4000, 0@4400, 1@4800, 0@5600, 1@6400, 0@7200, 1@8000, 0@8800, 1@9600, 0@10000, 1@10400, 0@11200, 1@11600, 0@12000, 1@12400, 0@12800, 1@13600, 0@14000`

Message ends at t=15200.

---

## P02 — Rendezvous

### 1. Wires, drivers, resting levels
- `R`: open-drain, sender-driven only. Resting level `1`.
- No receiver-driven wire.
- Sender pulls `R` low for pulses; all gaps are high.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** Sender pulls `R` low for 400 ns, then releases high for 200 ns. First bit pulse starts after that 200 ns high gap.
- **Bit 0:** Pull `R` low for 200 ns, then release high for 200 ns.
- **Bit 1:** Pull `R` low for 600 ns, then release high for 200 ns.
- **Byte order:** 8 bits per byte, LSB first. No start/stop bits inside a byte.
- **Byte gap:** None. The next byte begins immediately after the normal 200 ns high gap following the previous byte’s eighth bit.
- **Check:** Fletcher-16 folded to one byte. Initialize `A=0`, `B=0`. For each data byte `x` in order: `A=(A+x) mod 255`, then `B=(B+A) mod 255`. Form `F=(B<<8)|A`. Check byte is `(F & 0xFF) XOR (F >> 8)`. The check byte is appended and sent as 8 normal bit pulses. The receiver knows the check byte is the byte immediately before the end pulse.
- **End:** Pull `R` low for 1000 ns, then release high. Message ends at the rising edge after the 1000 ns low pulse.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
`A=0xA5`, `B=0xA5`, `F=0xA5A5`, check = `0xA5 XOR 0xA5 = 0x00`.

Before t=0: `R=1`.

`R: 1 before 0; 0@0, 1@400, 0@600, 1@1200, 0@1400, 1@1600, 0@1800, 1@2400, 0@2600, 1@2800, 0@3000, 1@3200, 0@3400, 1@4000, 0@4200, 1@4400, 0@4600, 1@5200, 0@5400, 1@5600, 0@5800, 1@6000, 0@6200, 1@6400, 0@6600, 1@6800, 0@7000, 1@7200, 0@7400, 1@7600, 0@7800, 1@8000, 0@8200, 1@8400, 0@8600, 1@9600`

Message ends at t=9600.

---

## P03 — Echo

### 1. Wires, drivers, resting levels
- `REQ`: sender-driven. Resting level `1`.
- `DAT`: sender-driven. Resting level `0`.
- `ACK`: open-drain, receiver-driven. Resting level `1`.
- Sender drives `REQ` low for requests; receiver pulls `ACK` low for answers.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** At t=0 sender drives `DAT=0` and pulls `REQ` low for 400 ns. Receiver does not answer. Sender releases `REQ` high for 200 ns. First bit begins after that 200 ns.
- **Bit cycle:** Sender sets `DAT` to the bit value, waits 200 ns, then pulls `REQ` low for 200 ns. Sender waits for `ACK` to return high, then waits 200 ns before starting the next bit. Bit order is LSB first, 8 bits per byte.
- **Bit 0:** Receiver answers with `ACK` low for 200 ns.
- **Bit 1:** Receiver answers with `ACK` low for 400 ns.
- **Byte gap:** None. The next byte begins immediately after the normal 200 ns wait following the last bit’s `ACK` return high.
- **Check:** The first byte is a byte count `N`, 1 to 16. Then `N` data bytes are sent. The next byte is the check byte. Check = bitwise XOR of the count byte and all data bytes. The receiver knows the check byte because it has read the count and exactly `N` data bytes; the next byte is check.
- **End:** After the check byte’s `ACK` returns high, sender waits 200 ns, drives `DAT=0`, and pulls `REQ` low for 600 ns. Receiver answers on `ACK`: 600 ns low if check is correct, 400 ns low if check is wrong. Message ends when `ACK` returns high after that answer.

### 3. Answers
For every bit, counted from the `REQ` falling edge at time `F`:
- Receiver waits `r`, where `0 ≤ r ≤ 200 ns`.
- At `F+r`, receiver pulls `ACK` low.
- If the sampled `DAT` is 0, receiver releases `ACK` at `F+r+200`.
- If the sampled `DAT` is 1, receiver releases `ACK` at `F+r+400`.
- For the end request, at `F+r`, receiver pulls `ACK` low for 600 ns if check is correct, or 400 ns if check is wrong.
- If `ACK` has not returned high within 800 ns after a bit `REQ` falling edge, sender aborts.

### 4. Worked example: data `0xA5`
Message bytes: count `0x01`, data `0xA5`, check `0x01 XOR 0xA5 = 0xA4`.
Bits sent LSB-first:
`01` → `1,0,0,0,0,0,0,0`
`A5` → `1,0,1,0,0,1,0,1`
`A4` → `0,0,1,0,0,1,0,1`

Before t=0: `REQ=1`, `DAT=0`, `ACK=1`. Example uses receiver reaction `r=0`.

`REQ: 1 before 0; 0@0, 1@400, 0@800, 1@1000, 0@1600, 1@1800, 0@2200, 1@2400, 0@2800, 1@3000, 0@3400, 1@3600, 0@4000, 1@4200, 0@4600, 1@4800, 0@5200, 1@5400, 0@5800, 1@6000, 0@6600, 1@6800, 0@7200, 1@7400, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9400, 0@10000, 1@10200, 0@10600, 1@10800, 0@11400, 1@11600, 0@12000, 1@12200, 0@12600, 1@12800, 0@13400, 1@13600, 0@14000, 1@14200, 0@14600, 1@14800, 0@15400, 1@15600, 0@16000, 1@16200, 0@16600, 1@17200`

`DAT: 0 before 0; 0@0, 1@600, 0@1400, 1@5600, 0@6400, 1@7000, 0@7800, 1@9000, 0@9800, 1@10400, 0@11200, 1@12400, 0@13200, 1@14400, 0@15200, 1@15800, 0@16600`

`ACK: 1 before 0; 0@800, 1@1200, 0@1600, 1@1800, 0@2200, 1@2400, 0@2800, 1@3000, 0@3400, 1@3600, 0@4000, 1@4200, 0@4600, 1@4800, 0@5200, 1@5400, 0@5800, 1@6200, 0@6600, 1@6800, 0@7200, 1@7600, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9600, 0@10000, 1@10200, 0@10600, 1@11000, 0@11400, 1@11600, 0@12000, 1@12200, 0@12600, 1@13000, 0@13400, 1@13600, 0@14000, 1@14200, 0@14600, 1@15000, 0@15400, 1@15600, 0@16000, 1@16400, 0@16600, 1@17200`

Message ends at t=17200.

Send “next” for P04–P06.

---

## P04 — Twin-Rail

### 1. Wires, drivers, resting levels
- `A`: sender-driven. Resting level `0`.
- `B`: sender-driven. Resting level `0`.
- No receiver-driven wire.
- Valid data states are `00`, `01`, `11`, `10` in that cyclic order: `S0=00`, `S1=01`, `S2=11`, `S3=10`.
- Each bit cell lasts 400 ns and changes exactly one wire at the cell start. Bit `0` means move `+1` in the cycle; bit `1` means move `-1` in the cycle.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** Before t=0, `A=0`, `B=0`. At t=0 sender drives `A=1` and `B=1` and holds state `11` for 600 ns. First bit cell begins at t=600.
- **Bit 0:** From current state, move one step `+1` in the cycle `S0→S1→S2→S3→S0` at the cell start. Hold the new state for 400 ns.
- **Bit 1:** From current state, move one step `-1` in the same cycle at the cell start. Hold the new state for 400 ns.
- **Byte order:** 8 bits per byte, LSB first. No byte gap.
- **Check:** CRC-8, polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended and encoded exactly like a data byte. The receiver treats the last byte before the end marker as the check byte.
- **End:** After the last check bit cell, at the next cell boundary sender drives `A=0` and `B=0` and holds both low for 600 ns. Message ends 600 ns later. A 600 ns stable `00` is longer than a legal 400 ns cell, so it is unambiguous.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
CRC-8/ATM, poly `0x07`, init `0x00`, MSB-first: check byte = `0x72`.
Data bits LSB-first: `1,0,1,0,0,1,0,1`.
Check bits LSB-first: `0,1,0,0,1,1,1,0`.

Before t=0: `A=0`, `B=0`.

`A: 0 before 0; 1@0, 0@600, 1@1000, 0@1400, 1@1800, 0@5000, 1@5400, 0@6200, 1@6600, 0@7000`

`B: 0 before 0; 1@0, 0@2200, 1@2600, 0@3000, 1@3400, 0@3800, 1@4200, 0@4600, 1@5800, 0@7000`

Message ends at t=7600.

---

## P05 — Chirp

### 1. Wires, drivers, resting levels
- `R`: sender-driven. Resting level `1`.
- No receiver-driven wire.
- A bit window is exactly 1600 ns. Every window starts low and ends high.
- Bit `0`: eight alternating half-periods of 200 ns: low 200, high 200, low 200, high 200, low 200, high 200, low 200, high 200.
- Bit `1`: four alternating half-periods of 400 ns: low 400, high 400, low 400, high 400.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** Before t=0, `R=1`. At t=0 sender pulls `R` low for 800 ns, releases high for 200 ns. First bit window begins at t=1000 with `R` low.
- **Bit 0:** At window start, drive low for 200 ns, high 200 ns, low 200 ns, high 200 ns, low 200 ns, high 200 ns, low 200 ns, high 200 ns. Window duration 1600 ns, ends high.
- **Bit 1:** At window start, drive low for 400 ns, high 400 ns, low 400 ns, high 400 ns. Window duration 1600 ns, ends high.
- **Window boundary:** Every legal window ends high and the next window starts low, so there is always a falling edge at every window boundary. If the next window is the end marker, there is no falling edge; `R` remains high.
- **Byte order:** 8 bits per byte, LSB first. No byte gap.
- **Check:** CRC-8, polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended and encoded exactly like a data byte. The receiver treats the last complete byte before the end marker as the check byte.
- **End:** After the last check window ends high, sender holds `R` high for 2000 ns. Message ends at the end of that 2000 ns high period. Since no legal high half-period exceeds 400 ns, 2000 ns high is unambiguous.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
Check byte = `0x72`.
Data bits LSB-first: `1,0,1,0,0,1,0,1`.
Check bits LSB-first: `0,1,0,0,1,1,1,0`.

Before t=0: `R=1`.

`R: 1 before 0; 0@0, 1@800, 0@1000, 1@1400, 0@1800, 1@2200, 0@2600, 1@2800, 0@3000, 1@3200, 0@3400, 1@3600, 0@3800, 1@4000, 0@4200, 1@4600, 0@5000, 1@5400, 0@5800, 1@6000, 0@6200, 1@6400, 0@6600, 1@6800, 0@7000, 1@7200, 0@7400, 1@7600, 0@7800, 1@8000, 0@8200, 1@8400, 0@8600, 1@8800, 0@9000, 1@9400, 0@9800, 1@10200, 0@10600, 1@10800, 0@11000, 1@11200, 0@11400, 1@11600, 0@11800, 1@12000, 0@12200, 1@12600, 0@13000, 1@13400, 0@13800, 1@14000, 0@14200, 1@14400, 0@14600, 1@14800, 0@15000, 1@15200, 0@15400, 1@15800, 0@16200, 1@16600, 0@17000, 1@17200, 0@17400, 1@17600, 0@17800, 1@18000, 0@18200, 1@18400, 0@18600, 1@18800, 0@19000, 1@19200, 0@19400, 1@19600, 0@19800, 1@20000, 0@20200, 1@20600, 0@21000, 1@21400, 0@21800, 1@22200, 0@22600, 1@23000, 0@23400, 1@23800, 0@24200, 1@24600, 0@25000, 1@25200, 0@25400, 1@25600, 0@25800, 1@26000, 0@26200, 1@26400`

Last window ends high at t=26600. End marker holds high from 26600 to 28600. Message ends at t=28600.

---

## P06 — Ladder

### 1. Wires, drivers, resting levels
- `D0`: sender-driven. Resting level `0`.
- `D1`: sender-driven. Resting level `0`.
- `STR`: sender-driven. Resting level `0`.
- `ACK`: open-drain, receiver-driven. Resting level `1`.
- A cell carries two bits. Cell value `V = 2*D1 + D0`: `00→0`, `01→1`, `10→2`, `11→3`.
- Nominal cell spacing is 800 ns when receiver reaction `r=0`. A cell starting at `T` has: data stable at `T`; `STR` high `T+200` to `T+400`; receiver samples at `STR` falling edge `T+400`; receiver pulls `ACK` low at `T+400+r` for 200 ns; sender waits for `ACK` high, then waits 200 ns, so next cell starts at `T+800+r`.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** Before t=0, `D0=0`, `D1=0`, `STR=0`, `ACK=1`. At t=0 sender drives `D0=1`, `D1=1`, `STR=1` and holds for 600 ns. At t=600 sender drives `STR=0`. First cell begins at t=600. Receiver does not answer the start marker.
- **Bit pair / cell:** Each byte is sent as four 2-bit cells, MSB-first pairs. For cell value `V`, sender sets `D1D0` to `V` at cell start `T`, holds data stable, drives `STR` high at `T+200`, low at `T+400`. Receiver samples at `STR` falling edge. For the question’s “bit 0 / bit 1” naming: the first bit of the pair is the high bit and the second bit is the low bit; `00` is the cell for bit pair `0,0`, `01` for `0,1`, `10` for `1,0`, `11` for `1,1`.
- **Byte order:** 8 bits per byte, MSB-first pairs. No byte gap.
- **Check:** CRC-8, polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended and encoded as four cells. The receiver treats the last byte before the 600 ns no-strobe end marker as the check byte.
- **End:** After the last check cell’s `ACK` returns high at `T+600+r`, sender waits 200 ns, then at `T+800+r` drives `D0=0`, `D1=0` and holds `STR=0` for 600 ns. Message ends 600 ns later. A 600 ns absence of `STR` high is longer than any legal cell gap, so it is unambiguous.

### 3. Answers
For each cell whose `STR` falling edge occurs at time `F = T+400`:
- Receiver waits `r`, where `0 ≤ r ≤ 200 ns`.
- At `F+r`, receiver pulls `ACK` low.
- At `F+r+200`, receiver releases `ACK` high.
- Sender must see `ACK` high before starting the next cell; it waits an additional 200 ns after `ACK` returns high.
- If `ACK` has not returned high within 400 ns after `STR` falling edge, sender aborts.

### 4. Worked example: data `0xA5`
Check byte = `0x72`.
Data `0xA5` = `1010 0101`; MSB-first pairs: `10,10,01,01` → cell values `2,2,1,1`.
Check `0x72` = `0111 0010`; MSB-first pairs: `01,11,00,10` → cell values `1,3,0,2`.
Example uses `r=0`.

Cell starts: `600, 1400, 2200, 3000, 3800, 4600, 5400, 6200`.

Before t=0: `D0=0`, `D1=0`, `STR=0`, `ACK=1`.

`D0: 0 before 0; 1@0, 0@600, 1@2200, 0@5400`

`D1: 0 before 0; 1@0, 0@2200, 1@4600, 0@5400, 1@6200, 0@7000`

`STR: 0 before 0; 1@0, 0@600, 1@800, 0@1000, 1@1600, 0@1800, 1@2400, 0@2600, 1@3200, 0@3400, 1@4000, 0@4200, 1@4800, 0@5000, 1@5600, 0@5800, 1@6400, 0@6600`

`ACK: 1 before 0; 0@1000, 1@1200, 0@1800, 1@2000, 0@2600, 1@2800, 0@3400, 1@3600, 0@4200, 1@4400, 0@5000, 1@5200, 0@5800, 1@6000, 0@6600, 1@6800`

End marker starts at t=7000; `STR` stays low for 600 ns. Message ends at t=7600.

---

## P07 — Run-Length

### 1. Wires, drivers, resting levels
- `R`: open-drain, sender-driven only. Resting level `1`.
- No receiver-driven wire.
- Sender pulls `R` low for pulses; every inter-pulse gap is high for 200 ns.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** At t=0 sender pulls `R` low for 800 ns, then releases high for 200 ns. First bit begins after that 200 ns high gap.
- **Bit 0:** Pull `R` low for 200 ns, release high for 200 ns.
- **Bit 1:** Pull `R` low for 400 ns, release high for 200 ns.
- **Byte order:** 8 bits per byte, LSB first. No byte gap.
- **Check:** First byte is a byte count `N`, 1 to 16. Then `N` data bytes are sent. The next byte is the check byte. Check = bitwise XOR of the count byte and all data bytes. The check byte is sent as 8 normal bit pulses. The receiver knows the check byte because it has read the count and exactly `N` data bytes; the next byte is check.
- **End:** Pull `R` low for 600 ns, then release high. Message ends at the rising edge after the 600 ns low pulse.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
Count byte = `0x01`. Check = `0x01 XOR 0xA5 = 0xA4`.
Bytes sent: `0x01`, `0xA5`, `0xA4`.
Bits LSB-first:
`01` → `1,0,0,0,0,0,0,0`
`A5` → `1,0,1,0,0,1,0,1`
`A4` → `0,0,1,0,0,1,0,1`

Before t=0: `R=1`.

`R: 1 before 0; 0@0, 1@800, 0@1000, 1@1400, 0@1600, 1@1800, 0@2000, 1@2200, 0@2400, 1@2600, 0@2800, 1@3000, 0@3200, 1@3400, 0@3600, 1@3800, 0@4000, 1@4200, 0@4400, 1@4800, 0@5000, 1@5200, 0@5400, 1@5800, 0@6000, 1@6200, 0@6400, 1@6600, 0@6800, 1@7200, 0@7400, 1@7600, 0@7800, 1@8200, 0@8400, 1@8600, 0@8800, 1@9000, 0@9200, 1@9600, 0@9800, 1@10000, 0@10200, 1@10400, 0@10600, 1@11000, 0@11200, 1@11400, 0@11600, 1@12000, 0@12200, 1@12800`

Message ends at t=12800.

---

## P08 — Handshake-Byte

### 1. Wires, drivers, resting levels
- `REQ`: sender-driven. Resting level `1`.
- `DAT`: sender-driven. Resting level `0`.
- `CHK`: sender-driven. Resting level `0`. High during the check byte only.
- `ACK`: open-drain, receiver-driven. Resting level `1`.
- Sender drives `REQ` low for requests; receiver pulls `ACK` low for answers.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** At t=0 sender drives `DAT=0`, `CHK=0`, pulls `REQ` low for 400 ns, releases high for 200 ns. First bit begins at t=600.
- **Bit cycle:** At bit start `T`, sender sets `DAT` to the bit value and sets `CHK=0` for a data byte or `CHK=1` for the check byte. Sender waits 200 ns, then pulls `REQ` low at `F=T+200`. Receiver samples at `F+r`; sender waits for `ACK` to return high, releases `REQ` high at `ACK` rising edge plus `s`, then waits 200 ns before the next bit.
- **Bit 0:** Sender sets `DAT=0`.
- **Bit 1:** Sender sets `DAT=1`.
- **Byte order:** 8 bits per byte, LSB first. No byte gap.
- **Check:** CRC-8, polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended as 8 normal bit cycles with `CHK=1`. The receiver knows the check byte because `CHK` is high during those 8 bits.
- **End:** After the last check bit’s 200 ns post-`ACK` wait, sender drives `DAT=0`, `CHK=0`, pulls `REQ` low for 600 ns. Receiver answers on `ACK` low for 600 ns. Message ends when `ACK` returns high.

### 3. Answers
For every bit whose `REQ` falling edge occurs at time `F`:
- Receiver waits `r`, where `0 ≤ r ≤ 200 ns`.
- At `F+r`, receiver samples `DAT` and `CHK` and pulls `ACK` low.
- At `F+r+200`, receiver releases `ACK` high.
- Sender releases `REQ` high at `ACK` rising edge plus `s`, where `0 ≤ s ≤ 200 ns`.
- For the end request, at `F+r` receiver pulls `ACK` low for 600 ns.
- If `ACK` has not returned high within 600 ns after a bit `REQ` falling edge, sender aborts.

### 4. Worked example: data `0xA5`
Check byte = CRC-8/ATM, poly `0x07`, init `0x00`, MSB-first = `0x72`.
Data bits LSB-first: `1,0,1,0,0,1,0,1`.
Check bits LSB-first: `0,1,0,0,1,1,1,0`.
Example uses `r=0`, `s=0`.

Before t=0: `REQ=1`, `DAT=0`, `CHK=0`, `ACK=1`.

`REQ: 1 before 0; 0@0, 1@400, 0@800, 1@1000, 0@1400, 1@1600, 0@2000, 1@2200, 0@2600, 1@2800, 0@3200, 1@3400, 0@3800, 1@4000, 0@4400, 1@4600, 0@5000, 1@5200, 0@5600, 1@5800, 0@6200, 1@6400, 0@6800, 1@7000, 0@7400, 1@7600, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9400, 0@9800, 1@10000, 0@10200, 1@10800`

`DAT: 0 before 0; 1@600, 0@1200, 1@1800, 0@2400, 1@3600, 0@4200, 1@4800, 0@5400, 1@6000, 0@6600, 1@7800, 0@9600`

`CHK: 0 before 0; 1@5400, 0@10200`

`ACK: 1 before 0; 0@800, 1@1000, 0@1400, 1@1600, 0@2000, 1@2200, 0@2600, 1@2800, 0@3200, 1@3400, 0@3800, 1@4000, 0@4400, 1@4600, 0@5000, 1@5200, 0@5600, 1@5800, 0@6200, 1@6400, 0@6800, 1@7000, 0@7400, 1@7600, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9400, 0@9800, 1@10000, 0@10200, 1@10800`

Message ends at t=10800.

---

## P09 — Phase-Slip

### 1. Wires, drivers, resting levels
- `A`: sender-driven. Resting level `0`.
- `B`: sender-driven. Resting level `0`.
- `CHK`: sender-driven. Resting level `0`. High during the check byte only.
- No receiver-driven wire.
- Every bit cell is 800 ns and begins and ends with `A=0`, `B=0`.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** At t=0 sender drives `A=1` and `B=1` simultaneously for 600 ns. At t=600 sender drives both low for 200 ns. First bit cell begins at t=800.
- **Bit 0:** At cell start `T`, `A` rises at `T`, `B` rises at `T+200`, both fall at `T+400`. Both remain low until `T+800`.
- **Bit 1:** At cell start `T`, `B` rises at `T`, `A` rises at `T+200`, both fall at `T+400`. Both remain low until `T+800`.
- **Byte order:** 8 bits per byte, LSB first. No byte gap.
- **Check:** CRC-8, polynomial `0x07`, initial value `0x00`, MSB-first over the data bytes in message order. The check byte is appended as 8 normal bit cells with `CHK=1`. The receiver knows the check byte because `CHK` is high during those 8 cells.
- **End:** After the last check bit cell’s simultaneous fall at `T+400`, sender holds `A=0`, `B=0` for 600 ns. Message ends at the end of that 600 ns low period.

### 3. Answers
None. No receiver-driven wire.

### 4. Worked example: data `0xA5`
Check byte = `0x72`.
Data bits LSB-first: `1,0,1,0,0,1,0,1`.
Check bits LSB-first: `0,1,0,0,1,1,1,0`.

Before t=0: `A=0`, `B=0`, `CHK=0`.

`A: 0 before 0; 1@0, 0@600, 1@1000, 0@1200, 1@1600, 0@2000, 1@2600, 0@2800, 1@3200, 0@3600, 1@4000, 0@4400, 1@5000, 0@5200, 1@5600, 0@6000, 1@6600, 0@6800, 1@7200, 0@7600, 1@8200, 0@8400, 1@8800, 0@9200, 1@9600, 0@10000, 1@10600, 0@10800, 1@11400, 0@11600, 1@12200, 0@12400, 1@12800, 0@13200`

`B: 0 before 0; 1@0, 0@600, 1@800, 0@1200, 1@1800, 0@2000, 1@2400, 0@2800, 1@3400, 0@3600, 1@4200, 0@4400, 1@4800, 0@5200, 1@5800, 0@6000, 1@6400, 0@6800, 1@7400, 0@7600, 1@8000, 0@8400, 1@9000, 0@9200, 1@9800, 0@10000, 1@10400, 0@10800, 1@11200, 0@11600, 1@12000, 0@12400, 1@13000, 0@13200`

`CHK: 0 before 0; 1@7200, 0@13200`

Message ends at t=13800.

---

## P10 — Token-Pass

### 1. Wires, drivers, resting levels
- `REQ`: sender-driven. Resting level `1`.
- `DAT`: sender-driven. Resting level `0`.
- `TOK`: open-drain, receiver-driven only. Resting level `1`.
- Sender pulls `REQ` low for requests. Receiver pulls `TOK` low for answers.

### 2. Start, bit 0, bit 1, byte gap, check, end
- **Start:** There is no separate start marker. Before t=0: `REQ=1`, `DAT=0`, `TOK=1`. At t=0 sender sets `DAT=0` and begins one **start-dummy** bit cycle. The receiver answers it exactly like a bit cycle but does not shift its `DAT` value into any byte. The first real bit begins after the start-dummy cycle’s `TOK` high plus 200 ns.
- **Bit cycle, general:** For a bit starting at `T`, sender sets `DAT` to the bit value at `T`, waits 200 ns, then pulls `REQ` low at `F=T+200` for 200 ns. Sender releases `REQ` high at `F+200`. Receiver samples `DAT` at `F+r`, where `0 ≤ r ≤ 200 ns`. Sender waits for `TOK` to return high, then waits 200 ns. Next bit starts at `T' = T + 600 + r`.
- **Bit 0:** At `T`, sender drives `DAT=0`; at `T+200`, `REQ` low for 200 ns. Receiver answers `TOK` low for 200 ns starting at `T+200+r`.
- **Bit 1:** At `T`, sender drives `DAT=1`; at `T+200`, `REQ` low for 200 ns. Receiver answers `TOK` low for 200 ns starting at `T+200+r`.
- **Byte order:** 8 bits per byte, LSB first. No byte gap; the next byte begins with the next bit cycle immediately after the normal 200 ns post-`TOK` wait.
- **Check:** First byte is count `N`, 1 to 16. Then `N` data bytes. The next byte is check. Fletcher-16 folded to 8 bits over the count byte and all data bytes in message order: initialize `A=0`, `B=0`; for each byte `x` do `A=(A+x) mod 255`, then `B=(B+A) mod 255`; form `F=(B<<8)|A`; check byte is `(F & 0xFF) XOR ((F >> 8) & 0xFF)`. Send check as 8 normal bit cycles. Receiver knows check because after count `N` and exactly `N` data bytes, the next 8 bits are check.
- **End:** After the last check bit’s `TOK` high plus 200 ns, at time `E` sender drives `DAT=0` and pulls `REQ` low for 600 ns. Receiver answers on `TOK`: low for 600 ns if check is correct, or low for 400 ns if check is wrong. Message ends when `TOK` returns high after that answer. Sender releases `REQ` high at `E+600`.

### 3. Answers
For every start-dummy or data/check bit, counted from the `REQ` falling edge at time `F`:
- Receiver waits `r`, where `0 ≤ r ≤ 200 ns`.
- At `F+r`, receiver samples `DAT` and pulls `TOK` low.
- At `F+r+200`, receiver releases `TOK` high.
- For the start dummy, receiver discards the sampled `DAT`.
- Sender must see `TOK` high before starting the next bit, then waits 200 ns.
- If `TOK` has not returned high within 800 ns after `F`, sender aborts.

For the end request, counted from the `REQ` falling edge at time `E`:
- Receiver waits `r`, where `0 ≤ r ≤ 200 ns`.
- At `E+r`, receiver pulls `TOK` low.
- If check is correct, receiver releases `TOK` high at `E+r+600`.
- If check is wrong, receiver releases `TOK` high at `E+r+400`.
- Message ends at that `TOK` rising edge.

### 4. Worked example: data `0xA5`
Message bytes: count `0x01`, data `0xA5`, check `0x01`.
Fletcher over `0x01`, `0xA5`: after `0x01`, `A=1`, `B=1`; after `0xA5`, `A=0xA6`, `B=0xA7`; `F=0xA7A6`; check = `0xA6 XOR 0xA7 = 0x01`.
Bits LSB-first:
`01` → `1,0,0,0,0,0,0,0`
`A5` → `1,0,1,0,0,1,0,1`
`01` → `1,0,0,0,0,0,0,0`
Example uses `r=0`.

Before t=0: `REQ=1`, `DAT=0`, `TOK=1`.

`REQ: 1 before 0; 0@200, 1@400, 0@800, 1@1000, 0@1400, 1@1600, 0@2000, 1@2200, 0@2600, 1@2800, 0@3200, 1@3400, 0@3800, 1@4000, 0@4400, 1@4600, 0@5000, 1@5200, 0@5600, 1@5800, 0@6200, 1@6400, 0@6800, 1@7000, 0@7400, 1@7600, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9400, 0@9800, 1@10000, 0@10400, 1@10600, 0@11000, 1@11200, 0@11600, 1@11800, 0@12200, 1@12400, 0@12800, 1@13000, 0@13400, 1@13600, 0@14000, 1@14200, 0@14600, 1@14800, 0@15000, 1@15600`

`DAT: 0 before 0; 1@600, 0@1200, 1@5400, 0@6000, 1@6600, 0@7200, 1@8400, 0@9000, 1@9600, 0@10800`

`TOK: 1 before 0; 0@200, 1@400, 0@800, 1@1000, 0@1400, 1@1600, 0@2000, 1@2200, 0@2600, 1@2800, 0@3200, 1@3400, 0@3800, 1@4000, 0@4400, 1@4600, 0@5000, 1@5200, 0@5600, 1@5800, 0@6200, 1@6400, 0@6800, 1@7000, 0@7400, 1@7600, 0@8000, 1@8200, 0@8600, 1@8800, 0@9200, 1@9400, 0@9800, 1@10000, 0@10400, 1@10600, 0@11000, 1@11200, 0@11600, 1@11800, 0@12200, 1@12400, 0@12800, 1@13000, 0@13400, 1@13600, 0@14000, 1@14200, 0@14600, 1@14800, 0@15000, 1@15600`

Message ends at t=15600.

---
---

# Added by us, not by DeepSeek

Three wording clarifications, written down on Dec 24, 2026, before any program for this set was written. They agree with DeepSeek's own worked examples.

- **P06:** the message has ended if no `STR` rise has come 600 ns after `ACK` returned high. A normal next `STR` rise comes 400 ns after it.
- **P08:** the first request after the eight `CHK=1` bits is always the end request, whatever `DAT` and `CHK` read. The 200 ns wait before the next bit or the end request counts from `REQ` going high.
- **P09:** `CHK` rises at the start of the first check cell and falls together with `A` and `B` in the last check cell (13200 in the example).
