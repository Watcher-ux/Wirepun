; PS/2 device-to-host frame (keyboard or mouse sending a byte): start 0, 8 data
; bits LSB first, odd parity, stop 1. CLK and DATA are open drain; the DEVICE makes
; the clock. Data changes while CLK is high and is read on the CLK fall.
; Party A = device, party B = host.
; Role A: PS/2 device. TX FIFO: the data byte, then a byte whose bit 0 is the parity bit.
; Role B: PS/2 host. Checks start and stop on each CLK fall. RX FIFO: the data byte,
;   then a byte whose bit 7 is the parity bit that arrived.
; Role MON: passive sniffer, same RX bytes as B.
; Parity: lab-b has no parity logic, so host software computes it (A side) and checks it
; (B and MON side). The bit itself is sent and received by the engine like a data bit.
; P0 = a quarter CLK period - FL (CLK low 1 row, high 2 rows). Real PS/2 (10-16.7 kHz)
; at 60 MHz: P0 about 900-1500. No inhibit check: lab-b has no readback.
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
       st.A                                           ; host and MON store the data byte
       ld.A                                           ; device loads its parity byte
par:   dat=D@A t=P0
       clk=0@A dat=D@A shift sync=clk:fall t=P0
       clk=1@A sync=clk:rise t=P0 st.A                ; host and MON store the parity byte
stop:  dat=1@A t=P0
       clk=0@A dat=1@A sync=clk:fall t=P0             ; host checks the stop bit is high
       clk=1@A sync=clk:rise t=P0 frame jmp idle
