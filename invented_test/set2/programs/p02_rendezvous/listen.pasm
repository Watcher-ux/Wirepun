; P02 Rendezvous, receiver. 60 MHz: 200 ns = 12 clocks. Pad h is private.
.lanes r h
.bitorder lsb
; ---- listen, engine 0, role B: the bits. The level of R 17 clocks after each fall; R is inverted, so low = 1. P0=34
; h = 0 at that moment: this fall is a start mark
.errvec.B b2
b2:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b3:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b4:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b5:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b6:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b7:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1
b8:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 st.A jf b1
b1:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jnf b2
       obs=edge t=1 jmp b1
; ---- listen, engine 1, role B: start and end. h = 1 from the start mark to the end pulse. P2 = twice the longest level of a bit
.errvec.B off
off:   h=0@B by=B t=1
       sync=r:fall nowdt obs=half t=P0
       h=1@B by=B t=1
       r=1@A sync=r:rise nowdt
       sync=r:any obs=track t=P2             ; ends only after a long level
       h=0@B by=B t=1 frame jmp off
