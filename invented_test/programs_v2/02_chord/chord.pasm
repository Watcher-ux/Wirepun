; CHORD-2, both ways. 60 MHz: 400 ns = 24 clocks, 500 ns = 30. Pad h is private.
.lanes data ack h
.opendrain ack
.bitorder msb
; ---- talk, engine 0, role A: the data. P0=18 P1=17
tx:    data=0@A h=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       data=1@A t=1
       ack=0@B sync=ack:fall by=B
       ack=1@B sync=ack:rise by=B
       ldc c0,7 t=P0                         ; hold: 24 clocks from ACK's rise to the next bit
bit:   data=D@A shift t=1
       ack=0@B sync=ack:fall by=B
       ack=1@B sync=ack:rise by=B
       t=P0 jnz c0,bit
       data=D@A t=1
       ack=0@B sync=ack:fall by=B
       h=0@A ld.A ldc c0,7 t=1               ; stays here when nothing is left
       h=1@A t=1
pol:   ack=1@B soft t=1 jf pol
       t=P2 jmp bit
; ---- talk, engine 1, role A: the end. P0=12 P1=17
fin:   h=1@B ldc c1,200 t=1
finr:  t=P1 jnz c1,finr
fl:    ack=1@B sync=ack:rise by=B nowdt
       t=P0
       h=1@B soft t=1 jnf fl
       data=0@A t=1
       ack=0@B sync=ack:fall by=B
       ack=1@B sync=ack:rise by=B
       t=P1 frame
       halt
.errvec.A stop
stop:  data=0@A halt                          ; no answer: stop
; ---- listen, role B, P0=17 P1=11 P2=23
.errvec.B len
len:   h=1@B ld.B by=B t=1                   ; the host's one byte: bytes to expect - 2, sorted out by a tree
       h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0
n1:    h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n10
n11:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n110
n111:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1110
n1111: ldc c1,17 by=B t=1
       by=B t=1 jmp n4
n1110: ldc c1,16 by=B t=1
       by=B t=1 jmp n4
n110:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1100
n1101: ldc c1,15 by=B t=1
       by=B t=1 jmp n4
n1100: ldc c1,14 by=B t=1
       by=B t=1 jmp n4
n10:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n100
n101:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1010
n1011: ldc c1,13 by=B t=1
       by=B t=1 jmp n4
n1010: ldc c1,12 by=B t=1
       by=B t=1 jmp n4
n100:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1000
n1001: ldc c1,11 by=B t=1
       by=B t=1 jmp n4
n1000: ldc c1,10 by=B t=1
       by=B t=1 jmp n4
n0:    h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n00
n01:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n010
n011:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0110
n0111: ldc c1,9 by=B t=1
       by=B t=1 jmp n4
n0110: ldc c1,8 by=B t=1
       by=B t=1 jmp n4
n010:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0100
n0101: ldc c1,7 by=B t=1
       by=B t=1 jmp n4
n0100: ldc c1,6 by=B t=1
       by=B t=1 jmp n4
n00:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n000
n001:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0010
n0011: ldc c1,5 by=B t=1
       by=B t=1 jmp n4
n0010: ldc c1,4 by=B t=1
       by=B t=1 jmp n4
n000:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0000
n0001: ldc c1,3 by=B t=1
       by=B t=1 jmp n4
n0000: ldc c1,2 by=B t=1
       by=B t=1 jmp n4
n4:    ack=1@B data=0@A soft obs=full t=1 jf n4
       data=1@A sync=data:rise nowdt obs=half t=P2 ldc c0,8
       by=B t=P1                             ; ACK falls 24 clocks after the start
       ack=0@B by=B t=P2
       by=B t=1 jf a1
a1:    ack=1@B by=B t=1 jmp h1                ; DATA is 1 since the start
; the bit: ACK low 18 + 6 + 6 clocks, DATA looked at 9 clocks in
d:     ack=0@B data=D@A shift obs=full t=P0
       by=B t=1 jnz c0,mid
       data=1@A soft obs=full t=1 st.A jf e0
       ack=1@B ldc c0,8 by=B t=1             ; a byte is done, last bit 1
       by=B t=1
       by=B t=1 jnz c1,h1_2
       by=B t=P1 jmp eof
e0:    ack=1@B ldc c0,8 by=B t=1             ; the same, last bit 0
       by=B t=1
       by=B t=1 jnz c1,h0_2
       by=B t=P1 jmp eof
mid:   data=1@A soft obs=full t=1 jf h0
h1:    ack=1@B data=1@A soft obs=full t=1 jf ch
h1_1:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_2:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_3:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_4:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_5:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_6:  ack=1@B data=1@A soft obs=full t=1 jf ch
h1_7:  ack=1@B data=1@A soft obs=full t=1 jnf d
       by=B t=P1 jmp d
h0:    ack=1@B data=0@A soft obs=full t=1 jf ch
h0_1:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_2:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_3:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_4:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_5:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_6:  ack=1@B data=0@A soft obs=full t=1 jf ch
h0_7:  ack=1@B data=0@A soft obs=full t=1 jnf d
       by=B t=P1 jmp d
ch:    by=B t=P1 jmp d
eof:   sync=data:any obs=track t=P2          ; the end, known from the count
       ack=0@B data=0@A obs=full t=P2
       by=B t=1 jf a2
a2:    ack=1@B by=B t=P2 frame
       by=B t=1 jmp len
