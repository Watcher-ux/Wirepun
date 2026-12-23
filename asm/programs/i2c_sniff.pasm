; SPDX-FileCopyrightText: © 2026 Ansh Choubey
; SPDX-License-Identifier: Apache-2.0
; I2C sniffer for role MON (passive): any transaction. After a START it takes bytes of
; 8 bits plus ACK or NACK, until a STOP or a repeated START, so writes of any length and
; register reads (repeated START, NACK on the last byte) both pass. Every byte, address
; bytes included, goes to the RX FIFO; one frame per STOP.
; The first bit of each byte can also be the SDA level just before a STOP or a repeated
; START, so after sampling it the engine watches both lines while SCL stays high: SCL
; falling means it was a data bit, SDA rising is a STOP, SDA falling a repeated START.
; Each watch row lasts P0 + 1 clocks; at P0 = 4 that is well inside the 0.6 us that I2C
; keeps SCL high at 400 kHz. ACK/NACK is not checked (a read ends in NACK).
; Errors: SDA falling while SCL is low where a START is expected.
.lanes scl sda
.opendrain scl sda
.bitorder msb
.period P0 4
.errvec resync

idle:  scl=1@A sda=1@A
start: scl=1@A sda=0@A sync=sda:fall t=P0 nowdt   ; START: SDA falls while SCL high
       scl=0@A sync=scl:fall t=P0 nowdt
byte:  ldc c0,7
first: scl=1@A sda=D@A shift sync=scl:rise t=P0 nowdt   ; first bit (or the level before P/Sr)
       sda=0@A soft obs=full t=P0 jf hi
lo:    scl=1@A sda=0@A soft obs=full t=P0 jnf lo  ; both unchanged: keep watching
       scl=1@A soft obs=full t=P0 jf bits         ; SCL fell: it was a data bit
       frame jmp idle                             ; SDA rose with SCL high: STOP
hi:    scl=1@A sda=1@A soft obs=full t=P0 jnf hi
       scl=1@A soft obs=full t=P0 jf bits
       scl=0@A sync=scl:fall t=P0 nowdt jmp byte  ; SDA fell with SCL high: repeated START
bits:  scl=1@A sda=D@A shift sync=scl:rise t=P0 nowdt
       scl=0@A sync=scl:fall t=P0 nowdt jnz c0,bits
       scl=1@A sync=scl:rise t=P0 nowdt st.A      ; ACK or NACK clock: store the byte
       scl=0@A sync=scl:fall t=P0 nowdt jmp byte

resync: scl=1@A sda=1@A sync=sda:rise nowdt soft jf resync  ; wait for a STOP, then idle
       jmp idle
