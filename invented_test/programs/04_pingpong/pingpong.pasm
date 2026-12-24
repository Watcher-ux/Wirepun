; PINGPONG-1, both ways. 60 MHz: 400 ns = 24 clocks. Pad h is private.
.lanes bus h
.bitorder msb
; ---- talk, engine 0, role A: the nibbles. P0=23 P1=17 P2=11
tx:    bus=1@A h=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       bus=0@A t=P0
       bus=1@B ldc c0,4 t=P0                 ; let go; it must read 1
hi:    bus=D@A shift t=P0 jnz c0,hi
       bus=1@B h=D@A pareven t=P1            ; let go; h = the nibble's parity
       h=1@A rb soft t=1 jf h0
       bus=1@B t=P0 jmp h2                   ; odd: the echo must be 1
h0:    bus=0@B t=P0                          ; even: 0
h2:    bus=1@B ldc c0,4 t=P0
lo:    bus=D@A shift t=P0 jnz c0,lo
       bus=1@B h=D@A pareven t=P1
       h=1@A rb soft t=1 jf l0
       bus=1@B t=P0 jmp l2
l0:    bus=0@B t=P0
l2:    bus=D@B h=1@A t=P2
       h=0@A ld.A ldc c0,4 t=1               ; stays here, bus let go, when nothing is left
       h=1@A t=1
       bus=1@B t=1
       t=1 jmp hi
err:   bus=1@A halt                          ; a wrong echo: stop
.errvec.A err
; ---- talk, engine 1, role A: the end. P0=329 P1=17 P2=47
fin:   h=1@B ldc c1,200 t=1
finr:  t=P1 jnz c1,finr
       t=P2
fl:    t=P0
       h=1@B soft t=1 jnf fl
       bus=0@A t=P2
       bus=1@A t=P2
       frame t=P1
       halt
; ---- listen, role B, P0=23 P1=26 P2=14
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
n4:    bus=0@A sync=bus:fall nowdt obs=half t=P0
       bus=1@A sync=bus:rise obs=edge
       bus=1@A sync=bus:fall obs=track t=P0 ldc c0,4
rh:    bus=D@A shift sync=bus:any obs=track t=P0 jnz c0,rh
       bus=D@A pareven soft sync=bus:rise obs=track t=P2      ; bus is 1 here, so flag = parity 0
       by=B t=1 jf rh0
       bus=1@B by=B t=P0 ldc c0,4
       bus=1@A sync=bus:fall obs=track t=P1 jmp rl
rh0:   bus=0@B by=B t=P0 ldc c0,4
       bus=1@A sync=bus:fall obs=track t=P1 jmp rl
rl:    bus=D@A shift sync=bus:any obs=track t=P0 jnz c0,rl
       bus=D@A pareven soft sync=bus:rise obs=track t=P2      ; bus is 1 here, so flag = parity 0
       by=B t=1 jf rl0
       bus=1@B by=B t=P0 ldc c0,4
       bus=1@A sync=bus:fall obs=track t=P1 st.A jnz c1,rh
       obs=full t=1 jmp re
rl0:   bus=0@B by=B t=P0 ldc c0,4
       bus=1@A sync=bus:fall obs=track t=P1 st.A jnz c1,rh
re:    bus=0@A sync=bus:fall obs=track t=P1  ; the end, known from the count
       bus=0@A obs=full t=P0
       bus=1@A obs=full t=P0 frame
       obs=full t=1 jmp len
