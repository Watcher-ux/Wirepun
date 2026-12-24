# Notes on single entries

What a reader of the results should know beyond the score table. "Host" = work done outside the chip that is not drawing the signal.

## Batch 1
- **em4100:** host makes and checks the parity bits. The chip makes the header, Manchester code, stop bit and repeats.
- **swim:** marked "own reader": it is sigrok's own swim decoder, run from a file because it crashes on raw recordings. The listener's answer times (3 us, 10 us) are the card's choice. One command per engine start. A frame with wrong parity gets no answer; a real STM8 answers 0. With pulse lengths jittered inside the limits, which the judge does not do, sigrok's reader got 13 of 40 in the writer's own check while the chip read all 40.
- **dmx512:** one packet per engine start. The card allows 60 MHz only in practice: at slow chip clocks the edges round too far.
- **miller:** host works out CRC_A, chip makes and checks parity.
- **rc_encode:** host packs 12 code bits into 3 bytes, the chip repeats the word four times. Needed the recording fix of Dec 24 (see Changes in RULES.md).
- **microwire:** one program both ways.
- **lpc:** slowed to 1 MHz (real: 33 MHz), so PARTIAL at most. Own reader: sigrok's decoder misreads correct cycles. When listening, the program can't see the clock and frame wires (an engine sees 4 pads): it times itself from the first data wire that moves, so it only works at the one clock rate it is set for. Host swaps the two halves of the data byte.
- **cec:** host deals the bytes to two engines in turn. The talker doesn't stop when nobody acknowledges.

How it was kept apart: the two card writers never saw a program, the two program writers never opened a card. One card writer searched the program guide for two words and saw a few lines of it; nothing from it was used.

## Batch 2
- **t55xx:** sigrok's settings are set to the datasheet's gap ranges. The tag's reply is not tested.
- **maple_bus:** console to peripheral frames only.
- **rgb_led_ws281x:** the pulse limits cover both editions of the datasheet.
- **usb_power_delivery:** GoodCRC answers are required both ways. Not checked: the whole preamble, the 195 us answer deadline when listening, silence after a bad CRC. The description shows the code that builds a frame, because the other side needs it.
- **dali:** the sender's clock is up to 5% off, not the standard's 10%, because sigrok's reader rounds tightly. Commands that must be sent twice are sent once.
- **sdcard_sd:** commands and responses only. The four data wires are not tested because sigrok ignores them.
- **swd:** the target always answers OK.
- **qi:** packets 06 and 81 crash sigrok's reader and are left out, and so are packets with an even byte count.
- Parts of the SD, SWD and Qi cards rest on the card writer's general knowledge: only partial copies of the documents could be opened.
- Host's part in the programs: t55xx packs the bits into bytes; maple_bus makes and drops the XOR checksum; usb_power_delivery makes the CRC-32 and the GoodCRC answer's content; swd packs the request and handles the parity bits.
- **Answers that depend on what was just heard (usb_power_delivery, sdcard_sd):** in the judge the host loads the answer before the message arrives, so it knows it early. An extra check outside the score (`tools/live_answer.py`) loads it only after the chip has handed over the header (USB PD) or the command (SD): 20 of 20 for both. The chip itself doesn't check the CRC of a received PD frame and would answer a bad one.
- usb_power_delivery uses 200 rows, loaded into both memories, so the table counts 400.

## Batch 3
- "Own reader" at dsi, spdif and ir_nec means sigrok's own decoder, unchanged, called through a small function: dsi gets rest in front of the recording, spdif a run-in, ir_nec a finer sampling rate plus checks sigrok leaves out.
- **avr_pdi:** one instruction with the clock start and the device's answer, 1 MHz. REPEAT stands alone.
- **dsi:** the maker's specification could not be read; polarity, order and timing come from a recording of a real controller. The 10% tolerance is borrowed from DALI.
- **ir_rc5:** the signal a receiver module gives, without the 36 kHz carrier. Repeats of a held key are not included.
- **spdif:** 2 to 4 stereo frames at 48 kHz. It starts from rest; a real stream never pauses. sigrok prints the parity bit but doesn't check it.
- **stepper_motor:** one move of 2 to 200 steps at a steady 200 to 500 steps/s. The speed must be right to about 0.05%.
- **ir_nec:** talking makes the 38 kHz carrier, listening gets a receiver module's output, as in real life. 1 to 3 repeat codes.
- **sda2506:** one byte read or one store at 25 kHz. Clock levels are at least 10 us because sigrok samples too early on faster ones.
- **tdm_audio:** two frames of 8 channels of 16 bits at 48 kHz. The clock runs only during the message.
- Host's part in the programs: spdif works out the parity bit when sending (the receiver doesn't check it); ir_nec adds the two inverted bytes; ir_nec's listener hands over a running count of repeats and the host keeps the last; sda2506 reverses the byte order; avr_pdi's answer bytes are loaded beforehand.
- tdm_audio talks at 46.9 kHz instead of 48 (6.0 MHz bit clock), inside the card's limits. spdif talks with the chip at 55.296 MHz.
- avr_pdi and stepper_motor load the same rows into both memories, so the table counts them twice.
- The program writer read one line of the chip's Verilog to settle what a store in a shift row keeps, because the manual doesn't say.

## Batch 4
- **seven_segment:** 4 to 8 characters, 500 ms each. No standard gives the times. The listener hands over the character, not the segments.
- **dcf77:** one whole minute in real time. Announcement bits are random; no leap seconds.
- **ook:** on-off keying has no message of its own, so the card uses the RadioHead ASK packet, a common one. rtl_433 reads it too (its device 67).
- **aud:** a branch trace at 10 MHz. The chip maker's chapter couldn't be opened; the format follows sigrok's decoder.
- **onewire_link:** reset, presence, then a scratchpad write or a ROM code read.
- **can:** one data frame at 500 kbit/s, standard or extended, with CRC and acknowledge. No arbitration, remote or error frames.
- **st7735:** writes only, because sigrok can't read reads.
- **ir_rc6:** mode 0 only, without the carrier. "Own reader" is sigrok's decoder unchanged, at a finer sampling rate.
- **PARTIAL, seven_segment:** both ways 20 of 20, but the host sends up to one byte more than the message: whether the number of characters is odd or even. The writer had declared it as a fixed byte; it isn't the same in every message, so it was struck out before the first try.
- **PARTIAL, aud:** both ways 20 of 20, but the listener hands over 5 bytes a branch where the message has 2 to 5. It also times itself from the first data wire that rises, not from the clock wire, so it works at 10 MHz only.
- Host's part in the others: dcf77 makes the three parity bits; ook adds the count and checksum; can packs the fields and makes the CRC-15; ir_rc6 and st7735 nothing.
- **can:** the chip acknowledges every well-formed frame, because it can't work out the CRC-15; the host drops frames with a wrong one afterwards. A real node must not acknowledge those.
- ook's listener ends at the first symbol outside the code table; the host cuts the packet to its count.
- For aud and seven_segment the program writer read parts of the chip's Verilog on how the pins are grouped, and one-line notes in this file. Neither shows a card.

## Batch 5
- **mdio:** one Clause 22 frame at about 2.5 MHz. The listener takes every frame, whatever the address.
- **wiegand:** the standard 26-bit format, one bit every 2 ms. sigrok doesn't check parity, but the bits must match.
- **morse:** 1 to 8 characters at 20 words a minute. The listener knows the speed. The 10% tolerance is the card's own.
- **graycode:** 1 to 3 movements of a rotary encoder at 2000 steps/s. The listener hands over the position at each turning point.
- **parallel:** 8 data wires and a clock, 2.5 MHz. No standard behind it. A closing 00 byte is a real extra clock, needed because sigrok prints a byte only at the next one.
- **em4305:** write and login commands, without the tag's answer. Messages with nine ones in a row are left out, because sigrok ends the command there.
- **ac97:** slowed 12 times, so PARTIAL at most. The card always makes the clock.
- **i2s:** two stereo pairs of 16 bits at 48 kHz. The clock runs only during the message.
- **PARTIAL, parallel:** both ways 20 of 20, but bits over the message. Nine wires need all three groups of pins, and an engine only sees its own group. Talking needs a count byte when the number of bytes is odd. The listener also hands over when each half saw its first change, and the host lines the wires up; it samples at a fixed 400 ns, so it works at 2.5 MHz only, and the first byte must be on the wires about 200 ns before the first clock edge.
- Host's part in the others: wiegand and em4305 make the parity bits (em4305: the column byte); ac97 passes the tag and slots 1 to 4; mdio, morse, graycode and i2s only the message.
- **mdio:** the listener samples up to 17 ns after the clock edge, so a controller that changes data 10 ns after it, allowed but unusual, could be misread.
- **graycode:** the sender assumes that directions alternate, as the card says.
- **morse:** the code table is in the program. A code outside it can be misread when receiving.

## Batch 6 (the last of the 46 signals)
- **pwm:** 1 to 8 periods with an 8-bit duty each, 977 Hz. No standard; the numbers are the card's. "Own reader" is sigrok's decoder with its percentages rounded to 256ths and the period checked. The sender's clock is only 0.1% off, because 8-bit duties can't be told apart otherwise.
- **flexray:** one static frame at 10 Mbit/s with both CRCs. No dynamic segment. Start sequence and idle length are from general knowledge.
- **am230x:** one reading. When the chip listens, the sensor answers on a fixed schedule after the start pulse.
- **jtag:** an instruction scan and a data scan with data both ways, at 1 MHz, to an ARM debug port. Which data length and answer apply depends on the instruction.
- **iec:** a whole transfer from a C64 to a drive with all handshakes. When the chip listens, the other side is a recording, so its answer times are narrower than the documents'.
- **tlc5620:** 1 to 4 words at 500 kHz with LOAD and LDAC pulses.
- Host's part in the programs: flexray's host makes and checks both CRCs (the chip checks neither); am230x's host makes the checksum and the listener hands it over unchecked; pwm, iec, tlc5620 nothing.
- **jtag, an answer known early:** the listener's answer is loaded before the scan starts, though which answer is right depends on the instruction. The live check (`tools/live_answer.py`) got 0 of 20 here: at 1 MHz there are only about 4 us between the instruction and the first answer bit, too short for the host. So the chip plays this device only when the host knows which register comes next.
- iec's talker waits for ever if no drive answers. am230x as the sensor answers any low pulse, however short.

## Batches 7 to 12: the 47 message formats
These run on top of I2C, SPI, UART and other wires. They say little about new wire signals, which is why they are counted apart: many share one program and differ in the bytes the host hands over. In all of them, when the chip plays the device, its host loads the answer before the message starts, so it knows which register will be asked for. A real device would look at the address first.

### Batch 7
- **arm_etmv3:** the bare trace stream at 2 Mbaud; real parts usually wrap it. Two packet kinds that sigrok misreads are left out.
- **amulet_ascii:** three "set" commands and the display's one-byte answer. sigrok's decoder breaks on the "get" and drawing commands.
- **enc28j60:** register, buffer and reset commands at 8 MHz.
- **adf435x:** one register write on three wires.
- **nunchuk, hdcp, xfp, mlx90614:** I2C at 100 kHz with the same wire part. hdcp leaves out messages over 17 bytes. sigrok names xfp registers wrongly unless a read starts at 0; the bytes are compared all the same.
- **mlx90614:** own reader, because sigrok's prints nothing for a correct read. In a read the check byte also covers the command.
- Programs of batch 7: one general I2C program (nunchuk, hdcp, xfp, mlx90614), one general SPI program (adf435x, and adapted for enc28j60), one UART program (arm_etmv3, amulet_ascii). The I2C device side answers every address. Host's part: the check byte of mlx90614, packing.
- The writers of this batch were stopped by a usage limit just before the end; a third session checked and finished their programs. No judged try was made before that.

### Batch 8
- **avr_isp:** a whole session with 1 to 3 instructions at 125 kHz. sigrok prints instructions it doesn't know as unknown; fuse writes are left out because it reads them as a chip erase.
- **ds243x:** memory read, scratchpad write and read. After a write the answer's CRC depends on the data just received; the listener's host has it beforehand.
- **spiflash, nrf24l01, rgb_led_spi, adns5020, ade77xx:** everyday commands at 8, 8, 2, 0.5 and 4 MHz, 1 to 8 data bytes. adns5020's burst read is left out.
- **mxc6225xu:** its own datasheet couldn't be found; the card follows a sister part and sigrok where they differ.
- Programs of batch 8: spiflash, rgb_led_spi, nrf24l01 and ade77xx use the general SPI program, some with a few rows changed; mxc6225xu the general I2C one; ds243x the bit slots of onewire_link, and the chip works out the CRC after a scratchpad write itself; avr_isp and adns5020 are new. ds243x's host sends FF for every byte to be read.

### Batch 9
- **nes_gamepad:** the chip is the gamepad when talking and a tap on the wires when listening. The console's side is not tested.
- **ssi32:** no public document; the layout follows sigrok's decoder. The CRC byte can be anything and nobody checks it.
- **cc1101:** one transaction at 4 MHz, status byte included.
- **pan1321:** AT commands and the module's answer. The manual couldn't be opened; formats come from sigrok's decoder. Reset is answered much faster than by a real module.
- **jtag_ejtag:** one register access. sigrok prints the register names one scan too late, so the bits are compared through its jtag rows.
- **onewire_network:** read, match, skip and search ROM, with one device on the wire.
- **rtc8564, pca9571:** ordinary reads and writes. sigrok's warning on pca9571 reads is expected: it assumes the power-on state.
- Programs of batch 9: cc1101 is the general SPI program unchanged, rtc8564 and pca9571 the general I2C one unchanged, jtag_ejtag this test's jtag program with a rule for 33 bits; onewire_network builds on onewire_link and does the ROM search on the chip; nes_gamepad, half of ssi32 and part of pan1321 are new.

### Batch 10
- **ds28ea00:** one function command after Match or Skip ROM.
- **arm_tpiu, arm_itm:** 2 Mbaud. tpiu: 1 to 3 packed frames; the listener hands over the packed bytes. itm: 3 to 8 packets; the sleeping PC packet is left out because sigrok's decoder would stop with an error.
- **jtag_stm32:** IDCODE, DPACC and APACC. ABORT is left out because sigrok reads it from the wrong wire. When the chip listens, the answer is loaded before the scan, as with jtag.
- **ds1307, lm75:** ordinary reads and writes at 100 kHz. sigrok's lm75 text ignores the register pointer and the sign, so many of its temperatures are wrong; the card expects those lines and compares every byte.
- **cfp:** Clause 45 address, read and write frames.
- **eeprom93xx:** all seven instructions at 1 MHz, without the busy check after a write.
- Programs of batch 10: arm_tpiu and arm_itm are the UART program unchanged, ds1307 and lm75 the general I2C one unchanged; ds28ea00, jtag_stm32 and cfp are changed versions of this test's 1-Wire, jtag and mdio programs; eeprom93xx is new. The host packs tpiu's streams into frames, sends FF (ds28ea00) or 00 (eeprom93xx) for bytes to be read, and tells cfp's reads from writes by whether data follows.

### Batch 11
- **ds2408:** one of five functions after Match or Skip ROM. The long form of F5 with its CRC is left out.
- **lin:** one whole frame at 19200 baud. The answer comes from the master or a slave, so a listening chip sometimes has to answer.
- **atsha204a:** command, 13 ms wait, answer. The security chip's answers are made up by the card, not computed. Wake and sleep are left out.
- **eeprom24xx, x2444m, max7219:** everyday accesses. The busy time after a write is not tested.
- **sdcard_spi:** one command to a running card at 4 MHz, with real 512-byte block reads and writes. CMD8 and start-up are left out. When talking, the chip has to find the answers on the wire; when listening, its host is told the waits.
- **rfm12:** frequency and sync pattern commands are left out because sigrok's decoder crashes on them.
- Programs of batch 11: eeprom24xx is the general I2C program unchanged, atsha204a a longer version of it, rfm12 the SPI program unchanged, ds2408 this test's 1-Wire program with new decoding; lin, max7219, x2444m and sdcard_spi are new. The chip makes lin's and ds2408's answers' timing, the host the content.
- sdcard_spi's listener counts the FF bytes after a command, checking each one, and hands over their number instead of the bytes: about 500 out and 500 in at once is more than the host's link can carry.
- **PARTIAL, sdcard_spi:** listening 20 of 20, talking 18 of 20. The two misses are the two block writes (CMD24). The block is longer than the chip's FIFO, so the host has to top it up during the message, and in this test bench the card's side misses clock edges that pass while the host's link is busy, so its answer comes late. Against the writer's own model of a card that sees every edge, block writes came out right 18 of 18. The judge was left as it is and no second try was made.

### Batch 12
- **modbus:** one request and the answer at 19200 baud, eight functions. The 3.5-character wait is not checked.
- **midi:** single messages, chords with running status, system exclusive.
- **tca6408a, edid, mrf24j40:** ordinary accesses. edid is the whole 128-byte block a monitor is read by.
- **ook_oregon:** protocol version 3.0 only, four sensors.
- **usb_request:** low speed, one whole interrupt or control transfer with all handshakes. No NAKs, no data over several packets. The sender's clock is up to 0.5% off, not 1%. The repo already ran single low-speed USB packets; the request with its answers is new.
- Programs of batch 12: tca6408a and edid are the general I2C program unchanged, midi the UART one unchanged; modbus, mrf24j40 and ook_oregon are new with borrowed rows; usb_request is new for both sides. The chip makes the packet IDs, stuffing, the CRC16 of what it sends as the USB host and all turn-taking; the host makes the tokens' CRC5 and the device's CRC16. The USB device acknowledges without checking the CRC first, and the USB host side doesn't hand over the data the device sent back.

## The whole run
- 93 entries, one judged try each, no second tries: every score is a first try. All on the frozen chip, 20 messages each way, every card equal to its sealed hash.
- The judge was changed once, before the first judged try (see Changes in RULES.md). It caught all ten planted faults before and after.
- Rules, cards, programs and judge were written by the same AI in separate sessions. That is weaker than programs written by an outsider.
- It is a simulation of the chip's Verilog.
- A listed protocol was tested as one ordinary transaction, not as everything its standard allows. The notes above say what was left out.
- LIST2 (the 244 radio devices) was not tried.
