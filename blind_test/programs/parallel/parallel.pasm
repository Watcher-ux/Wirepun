; Parallel sync bus, 8 data wires and a clock, 2.5 MHz, one byte a clock. 60 MHz, 24 clocks a cell. One file, both ways.
; An engine sees four pads, and the three groups of pads never see each other. Nine wires need all three groups, so the two directions both pay for
; the missing common knowledge with a few bits more than the message has:
;
; Sending: engine 0 has d0-d3, engine 1 d4-d7 (row da), engine 2 the clock on an output-only pad (row ck). The host packs low and high half bytes
; two to a byte. When an engine has no more bytes its lines are 0: that is the closing 00. The clock's engine can't see that, so it gets one byte
; of its own, the number of bytes - 1, and makes that many clocks + 1. With an odd number of bytes this is one byte more than the message has.
; Both parts are in step from the start: the count takes 84 clocks to decode whatever it is. One message per start.
; A cell: clk 0 for 15 clocks, in which the lines go to 0 or stay and then change one after the other, clk 1 for 9 clocks.
;
; Receiving: engine 0 (row a) sees clk and d0 and takes them at every rising edge. Engine 1 (row b: d1-d4) and engine 3 (row e: d5-d7) have no
; clock: they wait until one of their wires leaves 0 and take 8 samples 400 ns apart from there (so 2.5 MHz only). They can't know how many
; bytes with zeros came before that. So they and engine 0 also say WHEN their first event was, modulo 192 clocks (8 cells), and the host works out
; the number of cells. Engines 1 and 3 look three times in a loop of 24 clocks: the pass (modulo 8, one bit set in a byte) and the look (as many
; ones). Engine 0 waits for the edge and can't count meanwhile; engine 2 (row w) runs a time code on two helper wires for it. That makes 4 to 15
; bytes, more than the message has. No byte from 1 or 3 = their wires were 0 all the time. One message per start.
.lanes p q r s
.bitorder lsb
; sending, data
da:   p=0@A q=0@A r=0@A s=0@A
      t=P2                                   ; 81 clocks
dl:   p=0@A q=0@A r=0@A s=0@A ld.A
      p=D@A shift
      q=D@A shift
      r=D@A shift
      s=D@A shift
      t=P1
      t=1
      p=D@A shift
      q=D@A shift
      r=D@A shift
      s=D@A shift
      t=P1 jmp dl
; sending, clock (p) and a helper (q)
ck:   p=0@A ld.A
      ldc c0,9
      q=D@A shift
      q=1@A rb soft jnf o0                    ; bit of the count: a 0 takes its weight off, a 1 only the same time
      jnz c0,z01
z01:  jmp n0
o0:   jf o01
o01:  t=1
n0:   q=D@A shift
      q=1@A rb soft jnf o1
      jnz c0,z11
z11:  jnz c0,z12
z12:  jmp n1
o1:   jf o11
o11:  jf o12
o12:  t=1
n1:   q=D@A shift
      q=1@A rb soft jnf o2
      jnz c0,z21
z21:  jnz c0,z22
z22:  jnz c0,z23
z23:  jnz c0,z24
z24:  jmp n2
o2:   jf o21
o21:  jf o22
o22:  jf o23
o23:  jf o24
o24:  t=1
n2:   p=0@A t=P0
      p=1@A t=P1 jnz c0,n2
      p=0@A halt
; receiving, clk d0 and the time code on r s: at the first edge the bit and three symbols of the code, then d0 and clk at every edge; an edge that
; doesn't come is taken with clk = 0
a:    q=D@A p=D@B shift sync=p:rise nowdt
      r=D@A s=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      r=D@A s=D@B shift obs=full st.A
      st.B
      q=D@A p=D@B shift sync=p:rise nowdt
      ldc c0,7
a2:   sync=p:rise obs=track t=P0
      q=D@A p=D@B shift obs=full jnz c0,a2
      st.A
      st.B frame halt
; the time code: 64 symbols of 3 clocks, any three in a row occur once
w:    r=0@A s=0@A
      r=0@A s=0@A
      r=0@A s=0@A
      r=0@A s=1@A
      r=0@A s=0@A
      r=0@A s=0@A
      r=1@A s=0@A
      r=0@A s=0@A
      r=0@A s=0@A
      r=1@A s=1@A
      r=0@A s=0@A
      r=0@A s=1@A
      r=0@A s=1@A
      r=0@A s=0@A
      r=0@A s=1@A
      r=1@A s=0@A
      r=0@A s=0@A
      r=0@A s=1@A
      r=1@A s=1@A
      r=0@A s=0@A
      r=1@A s=0@A
      r=0@A s=1@A
      r=0@A s=0@A
      r=1@A s=0@A
      r=1@A s=0@A
      r=0@A s=0@A
      r=1@A s=0@A
      r=1@A s=1@A
      r=0@A s=0@A
      r=1@A s=1@A
      r=0@A s=1@A
      r=0@A s=0@A
      r=1@A s=1@A
      r=1@A s=0@A
      r=0@A s=0@A
      r=1@A s=1@A
      r=1@A s=1@A
      r=0@A s=1@A
      r=0@A s=1@A
      r=0@A s=1@A
      r=1@A s=0@A
      r=0@A s=1@A
      r=0@A s=1@A
      r=1@A s=1@A
      r=0@A s=1@A
      r=1@A s=0@A
      r=1@A s=0@A
      r=0@A s=1@A
      r=1@A s=0@A
      r=1@A s=1@A
      r=0@A s=1@A
      r=1@A s=1@A
      r=1@A s=0@A
      r=0@A s=1@A
      r=1@A s=1@A
      r=1@A s=1@A
      r=1@A s=0@A
      r=1@A s=0@A
      r=1@A s=0@A
      r=1@A s=1@A
      r=1@A s=0@A
      r=1@A s=1@A
      r=1@A s=1@A
      r=1@A s=1@A jmp w
; d1 d2 d3 d4; the first is inverted here: it rests 1
b:    t=P2 obs=full                          ; 123 clocks: the wires settle
      ldc c0,100
bl:   p=1@A q=0@A r=0@A s=0@A soft obs=full jf b0
      p=1@A q=0@A r=0@A s=0@A soft obs=full jf b1
      p=1@A q=0@A r=0@A s=0@A soft obs=full jf b2
      jnz c0,bl
      jmp b
b0:   p=D@A q=D@B shift obs=full ldc c1,1
      r=D@A s=D@B shift obs=full
      t=P1 obs=full jmp bk                    ; seen late, perhaps: a bit earlier from here on
b1:   t=1 obs=full
      p=D@A q=D@B shift obs=full ldc c1,2
      r=D@A s=D@B shift obs=full jmp bj
b2:   t=1 obs=full
      p=D@A q=D@B shift obs=full ldc c1,3
      r=D@A s=D@B shift obs=full jmp bj
bj:   t=P0 obs=full
bk:   p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full st.A
      st.B
      t=P1 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A s=D@B shift obs=full st.A
      st.B
      t=P2 obs=full jmp cv
; d5 d6 d7; the first is inverted here: it rests 1
e:    t=P2 obs=full                          ; 123 clocks: the wires settle
      ldc c0,100
el:   p=1@A q=0@A r=0@A soft obs=full jf e0
      p=1@A q=0@A r=0@A soft obs=full jf e1
      p=1@A q=0@A r=0@A soft obs=full jf e2
      jnz c0,el
      jmp e
e0:   p=D@A q=D@B shift obs=full ldc c1,1
      r=D@A shift obs=full
      t=P1 obs=full jmp ek                    ; seen late, perhaps: a bit earlier from here on
e1:   t=1 obs=full
      p=D@A q=D@B shift obs=full ldc c1,2
      r=D@A shift obs=full jmp ej
e2:   t=1 obs=full
      p=D@A q=D@B shift obs=full ldc c1,3
      r=D@A shift obs=full jmp ej
ej:   t=P0 obs=full
ek:   p=D@A q=D@B shift obs=full
      r=D@A shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full st.A
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full
      t=P0 obs=full
      p=D@A q=D@B shift obs=full
      r=D@A shift obs=full st.A
      st.B
      t=P2 obs=full jmp cv
; the counters as bytes: c0 modulo 8 = where the only 1 is, c1 = number of ones after a 0. p rests 1, q rests 0
cv:   q=D@B shift obs=full
cv1:  p=D@B shift obs=full jnz c1,cv1
v0:   p=D@A shift obs=full jnz c0,v1
      jmp vo
v1:   q=D@A shift obs=full jnz c0,v2
      jmp vo
v2:   q=D@A shift obs=full jnz c0,v3
      jmp vo
v3:   q=D@A shift obs=full jnz c0,v4
      jmp vo
v4:   q=D@A shift obs=full jnz c0,v5
      jmp vo
v5:   q=D@A shift obs=full jnz c0,v6
      jmp vo
v6:   q=D@A shift obs=full jnz c0,v7
      jmp vo
v7:   q=D@A shift obs=full jnz c0,v0
      jmp vo
vo:   st.A
      st.B frame halt
