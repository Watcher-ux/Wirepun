<!---
This file is used to generate your project datasheet.
-->

## How it works

protoemu runs protocol programs made of wide rows. Every lane action in a row
says which party drives it (A or B). Each engine has a role register: A, B or
MON. The owner of a lane drives it; everyone else checks it at a defined
instant, so one program is a talker, a listener or a passive checker without
changes.

This is lab-b's prefetch-only test branch (hybrid plus prefetch and an optimizing assembler; the fast test branch also has a 4-row loop buffer per engine). Its four engines sit in two blocks of two,
and each block has its own program image (256 rows of 48 bits in one IHP SRAM
macro per block; bit 40 is a readback bit, bits 41-45 drive the USB helpers;
the host loads both images at once by default). Each memory serves its two
engines in fixed turns. On this fast test branch each engine asks for the rows
that can come next while a row runs (prefetch), so a row of period P lasts
P + 1 clocks (from P = 5; a branch row below that lasts 6), whatever the
other engines do or which way a branch goes. Listener rows can use `obs=track`: the engine re-centres its
bit timing on every edge of the watched lane, so it stays locked to a sender
whose clock differs from its own (strategy N14).

Ansh's three ideas are all in: programs that run both ways, several listeners
at once with an edge probe that measures an unknown bit time, and an
interposer that edits bytes as they cross the engine-to-engine bridge. Each
engine can also do USB low-speed bit stuffing and CRC5/CRC16 itself (send and
listen; not a full USB device).

## How to test

Talk to the chip over SPI mode 0 on `ui_in[0..2]` (SCK, CS_n, MOSI) and
`uo_out[0]` (MISO), SCK at most clk/8. Write program rows with command 0x01
(5 bytes a row) or 0x06 (6 bytes a row, for programs that use readback or the USB bits),
registers with 0x02, push data with 0x04, read data with 0x05, read status with
0x03. `test/test.py` does all of this from the assembler's output: a UART round
trip between the two engines, SPI full duplex, and UART plus SPI at the same
time on the pins.

On the demo board, `driver/protoemu.py` (MicroPython, for the RP2350) does all of this;
`driver/examples/uart_demo.py` runs a UART loopback and a UART on the uio pads, and
`driver/examples/identify_demo.py` names an unknown UART, SPI or I2C signal on `ui_in[4..7]`.

## External hardware

Logic analyser on the uio pads. For I2C, pull-ups on the uio pins used.
