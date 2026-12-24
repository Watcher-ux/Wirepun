; P04 Twin-Rail, receiver. 60 MHz: 400 ns = 24 clocks. Pads h, k are private.
.lanes a b h k
.bitorder lsb
; ---- engine 0, role MON. A and B are NRZI lanes: D = 1 when the wire did not change since the last look. From an even state (00, 11) "B did not change"
; means A did, one state back, a 1. From an odd state it is A. Even and odd states take turns, and a byte starts from 11 or 00. P0=8 P1=12
.errvec c1
prime: a=1@A b=1@A soft obs=full t=P1        ; the start: both high
c1:    b=D@A a=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c2:    a=D@A b=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c3:    b=D@A a=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c4:    a=D@A b=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c5:    b=D@A a=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c6:    a=D@A b=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c7:    b=D@A a=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 jf prime
c8:    a=D@A b=D@B k=1@A soft shift sync=h:fall nowdt obs=half t=P0 st.A jf prime
       obs=edge t=1 jmp c1
; ---- engines 1 and 2, role B: a short low on h whenever A (or B) changes. P2=5
ea:    sync=a:any nowdt
       h=0@B by=B t=P2
       h=1@B by=B t=1 jmp ea
eb:    sync=b:any nowdt
       h=0@B by=B t=P2
       h=1@B by=B t=1 jmp eb
; ---- engine 3, role B: k = 1 from the start mark until h has been quiet for 26 clocks. P0=30 P2=52
fr:    k=0@B by=B t=1
       sync=h:fall nowdt obs=half t=P0
       k=1@B by=B t=1
       sync=h:any obs=track t=P2
       k=0@B by=B t=1 frame jmp fr
