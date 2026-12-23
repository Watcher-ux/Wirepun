; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; PS/2 host-to-device frame (host sending a command such as 0xFF reset or 0xED LEDs):
; the host holds CLK low, pulls DATA low (request to send, which is the start bit) and
; lets CLK go. The DEVICE then makes 12 clocks: start, 8 data bits LSB first, odd
; parity, stop (host lets DATA go), and an ACK clock with DATA pulled low by the device.
; The host changes DATA after each CLK fall; the device reads it while CLK is high.
; Party A = host, party B = device.
; Role A: PS/2 host: sends each byte from its TX FIFO.
; Role B: PS/2 device. Checks request, start, odd parity and stop; sends the ACK.
;   RX FIFO gets the byte.
; Role MON: passive sniffer, same checks and RX bytes as B, also checks the ACK.
; Parity is made and checked on chip (parodd rows), as in ps2_rx.pasm.
; P0 = a quarter CLK period - 1. The request holds CLK low 31 rows (>= 100 us for P0 >= 200).
; prove: p0=20 depth=1500
.lanes clk dat
.opendrain clk dat
.bitorder lsb
.period P0 1500
.errvec idle

idle:  clk=1@A dat=1@A ld.A ldc c0,8 t=P0            ; host waits for a byte, then a gap
       ldc c1,30
       clk=0@A sync=clk:fall t=P0 nowdt               ; host pulls CLK low (inhibit)
inh:   clk=0@A t=P0 jnz c1,inh
       clk=0@A dat=0@A t=P0                           ; request to send: DATA low
       clk=1@A dat=0@A sync=clk:rise nowdt            ; host lets CLK go; device checks DATA low
       clk=1@B dat=0@A by=B t=P0                      ; device waits a moment, host goes ahead
       clk=0@B dat=0@A by=B sync=clk:fall t=P0        ; clock 1
       clk=1@B dat=0@A by=B sync=clk:rise t=P0        ; device reads the start bit
bit:   clk=0@B dat=D@A by=B sync=clk:fall t=P0        ; host puts the bit out after the fall
       clk=1@B dat=D@A by=B shift sync=clk:rise t=P0 jnz c0,bit   ; device reads it while high
       st.A                                           ; device and MON store the byte
       clk=0@B dat=D@A by=B sync=clk:fall t=P0 obs=half parodd  ; host sends the odd-parity bit
       clk=1@B dat=D@A by=B sync=clk:rise t=P0 parodd           ; device and MON check it
       clk=0@B dat=1@A by=B sync=clk:fall t=P0 obs=half   ; stop: host lets DATA go (listeners check later)
       clk=1@B dat=1@A by=B sync=clk:rise t=P0        ; device checks it is high
       clk=0@B dat=0@B by=B sync=clk:fall t=P0        ; ACK: device pulls DATA low
       clk=1@B dat=0@B by=B sync=clk:rise t=P0        ; host and MON check the ACK
       clk=1@B dat=1@B by=B sync=dat:rise frame jmp idle  ; device lets DATA go; host waits for it
