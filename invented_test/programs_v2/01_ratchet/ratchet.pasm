; RATCHET-1, both ways. 60 MHz: 200 ns = 12 clocks. Pad h is private (the bit that is looked at).
.lanes line h
.bitorder lsb
; ---- talk, role A, P0=11 P1=23 P2=59
talk:  line=1@A h=1@A ld.A ldc c1,200 t=1
rest:  t=P1 jnz c1,rest                      ; room for the host to add byte 17
       line=0@A t=P0                         ; start mark
       line=1@A t=P2                         ; start gap 60+24+24 = 108 clocks
       t=P1
       t=P1 ldc c0,8
       line=0@A t=P0                         ; mark of the first bit
       line=1@A t=1 jmp look
byte:  line=0@A t=P0                         ; mark: next bit, or the stop mark
byte2: line=1@A ld.A ldc c0,8 t=1            ; nothing left: stays here, line 1 = the end
look:  h=D@A shift t=1
       h=1@A rb soft t=1 jf zero             ; flag = the bit was 0
       line=1@A t=P2 jnz c0,mark             ; 1: 12 + 60 clocks high
       line=0@A t=P0 jmp byte2
mark:  line=0@A t=P0
       line=1@A t=1 jmp look
zero:  line=1@A t=P1 jnz c0,mark             ; 0: 12 + 24 clocks high
       line=0@A t=P0 jmp byte2
; ---- listen, role B, P0=78 P1=40 P2=104. One block a bit, so a 0 has time to be stored before the next mark ends.
.errvec.B idle
idle:  line=0@A sync=line:fall nowdt obs=edge
       line=1@A sync=line:rise obs=half t=P1
       sync=line:fall obs=track t=P2         ; ends at the fall that ends the start gap, or in silence
       line=0@A soft obs=full t=1 jf idle    ; no start gap: look for the next one
b0:    line=1@A soft sync=line:rise obs=half t=P0 jf z0    ; 39 clocks after the rise: a 0 is low by now
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1         ; the fall that ends a 1, or none: end of message
       line=1@A soft obs=full t=1 jf b1
       frame obs=full t=1 jmp idle
z0:    line=D@A shift obs=full t=1
b1:    line=1@A soft sync=line:rise obs=half t=P0 jf z1
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b2         ; still high: an error inside a byte
z1:    line=D@A shift obs=full t=1 jmp b2
b2:    line=1@A soft sync=line:rise obs=half t=P0 jf z2
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b3         ; still high: an error inside a byte
z2:    line=D@A shift obs=full t=1 jmp b3
b3:    line=1@A soft sync=line:rise obs=half t=P0 jf z3
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b4         ; still high: an error inside a byte
z3:    line=D@A shift obs=full t=1 jmp b4
b4:    line=1@A soft sync=line:rise obs=half t=P0 jf z4
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b5         ; still high: an error inside a byte
z4:    line=D@A shift obs=full t=1 jmp b5
b5:    line=1@A soft sync=line:rise obs=half t=P0 jf z5
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b6         ; still high: an error inside a byte
z5:    line=D@A shift obs=full t=1 jmp b6
b6:    line=1@A soft sync=line:rise obs=half t=P0 jf z6
       line=D@A shift obs=full t=1
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b7         ; still high: an error inside a byte
z6:    line=D@A shift obs=full t=1 jmp b7
b7:    line=1@A soft sync=line:rise obs=half t=P0 jf z7
       line=D@A shift obs=full t=1 st.A
       sync=line:fall obs=track t=P1
       line=0@A obs=full t=1 jmp b0         ; still high: an error inside a byte
z7:    line=D@A shift obs=full t=1 st.A jmp b0
