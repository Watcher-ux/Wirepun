; General SPI program, high bit first, any number of bytes, chip select framing, both data directions.
; Lanes cs clk mosi miso on one group of 4 pads; every engine but the group's own needs pin_mode 1 (or 2). Rows by entry:
; CONTROLLER (role A), two engines started together:
;   tx  = 0  sends the FIFO's bytes, data changes while clk is low, taken at the rise (CPHA 0). An empty FIFO stops it with clk low.
;   tx1 = 17 the same for CPHA 1 (data changes at the rise, taken at the fall).
;   sel = 35 pulls cs low with the first byte and lets it up P1 after the last rise of clk: the end of the frame without knowing its length.
;   latch = 38 instead of sel for a load pin that rests 0: after the same silence one pulse of P2 on cs.
;   P0 = half a clock - 1 (2 or more), P2 (tx) = the low time before a byte's first rise - 1; P1 / 2 (sel, latch) longer than the longest
;   time between two rises (at a byte's end 2 P0 + P2 + 3 clocks), and longer than the host ever keeps the FIFO empty inside a frame.
;   rxm = 50 (role MON, a third engine) takes in what comes back on miso.
; DEVICE: rx = 42 (role MON) hands over every byte on mosi; a clock while cs is high counts an error and starts a new byte.
;   dev = 58 (role B, own engine) answers on miso from the first bit of a frame on, with the host's bytes (fill bytes first if the answer
;   starts later). It lets go when no clock has come for `wdt` clocks: longer than any pause inside a frame, shorter than from the last
;   clock to the next frame's cs fall. A byte that was loaded but not wanted waits for the next frame. (Its err_count counts these ends.)
; CPOL 1: inv bit 1 (clk) on every controller engine. rx, rxm and dev: inv bit 1 = 1 when data is taken at the falling edge (modes 1 and 2),
;   0 when at the rising edge (modes 0 and 3). dev works in all four modes (bit 7 is out from cs's fall on). Low bit first: .bitorder lsb.
;   cs active high: inv bit 0. In mode 1 start rx, rxm at 73, 74: they look away for P0 + 1 clocks while clk falls from its pull-up
;   to rest, which otherwise counts as an error.
.lanes cs clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B off
tx:    cs=1@A clk=0@A mosi=0@A t=P0 ld.A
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
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0
       clk=0@A mosi=D@A t=P0
       clk=1@A mosi=D@A shift t=P0 jmp tx

tx1:   cs=1@A clk=0@A t=P0 ld.A
       cs=0@A clk=0@A t=P2
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0
       clk=1@A mosi=D@A t=P0
       clk=0@A mosi=D@A shift t=P0 jmp tx1

sel:   cs=1@A
       sync=cs:fall by=B nowdt
       cs=0@A sync=clk:rise obs=track by=B t=P1 jmp sel

latch: cs=0@A
       cs=0@A sync=clk:rise by=B nowdt
       cs=0@A sync=clk:rise obs=track by=B t=P1
       cs=1@A t=P2 frame jmp latch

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

dev:   ld.B
off:   miso=1@A soft                                ; let go
high:  cs=1@A soft obs=full t=1 jf high
       miso=D@B sync=cs:fall nowdt
       miso=D@B shift sync=clk:rise nowdt jmp f6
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

rx1:   obs=full t=P0 jmp rx                         ; 73: rx, but deaf for P0 + 1 clocks first
rxm1:  obs=full t=P0 jmp rxm                        ; 74

tx0:   cs=1@A clk=0@A mosi=0@A t=P1 jmp tx          ; 75: tx, first at rest for P1 + 1 clocks (the only change against adf435x/spi.pasm): the
                                                    ; radio answers cs's fall at once, so that must not come right at the start
