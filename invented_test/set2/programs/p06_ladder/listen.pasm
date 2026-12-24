; P06 Ladder, receiver. 60 MHz: 200 ns = 12 clocks.
.lanes d0 d1 str ack
.opendrain ack
.bitorder msb
; role B. P1=11 P2=68
.errvec.B idle
idle:  str=0@A sync=str:fall nowdt           ; the end of the start mark
       str=0@A sync=str:fall nowdt jmp c1
; STR is looked at 32 clocks after ACK goes up: 1 in a cell, 0 at the end. The row ends at the fall of STR
w1:    ack=1@B str=1@A soft sync=str:fall obs=track t=P2 jf idle
c1:    d1=D@A shift obs=full t=1
       d0=D@A shift obs=full t=1
       ack=0@B by=B t=P1
w2:    ack=1@B str=1@A soft sync=str:fall obs=track t=P2 jf idle
c2:    d1=D@A shift obs=full t=1
       d0=D@A shift obs=full t=1
       ack=0@B by=B t=P1
w3:    ack=1@B str=1@A soft sync=str:fall obs=track t=P2 jf idle
c3:    d1=D@A shift obs=full t=1
       d0=D@A shift obs=full t=1
       ack=0@B by=B t=P1
w4:    ack=1@B str=1@A soft sync=str:fall obs=track t=P2 jf idle
c4:    d1=D@A shift obs=full t=1
       d0=D@A shift st.A obs=full t=1
       ack=0@B by=B t=P1 jmp w1
