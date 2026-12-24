; ECHO-CRC-1, both ways. 60 MHz: 400 ns = 24 clocks. Pads h, v are private.
.lanes w h v
.bitorder lsb
; ---- talk, engine 0, role A: hands the bits to engine 1 on h; v = 0: no byte left. P0=23 P1=11 P2=20
feed:  h=1@A v=1@A ld.A ldc c1,200 t=1
fr:    t=P1 jnz c1,fr
       t=P0 ldc c0,7
fb:    h=D@A t=P0
       h=D@A shift t=P0 jnz c0,fb
       h=D@A t=P0
       v=0@A ld.A ldc c0,7 t=1               ; stays here when nothing is left
       v=1@A t=P2 jmp fb
; ---- talk, engine 1, role A: the wire. P0=23 P1=11 P2=5
.errvec.A bad
send:  w=1@A ldc c1,200 t=1
sr:    t=P1 jnz c1,sr
       w=0@A t=P0                            ; start
e1:    w=D@B t=P2                            ; let go
       w=1@B t=P1                            ; the echo of a 0 must be 1, looked at in mid slot
       h=1@B soft t=P2 jf zero               ; the next bit
one:   w=1@A t=P1
       t=P2
       v=1@B soft t=P2 jf lone               ; was it the last one?
       w=D@B t=P2
       w=0@B t=P1                            ; the echo of a 1 must be 0
       h=1@B soft t=P2 jnf one
zero:  w=0@A t=P1
       t=P2
       v=1@B soft t=P2 jnf e1
       w=D@B t=P2
       w=1@B t=P1
       t=P2 jmp eof
lone:  w=D@B t=P2
       w=0@B t=P1
       t=P2
eof:   w=0@A t=P0
       w=D@B t=P2
       w=0@B t=P1
       t=P2
       w=1@A t=P0 frame
       halt
bad:   w=1@A halt                            ; a wrong echo: stop
; ---- listen, role B, P0=17 P1=6 P2=12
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
n1110: ldc c1,9 by=B t=1
       by=B t=1 jmp n4
n110:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1100
n1101: ldc c1,13 by=B t=1
       by=B t=1 jmp n4
n1100: ldc c1,5 by=B t=1
       by=B t=1 jmp n4
n10:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n100
n101:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1010
n1011: ldc c1,15 by=B t=1
       by=B t=1 jmp n4
n1010: ldc c1,7 by=B t=1
       by=B t=1 jmp n4
n100:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n1000
n1001: ldc c1,11 by=B t=1
       by=B t=1 jmp n4
n1000: ldc c1,3 by=B t=1
       by=B t=1 jmp n4
n0:    h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n00
n01:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n010
n011:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0110
n0111: ldc c1,16 by=B t=1
       by=B t=1 jmp n4
n0110: ldc c1,8 by=B t=1
       by=B t=1 jmp n4
n010:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0100
n0101: ldc c1,12 by=B t=1
       by=B t=1 jmp n4
n0100: ldc c1,4 by=B t=1
       by=B t=1 jmp n4
n00:   h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n000
n001:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0010
n0011: ldc c1,14 by=B t=1
       by=B t=1 jmp n4
n0010: ldc c1,6 by=B t=1
       by=B t=1 jmp n4
n000:  h=D@B shift by=B t=1
       h=1@B rb soft by=B t=1 jf n0000
n0001: ldc c1,10 by=B t=1
       by=B t=1 jmp n4
n0000: ldc c1,2 by=B t=1
       by=B t=1 jmp n4
n4:    w=0@A sync=w:fall nowdt obs=half t=P0 ldc c0,8
sp:    w=0@A h=0@B soft obs=full t=1 jnf sp  ; until the sender lets go
       w=1@B by=B t=1 jf s1
s1:    by=B t=P2
slot:  w=1@A h=0@B soft sync=w:fall obs=track t=P0 jf z    ; the sender's slot, looked at 9 clocks in
       h=1@B by=B t=1
o3:    by=B t=1
       w=0@B h=D@A shift obs=full t=1 jnz c0,o1            ; echo of a 1; the bit is stored from h
       st.A obs=full t=1 jnz c1,o2
       by=B t=1
       by=B t=1
       by=B t=1
       by=B t=1 jmp eof2
o2:    ldc c0,8 by=B t=1
       by=B t=1
       by=B t=1
       by=B t=1 jmp slot
o1:    by=B t=P0 jmp slot
z:     w=0@A soft obs=full t=1 jnf z         ; until the sender lets go
       w=1@B h=D@A shift obs=full t=1 jnz c0,s1            ; echo of a 0
       st.A obs=full t=1 jnz c1,z2
       by=B t=P1 jmp eof2
z2:    ldc c0,8 by=B t=P1
       w=1@A h=0@B soft sync=w:fall obs=track t=P0 jf z
       h=1@B by=B t=1 jmp o3
eof2:  w=0@A sync=w:fall obs=track t=P0      ; the end, known from the count
       w=0@B by=B t=P0                       ; 0 already before the sender lets go
       by=B t=P1
       by=B t=1
       w=D@A obs=full t=1 frame              ; let go
       obs=full t=1 jmp len
