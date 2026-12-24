; CHRONO-KNOT-4, both ways. 60 MHz: 400 ns = 24 clocks.
; Talk: tx, clk, chal on pads 0-2, h (pad 3) private, rx on pad 4 with j (pad 5) private.
; Listen: tx, clk, chal, rx on pads 0-3, one engine.
.lanes tx clk chal h
.bitorder msb
; ---- talk, engine 0, role A: TX. P0=23 P1=11 P2=5
data:  tx=1@A h=1@A ld.A ldc c1,200 t=1
dr:    t=P1 jnz c1,dr
       tx=0@A t=P0                           ; held until the first bit
       t=P0
       t=P0
       t=P0 ldc c0,8
db:    tx=D@A t=P0
       tx=D@A shift t=P0 jnz c0,db
       t=P0
       tx=D@B h=0@A ld.A ldc c0,8 t=1        ; engine 1 holds the last bit by now; stays here when nothing is left
       h=1@A t=P0
       t=P1
       t=P2
       t=1 jmp db
; ---- talk, engine 1, role A: CLK, the end, and a look at CHAL. P0=23 P1=11 P2=5
clock: clk=0@A chal=1@B ldc c1,200 t=1
cr:    t=P1 jnz c1,cr
       clk=1@A t=P0
       clk=0@A t=P0
       chal=0@B t=P0
       chal=1@B t=P0 ldc c0,8
cb:    clk=1@A tx=D@B t=P0                   ; TX is engine 0's
       clk=0@A t=P0 jnz c0,cb
       tx=1@B soft t=P2 jf g0                ; hold the last bit through the gap, whatever it was
       tx=1@A t=P1 jmp g
g0:    tx=0@A t=P1
g:     t=P2
       chal=0@B t=P0 ldc c0,8
       t=P2
       chal=1@B t=P1
       h=1@B soft t=1 jnf cb
       clk=1@A tx=1@A t=P0
       clk=0@A t=P0
       chal=0@B t=P0
       chal=1@B t=P0 frame
       halt
; ---- talk, engine 3, role A: the parity that must come back on RX (lane 0 = rx, lane 1 = j). P0=23 P1=11 P2=47
; a wrong one counts an error, and the host drops the message
par:   clk=1@A ld.A ldc c1,200 t=1
pr:    t=P1 jnz c1,pr
       t=P2
       t=P2 ldc c0,8
ps:    clk=D@A shift t=P2 jnz c0,ps
       clk=D@A pareven t=1
       clk=1@A rb soft t=1 jf p0
       t=1
       tx=1@B t=1 jmp p1                     ; 12 clocks into the slot: RX must be 1
p0:    t=1
       tx=0@B t=1
p1:    t=P0
       t=P0
       t=1
       ld.A ldc c0,8 t=1
       t=1 jmp ps
.errvec.A stop
stop:  clk=0@A halt                          ; a wrong answer: stop
; ---- listen, role B (lanes: tx, clk, chal, h = rx). P0=23 P1=52 P2=18
.errvec.B idle
idle:  chal=1@B h=1@B by=B t=1
i1:    chal=1@B by=B t=1
i2:    clk=0@A soft obs=full t=1 jf i2
       tx=0@A h=1@B sync=clk:rise nowdt obs=half t=P0
       sync=clk:fall ldc c0,6
       by=B t=P2
       chal=0@B by=B t=P0
       chal=1@B by=B t=1
byte:  tx=D@A shift sync=clk:rise obs=half t=P0
       clk=0@A soft sync=clk:fall obs=half t=P1 jf more       ; 26 clocks after the fall: has the next clock come?
       tx=1@A chal=0@B by=B t=P0             ; no: the end
       chal=1@B by=B t=1 frame
       by=B t=1 jmp i1
more:  tx=D@A shift obs=half t=P0
bits:  tx=D@A shift sync=clk:rise obs=half t=P0 jnz c0,bits
       sync=clk:fall
       by=B t=1
       by=B t=1
       by=B t=1
       clk=D@A pareven soft obs=full t=1     ; CLK is 0 here, so flag = parity 1
       by=B t=1 jf r1
       h=0@B by=B t=P0 jmp r2
r1:    h=1@B by=B t=P0
r2:    chal=0@B st.A by=B t=P0
       chal=1@B ldc c0,6 by=B t=1
       by=B t=1 jmp byte
