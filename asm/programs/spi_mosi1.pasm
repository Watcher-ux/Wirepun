; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; SPI mode 1 listener for MOSI only (CPHA=1: data changes on the leading SCK edge and is
; sampled on the trailing one): spi_mode1.pasm without the MISO lane and its FIFO ops, so a
; passive engine (role MON) stores exactly one byte per CS frame. With the SCK lane's
; polarity bit set (register 7 bit 5) it is a mode 3 listener. Used by driver/identify.py
; next to spi_mosi.pasm (modes 0 and 2) to tell the SPI mode of an unknown bus.
; Lanes cs sck mosi as in spi_mode1.pasm (lane 3 unused).
; prove: roles=A,MON
.lanes cs sck mosi
.bitorder msb
.period P0 9
.errvec idle

idle:  ldc c0,8
sel:   cs=0@A sck=0@A sync=cs:fall t=P0 nowdt
lead:  cs=0@A sck=1@A mosi=D@A sync=sck:rise t=P0
trail: cs=0@A sck=0@A mosi=D@A shift sync=sck:fall t=P0 jnz c0,lead
desel: cs=1@A sck=0@A sync=cs:rise t=P0 st.A frame jmp idle
