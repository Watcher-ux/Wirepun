; MRF24J40 on SPI (mode 0). Built from the general spi.pasm (folder adf435x) and max7219.pasm; new: both sides know the length of a transaction from its
; first bit (0 = short address, 2 bytes; 1 = long address, 3 bytes), so several in a row get their own cs without a word from the host.
; Host: engine 0 at tx (role A), engine 1 at rxm (role MON: what comes back on miso). 60 MHz, P0 = 3: clk low 67 ns, high 100 ns.
;   P1 = cs high between two transactions - 1, P2 = rest after the start - 1. It stands with cs high when there is no byte left.
; Radio: engine 0 at rx (role MON) hands over every byte, engine 1 at rep (role B) answers a read after 8 or 16 clocks, one byte of the host's
;   for each transaction, and lets go of miso after it. Writes: the host has no answer, rep stands at ld.B.
.lanes cs clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B off
       cs=1@A clk=0@A mosi=0@A t=P2
tx:    cs=1@A clk=0@A mosi=0@A t=P1 ldc c1,3
       ld.A t=1                                     ; waits here for the next transaction
       cs=0@A mosi=D@A t=P0 ldc c0,8
       mosi=1@A rb soft obs=full t=1 jnf lo         ; still sees bit 7: 1 = long
       mosi=D@A t=P0 ldc c1,2
lo:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jnz c0,lo
       clk=0@A t=P0 jnz c1,nb
       jmp tx t=1
nb:    t=1 ldc c0,8
       ld.A t=1 jmp lo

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

rep:   ld.B t=1
off:   miso=1@A soft                                ; let go
high:  cs=1@A soft obs=full t=1 jf high
       sync=cs:fall nowdt ldc c0,7
       mosi=0@A soft sync=clk:rise nowdt jnf op     ; bit 7
       sync=clk:rise nowdt ldc c0,14
op:    sync=clk:rise nowdt jnz c0,op                ; to the end of the address
       miso=D@B sync=clk:fall nowdt
       miso=D@B shift sync=clk:rise nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B shift sync=clk:fall nowdt
       miso=D@B sync=clk:fall nowdt                 ; bit 0
       miso=1@A soft ld.B sync=clk:rise nowdt jmp high    ; taken: let go and load the next one; an empty FIFO stops here
