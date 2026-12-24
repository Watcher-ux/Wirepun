; MAX7219: writes of 16 bits, each with its own cs pulse, as many as there are bytes for. One file: controller = tx (role A), the chip's input = rx (MON).
;   tx  0  no byte left: it stands with cs high. P0 = half a clock - 1, P1 = cs high between two writes - 1.
;   rx  8  hands over every byte; a clock while cs is high counts an error and starts a new byte. (rx is the one of adf435x/spi.pasm)
.lanes cs clk mosi
.bitorder msb
.errvec rx
.errvec.A tx
tx:    cs=1@A clk=0@A mosi=0@A t=P1 ldc c1,2
       ld.A t=1                                    ; the register: waits here for the next write
by:    cs=0@A mosi=D@A t=P0 ldc c0,8
lo:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,lo
       clk=0@A t=P0 jnz c1,nb
       jmp tx t=1
nb:    ld.A t=1 jmp by

rx:    cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt
       cs=0@A mosi=D@A shift sync=clk:rise nowdt st.A jmp rx
