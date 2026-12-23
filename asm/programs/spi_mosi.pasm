; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; SPI mode 0 listener for MOSI only: spi_mode0.pasm without the MISO lane and its FIFO
; ops, so a passive engine (role MON) stores exactly one byte per CS frame: the
; controller's MOSI byte. Used as the receive side of the SPI interposer: the bridge
; hands each byte to an engine running spi_mode0.pasm as controller toward the target.
; Lanes cs sck mosi as in spi_mode0.pasm (lane 3 unused).
; prove: roles=A,MON
.lanes cs sck mosi
.bitorder msb
.period P0 9
.errvec idle

idle:  ldc c0,8
sel:   cs=0@A sck=0@A mosi=D@A sync=cs:fall t=P0 nowdt
rise:  cs=0@A sck=1@A mosi=D@A shift sync=sck:rise t=P0
fall:  cs=0@A sck=0@A mosi=D@A sync=sck:fall t=P0 jnz c0,rise
desel: cs=1@A sck=0@A sync=cs:rise t=P0 st.A frame jmp idle
