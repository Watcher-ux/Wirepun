# fit: two messages on one wire at the same moment

Give it two protocol programs. It works out how both talkers can share one wire at the same time, so
that each listener, running its ordinary program, reads its own message, or it says which two rows
clash. It writes the talker programs, and it checks them on the chip's own Verilog.

![One wire, read as JaneStreet at 115200 baud and as TinyTapeout at 57600 baud](../docs/one_wire.svg)

*From `docs/one_wire.svg`: the texts that `test/test_fit.py` sends through the pins and `sigrok_check.py` has sigrok read.
The [short version](../docs/one_wire_hi_5.svg), "Hi" and "5", is easier to follow bit by bit.*

## Why it can work

A UART receiver looks at the wire in the middle of each bit. An I2C or SPI listener looks when its
clock moves. In between, nobody looks, and the wire can show anything. The rows of a program already
say who drives each wire, when the other side looks, and what it must see. So the tool:

1. follows one message of each program, with every data bit kept as an unknown;
2. writes down, slot by slot, what each wire must show, or that nobody is looking;
3. searches every way to slide the two messages past each other until no wire has to show two things
   in one slot. Because the bits are unknowns, a plan holds for every byte;
4. turns the plan into two talker programs. The second one starts on the first one's opening edge, so
   they stay in step.

There is nothing about UART, SPI or I2C in it.

## Use it

```sh
python3 fit/fit.py uart_full:line i2c_write:sda --rate 115200 --hold 2
```

It prints the plan, writes the programs and `setup.txt` (periods, registers, the order in which the
host sends) to `fit/out/`, and runs 20 random rounds on the RTL. Needs Icarus Verilog.

| Command | What it does |
|---|---|
| `python3 fit/fit.py --table` | every pair of the example programs |
| `python3 fit/prove.py uart_full:line i2c_write:sda` | proves a plan for every byte value (needs SymbiYosys) |
| `python3 fit/sigrok_check.py` | lets sigrok read two texts from one recorded wire (needs sigrok-cli) |
| `python3 fit/fit.py --programs` | rewrites `fit/programs/` |
| `python3 fit/prove.py --formal` | rewrites the three proofs kept in `formal/` |
| `python3 fit/made_up.py 0 300` | tries the tool on random protocols |
| `python3 fit/figure.py` | redraws the two pictures |

## Add a protocol

Write its `.pasm` program as usual. That is all: name the file and the lane that goes on the shared wire.

```sh
python3 fit/fit.py --alone my_new.pasm:data      # do its bytes arrive by itself, and what was read from it
python3 fit/fit.py --table my_new.pasm:data      # beside each example program
```

**Worked out from the program:** which lanes it uses, how many bytes a message takes, which lanes are
clocks, whether the listener keeps its own time, rules like "SDA may not move while SCL is high",
parity, acknowledge bits, and when the other device has the wire.

**Given by hand:**

* the name of the shared lane;
* how fast to run it: `--slot` (clocks in a time slot) or `--rate` (baud);
* `--hold`, if a real device needs a slower clock than the plan gives it. The rows don't say how fast a
  device is, so `setup.txt` lists the shortest clock pulses to compare with its data sheet;
* for the sigrok check only, which of sigrok's decoders fits.

**Refused, with the reason:** a program where the other device makes the clock, that branches on what it
hears, that uses the CRC unit or line coding set by the host (USB), that doesn't return to its waiting
row after 16 bytes at most, or two programs that need more than 4 wires. "No answer" means that the
search was cut short, and is never a refusal.

## What fits

Shared: the data wire. Clocks and selects get their own wires, 4 at most.

| | uart_full | uart | uart_8e1 | i2c_write | i2c_read | spi_mode0 | spi_mode1 | spi_mosi | spi_mosi1 | ps2_rx |
|---|---|---|---|---|---|---|---|---|---|---|
| **uart_full** | **yes** | clash | clash | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** |
| **uart** |  | clash | clash | **yes** | clash | **yes** | **yes** | **yes** | **yes** | **yes** |
| **uart_8e1** |  |  | clash | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** | **yes** |
| **i2c_write** |  |  |  | **yes** | **yes** | 5+ wires | 5+ wires | **yes** | **yes** | **yes** |
| **i2c_read** |  |  |  |  | **yes** | 5+ wires | 5+ wires | **yes** | **yes** | **yes** |
| **spi_mode0** |  |  |  |  |  | 5+ wires | 5+ wires | 5+ wires | 5+ wires | 5+ wires |
| **spi_mode1** |  |  |  |  |  |  | 5+ wires | 5+ wires | 5+ wires | 5+ wires |
| **spi_mosi** |  |  |  |  |  |  |  | 5+ wires | 5+ wires | **yes** |
| **spi_mosi1** |  |  |  |  |  |  |  |  | 5+ wires | **yes** |
| **ps2_rx** |  |  |  |  |  |  |  |  |  | **yes** |

33 of 55 pairs fit. 6 clash on the shared wire, and 16 need more wires than the four that all engines can share.

The other examples: PS/2 towards the keyboard (`ps2_tx`), where the keyboard makes the clock; the endless `stream`;
the USB programs; and `arb`, `i2c_sniff`, `i2c_read_cs` and `i2c_read_ts`, which branch on what they hear, are refused.

Two UARTs fit at a speed ratio of 2:1. The faster one then sends two characters for every one of the
slower and can't pause, because its receiver would take the other's bits for a new character. At the same speed they can't: both start on the same edge, so both
look at the same moments. `uart` and `uart_8e1` follow every edge on the wire, which leaves less free time.

## How it is checked

* **Random rounds:** every pair that fits runs on the RTL, both listeners with the example programs
  (their lanes put in the order of the wires, nothing else changed).
* **Proofs:** 20 of the 33 pairs are proved on the RTL for every byte value. Each has two controls that
  must fail and do: one claims that the round never ends, one runs the second talker 25% slow. The other
  13 use `uart` or `uart_8e1`, whose listeners follow every edge, and the solver has not finished those.
  Three are kept in `formal/` and run with the others.
* **Another decoder:** sigrok, which I didn't write, reads both messages from one recording of the wires,
  for all 33 pairs.
* **Pins:** `test/test_fit.py` loads the programs through the host SPI. Receivers written in Python watch
  the pads, and one of them is an I2C target that pulls SDA low for its ACKs.
* **Made-up protocols:** `fit/made_up.py 0 700` makes 700 pairs of random protocols (some beside an
  example program). The tool says that 441 of them fit, and in all of those both messages arrive in every
  round on the RTL. It refuses the other 259. While I built the tool, this found four bugs in it, now fixed: a loop
  counter that cleared the parity, loops nested deeper than the two counters allow, a talker that held the wire
  the other one had to move, and a time slot too short for a listener with many rows between two edges.

## Limits

* One chip sends both messages. It can't squeeze a message in beside a talker it doesn't control.
* It costs speed. Beside text at 115200 baud, an I2C write of two bytes takes 174 µs. Alone, at 400 kHz, it takes
  about 50 µs. This is not extra bandwidth.
* A proof covers one round, a few messages a side, at a slot of 8 clocks. Longer texts repeat the round.
* "Refused" means no plan on the time grids tried, with up to 8 messages. It is not a law of nature.
* The wire is pulled up and never driven high, and some pulses are short (0.4 µs at 115200 baud), so a
  long or slow wire would blur them.
* The receiver's clock has to be good: in simulation a plain UART receiver could be off by about 2% at
  115200 baud, and by about 1% at 57600 on the two-speed wire.
* Simulation only. It has not run on real wires.
* The text only flows while the other messages are sent.

## What it is good for

Debug text from a board with no spare pin: the controller already writes to an I2C or SPI device, and the
same data wire also carries UART text, read with an ordinary USB-serial adapter. The device sees its
usual messages.

It also makes test signals for tools that watch a bus: one waveform that means two things, on purpose.

## Earlier work

* [CANflict](https://doi.org/10.1145/3548606.3560618) (de Faveri Tron, Longari, Carminati, Polino and Zanero, CCS 2022) is the
  closest. A microcontroller's UART, SPI or I2C block sends a waveform that is also a valid CAN frame, to attack a CAN bus.
  UART and I2C each have a procedure of their own for finding one, and protocols other than CAN are left as future work.
  There, the same bits are read in two ways. Here, the two messages are independent, and the tool starts from any two programs it can follow.
* [Fillory of PHY](https://www.usenix.org/conference/woot16/workshop-program/presentation/bratus) (Bratus, Goodspeed, Albertini
  and Solanky, WOOT 2016) does this for digital radio: signals of one kind of radio that another kind also receives, and a method for finding such pairs.
* CAN+ (Ziermann, Wildermann and Teich, DATE 2009) and Bosch's US 9,461,937 put extra data into the part of a CAN bit
  that ordinary receivers don't look at.

I have not found an earlier tool that does this for ordinary wired protocols.
