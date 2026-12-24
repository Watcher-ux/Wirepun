; ENC28J60 on SPI. Rows of the general spi.pasm (folder adf435x), with two things of this chip added: the controller knows where a
; first transaction ends, the device knows when to answer. Lanes cs clk mosi miso.
; Host: engine 0 at tx, engine 1 at sel (cs: up P1 after the last clock), engine 2 at rxm (role MON: what comes back on miso).
;   A write of a register (opcode 010) is 2 bytes long, so after it tx waits 2 P1 and sel ends the transaction; all others last until the
;   FIFO is empty. A new transaction is seen by cs being up after the load. 48 MHz, P0 = 2: 62.5 ns a half.
; Device: engine 0 at rx (role MON), engine 1 at rep (role B, wdt): it answers from the second byte on if the opcode starts with 00
;   (RCR, RBM), with the host's bytes. Falling edge to miso out: 2 to 3 clocks at 60 MHz, in time for 8 MHz.
;   It lets go of miso at the last bit's rising edge (FIFO empty) or by the watchdog.
.lanes cs clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B off
tx:    cs=1@A clk=0@A mosi=0@A t=P0 ld.A
       cs=1@A rb soft obs=full t=1 jnf new          ; nobody holds cs: a new transaction
byte:  cs=0@A clk=0@A mosi=D@A t=P2
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
b5:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
b4:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=0@A t=P0 jnz c1,tx
       cs=1@A t=P1
       cs=1@A t=P1 jmp tx
new:   cs=0@A clk=0@A mosi=D@A t=P2 ldc c1,0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A t=P0
       mosi=1@A rb soft obs=full t=1 jf b5  ; bit 6 was 0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A t=P0
       mosi=0@A rb soft obs=full t=1 jf b4  ; bit 5 was 1
       ldc c1,2
       jmp b4

sel:   cs=1@A
       sync=cs:fall by=B nowdt
       cs=0@A sync=clk:rise obs=track by=B t=P1 jmp sel

rx:    cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt st.A jmp rx
rxm:   cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt
       cs=0@A mosi=D@A miso=D@B shift sync=clk:rise nowdt st.B jmp rxm

rep:   ld.B
off:   miso=1@A soft                                ; let go
high:  cs=1@A soft obs=full t=1 jf high
       sync=cs:fall nowdt ldc c0,6
       mosi=0@A soft sync=clk:rise nowdt jf high
       mosi=0@A soft sync=clk:rise nowdt jf high
op:    sync=clk:rise nowdt jnz c0,op
f7:    miso=D@B sync=clk:fall
       miso=D@B shift sync=clk:rise                 ; no more clocks: the watchdog leads to off, the byte is still whole
f6:    miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B shift sync=clk:fall
       miso=D@B sync=clk:fall                       ; bit 0
       miso=1@A soft ld.B sync=clk:rise jmp f7      ; taken: let go and load; an empty FIFO stops here
