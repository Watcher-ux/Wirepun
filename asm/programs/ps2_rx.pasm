; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; PS/2 device-to-host frame (keyboard or mouse sending a byte): start 0, 8 data
; bits LSB first, odd parity, stop 1. CLK and DATA are open drain; the DEVICE makes
; the clock. Data changes while CLK is high and is read on the CLK fall.
; Party A = device, party B = host.
; Role A: PS/2 device: sends each byte from its TX FIFO.
; Role B: PS/2 host. Checks start, odd parity and stop on the CLK falls; RX FIFO gets the byte.
; Role MON: passive sniffer, same checks and RX bytes as B.
; Parity is made and checked on chip (parodd rows); ldc clears it at the start of a frame.
; P0 = a quarter CLK period - 1 (CLK low 1 row, high 2 rows). Real PS/2 (10-16.7 kHz)
; at 60 MHz: P0 about 900-1500. No inhibit check.
; prove: p0=4-5 depth=450
.lanes clk dat
.opendrain clk dat
.bitorder lsb
.period P0 1500
.errvec idle

idle:  clk=1@A dat=1@A ld.A ldc c0,8                  ; device waits for a byte
start: dat=0@A t=P0                                   ; start bit, set while CLK is high
       clk=0@A dat=0@A sync=clk:fall t=P0 nowdt       ; host checks it on the CLK fall
       clk=1@A sync=clk:rise t=P0
bit:   dat=D@A t=P0                                   ; data changes while CLK is high
       clk=0@A dat=D@A shift sync=clk:fall t=P0       ; host samples on the fall
       clk=1@A sync=clk:rise t=P0 jnz c0,bit
       st.A                                           ; host and MON store the byte
par:   dat=D@A t=P0 parodd                            ; device sends the odd-parity bit
       clk=0@A dat=D@A sync=clk:fall t=P0 parodd      ; host and MON check it on the fall
       clk=1@A sync=clk:rise t=P0
stop:  dat=1@A t=P0
       clk=0@A dat=1@A sync=clk:fall t=P0             ; host checks the stop bit is high
       clk=1@A sync=clk:rise t=P0 frame jmp idle
