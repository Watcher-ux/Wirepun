; AVR in-system programming. Lanes rh clk mosi miso; rh is RESET when the chip talks and a spare wire between the engines when it listens
; (RESET is then on a pad nobody looks at: a silence tells the session's end as well, and miso may go early).
; PROGRAMMER (role A): engine 0 at tx: RESET low, 20.5 ms (P1), then the FIFO's bytes in mode 0 (P0 = half a clock - 1). Engine 1 at sel: takes over
;   RESET with the first clock and lets it up P1 = 9.6 ms after the last one. Engine 2 at rxm: what comes back on miso.
; AVR (role B): engine 0 at rx (role MON) hands over every byte. The echo is a delay line of 8 bits, made of two machines with 16 states each
;   (the state = the last 4 bits, 2 rows a state): engine 1 at i1, mosi -> rh, engine 2 at i2, rh -> miso. Engine 3 at ans counts the instructions
;   of 32 clocks: if one reads (bit 5 or 4 of its first byte set and bit 2 clear: 20 28 30 50 58 A0) it blanks byte 3's echo (rh is an inverted
;   lane there, so that pulling it low makes 1s, and 1s on miso let the other engine's 0s win) and sends the host's byte instead.
;   After `wdt` clocks of silence all three let go and start afresh with the next clock. The host hands over what the reads will find, nothing else.
.lanes rh clk mosi miso
.bitorder msb
.errvec rx
.errvec.A tx
.errvec.B gone
tx:    rh=1@A clk=0@A mosi=0@A ldc c0,20
t0:    t=P0 jnz c0,t0                               ; keeps RESET's fall clear of the start command
nx:    rh=1@A clk=0@A mosi=0@A ld.A
       rh=1@A rb soft obs=full t=1 jf go            ; sel holds it: more of the same session
       rh=0@A t=P1
go:    rh=0@A mosi=D@A t=P2 ldc c0,8
bit:   clk=1@A mosi=D@A shift t=P0 jnz c0,low
       clk=0@A jmp nx
low:   clk=0@A mosi=D@A t=P0 jmp bit

sel:   rh=1@A
       sync=clk:rise by=B nowdt
       rh=0@A sync=clk:rise obs=track by=B t=P1 jmp sel

rxm:   miso=D@B shift sync=clk:rise nowdt ldc c0,7
rxn:   miso=D@B shift sync=clk:rise nowdt jnz c0,rxn
       st.B jmp rxm

rx:    ldc c0,8
rb1:   mosi=D@A shift sync=clk:rise nowdt jnz c0,rb1
       st.A jmp rx

gone:  rh=1@A miso=1@A soft                         ; let go. The three engines find their ways apart by the counter
       jnz c1,g2
ans:   ldc c1,1                                     ; engine 3
       sync=clk:rise nowdt jmp a6
ins:   sync=clk:rise                                ; bit 7
a6:    sync=clk:rise
       mosi=0@A soft sync=clk:rise jf a4            ; bit 5
       mosi=0@A soft sync=clk:rise jf a3            ; bit 4
       ldc c0,28
skip:  sync=clk:rise jnz c0,skip                    ; doesn't read
       jmp ins
a4:    sync=clk:rise
a3:    sync=clk:rise ldc c0,26
       mosi=0@A soft sync=clk:rise jf skip          ; bit 2
       ldc c0,14
a2:    sync=clk:rise jnz c0,a2
       rh=1@B sync=clk:fall ldc c0,4                ; clocks 20 to 27: 1s into the second machine
a1:    sync=clk:rise jnz c0,a1
       ld.B ldc c0,4
d1:    miso=D@B sync=clk:fall
       miso=D@B shift sync=clk:rise jnz c0,d1
       rh=1@A miso=D@B soft sync=clk:fall ldc c0,3  ; clock 27 is over: rh is the first machine's again
       miso=D@B shift sync=clk:rise
d2:    miso=D@B sync=clk:fall
       miso=D@B shift sync=clk:rise jnz c0,d2
       miso=1@A soft sync=clk:fall jmp ins
g2:    jnz c1,i2
i1:    ldc c1,2                                     ; engine 1
       mosi=0@A soft sync=clk:rise nowdt jf p1
       jmp p0
i2:    ldc c1,3                                     ; engine 2
       rh=0@A soft sync=clk:rise nowdt jf q1
       jmp q0
p0:    rh=0@B sync=clk:fall
       mosi=1@A soft sync=clk:rise jf p0
p1:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p3
p2:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p5
p4:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p9
p8:    rh=1@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p1
       jmp p0
p3:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p7
p6:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p13
p12:   rh=1@B sync=clk:fall
       mosi=1@A soft sync=clk:rise jf p8
p9:    rh=1@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p3
       jmp p2
p5:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p11
p10:   rh=1@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p5
       jmp p4
p7:    rh=0@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p15
p14:   rh=1@B sync=clk:fall
       mosi=1@A soft sync=clk:rise jf p12
p13:   rh=1@B sync=clk:fall
       mosi=1@A soft sync=clk:rise jf p10
p11:   rh=1@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p7
       jmp p6
p15:   rh=1@B sync=clk:fall
       mosi=0@A soft sync=clk:rise jf p15
       jmp p14
q0:    miso=0@B sync=clk:fall
       rh=1@A soft sync=clk:rise jf q0
q1:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q3
q2:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q5
q4:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q9
q8:    miso=1@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q1
       jmp q0
q3:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q7
q6:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q13
q12:   miso=1@B sync=clk:fall
       rh=1@A soft sync=clk:rise jf q8
q9:    miso=1@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q3
       jmp q2
q5:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q11
q10:   miso=1@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q5
       jmp q4
q7:    miso=0@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q15
q14:   miso=1@B sync=clk:fall
       rh=1@A soft sync=clk:rise jf q12
q13:   miso=1@B sync=clk:fall
       rh=1@A soft sync=clk:rise jf q10
q11:   miso=1@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q7
       jmp q6
q15:   miso=1@B sync=clk:fall
       rh=0@A soft sync=clk:rise jf q15
       jmp q14
