; SPI NOR flash. Rows of the general spi.pasm (folder adf435x) and of enc28j60.pasm, with two things of this chip added: the controller knows
; that a write enable (06, told from the other opcodes by its low bits 110) is a transaction of its own, the flash knows from the opcode when
; its answer starts. Lanes cs clk mosi miso.
; Host: engine 0 at tx, engine 1 at sel (cs: up P1 after the last clock), engine 2 at rxm (role MON: what comes back on miso).
;   After a 06 tx waits 2 P1, sel ends the transaction meanwhile; all others last until the FIFO is empty. A new transaction is seen by cs
;   being up after the load. 48 MHz, P0 = 2: 62.5 ns a half (a little more where a row branches).
; Flash: engine 0 at rx (role MON), engine 1 at rep (role B, wdt): with an answer loaded it waits 1 byte (bit 2 of the opcode set: 05 35 9F),
;   5 bytes (bit 7 clear, bit 3 set: 0B) or 4 (03 90 AB), then sends the host's bytes; before that and after them miso is let go.
;   Not looked at: a transaction that has no answer while one is loaded.
.lanes cs clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B off
tx:    cs=1@A clk=0@A mosi=0@A t=P0 ld.A
       cs=1@A rb soft obs=full t=1 jnf new          ; nobody holds cs: a new transaction
       cs=0@A clk=0@A mosi=D@A t=P2
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
b1:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
b0:    clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jmp tx
new:   cs=0@A clk=0@A mosi=D@A t=P2 ldc c0,5
n:     clk=1@A mosi=D@A shift t=P0                  ; bits 7 to 3
       clk=0@A mosi=D@A t=P0 jnz c0,n
       clk=1@A mosi=D@A shift t=P0                  ; bit 2
       clk=0@A t=P0
       mosi=1@A rb soft obs=full t=1 jf b1          ; it was 0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0                  ; bit 1
       clk=0@A t=P0
       mosi=1@A rb soft obs=full t=1 jf b0          ; it was 0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0                  ; bit 0
       clk=0@A t=P0
       mosi=0@A rb soft obs=full t=1 jf tx          ; it was 1
       cs=1@A mosi=0@A t=P1                         ; xxxxx110 = 06: this transaction ends here
       cs=1@A t=P1 jmp tx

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
       sync=cs:fall nowdt
       mosi=0@A soft sync=clk:rise nowdt jf hi      ; bit 7
       sync=clk:rise nowdt
       sync=clk:rise nowdt
       sync=clk:rise nowdt
       mosi=0@A soft sync=clk:rise nowdt jf fast    ; bit 3
b2:    mosi=0@A soft sync=clk:rise nowdt ldc c0,25  ; bit 2
       sync=clk:rise nowdt jnf op                   ; bit 1; bit 2 was 0: 3 more bytes first
       sync=clk:rise nowdt jmp f7                   ; 05 35 9F: the answer comes right after the opcode
hi:    sync=clk:rise nowdt
       sync=clk:rise nowdt
       sync=clk:rise nowdt
       sync=clk:rise nowdt jmp b2
fast:  sync=clk:rise nowdt ldc c0,34                ; 0B: 3 bytes of address and a dummy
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
