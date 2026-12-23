<!---
This file is used to generate your project datasheet.
-->

## How it works

protoemu speaks wire protocols from small programs. A program is made of 48-bit
rows, and each row says what up to four wires do for one step of the protocol and
which party, A or B, drives each wire. Every engine has a role register. The owner
of a wire drives it; everyone else checks it or captures the data. So one program
is a talker, a listener or a passive checker, depending only on the role.

The chip has four engines in two blocks of two. Each block has its own program
memory (256 rows in an IHP 256x48 SRAM macro), read in fixed turns. While a row
runs, the engine reads the rows that can come next, so a row of period P lasts
P + 1 clocks (from P = 5), whatever the other engines do or which way a branch
goes. Listeners can re-centre on every data edge, so they follow a sender whose
clock is slightly off.

Three things build on that. Several listeners can run at once with an edge probe
that measures the bit time, to identify an unknown UART, SPI or I2C signal. A
bridge between engines with a match-and-replace rule makes an interposer that edits
bytes in flight. And each engine can do USB low-speed NRZI, bit stuffing and
CRC5/CRC16 itself, sending and checking. It is not a full USB device.

## How to test

Talk to the chip over SPI mode 0 on `ui_in[0..2]` (SCK, CS_n, MOSI) and
`uo_out[0]` (MISO), with SCK at most clock / 8. Each transfer is a command byte, an
address byte and data:

| Command | Meaning |
|---|---|
| 0x01 / 0x06 | write program rows, 5 or 6 bytes a row (6 for readback or the USB bits) |
| 0x02 / 0x03 | write / read registers |
| 0x04 / 0x05 | push / pop FIFO bytes |

On the demo board, `driver/protoemu.py` (MicroPython, for the RP2350) does this.
`driver/examples/uart_demo.py` runs a UART loopback with no wiring, then a UART on
the uio pads. `driver/examples/identify_demo.py` names an unknown UART, SPI or I2C
signal on `ui_in[4..7]`. `ISA.md` has the row format and the register map.

## External hardware

None for the loopback demo. For the others: a 3.3 V USB-serial adapter for the UART
demo, pull-ups on the uio pins used for I2C, and a logic analyser if you want to
watch the bus.
