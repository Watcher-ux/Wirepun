; TALLY-BUS-3, both ways. 60 MHz: 300 ns = 18 clocks, 500 ns = 30. Pad h is private.
.lanes pulse dir ack h
.opendrain ack
.bitorder msb
; ---- talk, engine 0, role A: hands a nibble's bits to engine 1 on h, 6 clocks each, after each ACK fall. P1=11 P2=5
feed:   h=1@A ld.A ldc c1,200 t=1
fr:     t=P1 jnz c1,fr
fhi:    ack=0@B sync=ack:fall by=B nowdt
        h=D@A shift t=P2
        h=D@A shift t=P2
        h=D@A shift t=P2
        h=D@A shift t=P2
        ack=0@B sync=ack:fall by=B nowdt
        h=D@A shift t=P2
        h=D@A shift t=P2
        h=D@A shift t=P2
        h=D@A shift t=P2
        h=0@A ld.A t=1                       ; stays here when nothing is left
        h=1@A t=1 jmp fhi
; ---- talk, engine 1, role A: pulses. P0=17 P1=11 P2=5
.errvec.A off
drv:    pulse=0@A dir=0@A ldc c1,200 t=1
dr:     t=P1 jnz c1,dr
        dir=1@A pulse=1@A t=P0
        pulse=0@A t=P1
whi:    ack=0@B sync=ack:fall by=B           ; ACK; while it is low the next nibble is read from h
        h=1@B soft t=P2 jf H0
H1:     h=1@B soft t=P2 jf H10
H11:    h=1@B soft t=P2 jf H110
H111:   h=1@B soft t=P2 jf H1110
H1111:  ldc c0,16 t=1
        t=1 jmp hgo
H1110:  ldc c0,15 t=1
        t=1 jmp hgo
H110:   h=1@B soft t=P2 jf H1100
H1101:  ldc c0,14 t=1
        t=1 jmp hgo
H1100:  ldc c0,13 t=1
        t=1 jmp hgo
H10:    h=1@B soft t=P2 jf H100
H101:   h=1@B soft t=P2 jf H1010
H1011:  ldc c0,12 t=1
        t=1 jmp hgo
H1010:  ldc c0,11 t=1
        t=1 jmp hgo
H100:   h=1@B soft t=P2 jf H1000
H1001:  ldc c0,10 t=1
        t=1 jmp hgo
H1000:  ldc c0,9 t=1
        t=1 jmp hgo
H0:     h=1@B soft t=P2 jf H00
H01:    h=1@B soft t=P2 jf H010
H011:   h=1@B soft t=P2 jf H0110
H0111:  ldc c0,8 t=1
        t=1 jmp hgo
H0110:  ldc c0,7 t=1
        t=1 jmp hgo
H010:   h=1@B soft t=P2 jf H0100
H0101:  ldc c0,6 t=1
        t=1 jmp hgo
H0100:  ldc c0,5 t=1
        t=1 jmp hgo
H00:    h=1@B soft t=P2 jf H000
H001:   h=1@B soft t=P2 jf H0010
H0011:  ldc c0,4 t=1
        t=1 jmp hgo
H0010:  ldc c0,3 t=1
        t=1 jmp hgo
H000:   h=1@B soft t=P2 jf H0000
H0001:  ldc c0,2 t=1
        t=1 jmp hgo
H0000:  ldc c0,1 t=1
        t=1 jmp hgo
hgo:    ack=1@B soft t=1 jf hgo
hp:     pulse=1@A t=P0
        pulse=0@A t=P1 jnz c0,hf
        ack=0@B sync=ack:fall by=B
        h=1@B soft t=P2 jf L0
L1:     h=1@B soft t=P2 jf L10
L11:    h=1@B soft t=P2 jf L110
L111:   h=1@B soft t=P2 jf L1110
L1111:  ldc c0,16 t=1
        t=1 jmp lgo
L1110:  ldc c0,15 t=1
        t=1 jmp lgo
L110:   h=1@B soft t=P2 jf L1100
L1101:  ldc c0,14 t=1
        t=1 jmp lgo
L1100:  ldc c0,13 t=1
        t=1 jmp lgo
L10:    h=1@B soft t=P2 jf L100
L101:   h=1@B soft t=P2 jf L1010
L1011:  ldc c0,12 t=1
        t=1 jmp lgo
L1010:  ldc c0,11 t=1
        t=1 jmp lgo
L100:   h=1@B soft t=P2 jf L1000
L1001:  ldc c0,10 t=1
        t=1 jmp lgo
L1000:  ldc c0,9 t=1
        t=1 jmp lgo
L0:     h=1@B soft t=P2 jf L00
L01:    h=1@B soft t=P2 jf L010
L011:   h=1@B soft t=P2 jf L0110
L0111:  ldc c0,8 t=1
        t=1 jmp lgo
L0110:  ldc c0,7 t=1
        t=1 jmp lgo
L010:   h=1@B soft t=P2 jf L0100
L0101:  ldc c0,6 t=1
        t=1 jmp lgo
L0100:  ldc c0,5 t=1
        t=1 jmp lgo
L00:    h=1@B soft t=P2 jf L000
L001:   h=1@B soft t=P2 jf L0010
L0011:  ldc c0,4 t=1
        t=1 jmp lgo
L0010:  ldc c0,3 t=1
        t=1 jmp lgo
L000:   h=1@B soft t=P2 jf L0000
L0001:  ldc c0,2 t=1
        t=1 jmp lgo
L0000:  ldc c0,1 t=1
        t=1 jmp lgo
lgo:    ack=1@B soft t=1 jf lgo
lp:     pulse=1@A t=P0
        pulse=0@A t=P1 jnz c0,lf
        h=1@B soft t=1 jnf whi               ; h low: no byte left
        ack=0@B sync=ack:fall by=B
ew:     ack=1@B soft t=1 jf ew
        dir=0@A pulse=1@A t=P0
        pulse=0@A t=P1
        ack=0@B sync=ack:fall by=B
eh:     ack=1@B soft t=1 jf eh
        frame t=1
off:    pulse=0@A dir=0@A halt
hf:     t=P2 jmp hp
lf:     t=P2 jmp lp
; ---- listen, role B, P0=40 P1=17 P2=36. The row number counts the pulses.
.errvec.B idle
idle:   ack=1@B by=B t=1
i2:     pulse=0@A dir=0@A soft obs=full t=1 jf i2
        dir=1@A pulse=0@A sync=pulse:fall nowdt obs=half t=P0 ldc c1,2    ; 20 clocks after the fall: no other pulse
        ack=0@B by=B t=P1
        by=B t=1 jf i3
i3:     by=B t=1 jf rel
rel:    ack=1@B by=B t=1
c1:     dir=1@A soft sync=pulse:fall jf eof
        pulse=0@A soft obs=half t=P2 jf c2   ; high again: count on
        ack=0@B pulse=D@A shift obs=full t=1 jmp a0
c2:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c3
        ack=0@B pulse=D@A shift obs=full t=1 jmp a1
c3:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c4
        ack=0@B pulse=D@A shift obs=full t=1 jmp a2
c4:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c5
        ack=0@B pulse=D@A shift obs=full t=1 jmp a3
c5:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c6
        ack=0@B pulse=D@A shift obs=full t=1 jmp a4
c6:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c7
        ack=0@B pulse=D@A shift obs=full t=1 jmp a5
c7:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c8
        ack=0@B pulse=D@A shift obs=full t=1 jmp a6
c8:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c9
        ack=0@B pulse=D@A shift obs=full t=1 jmp a7
c9:     pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c10
        ack=0@B dir=D@A shift obs=full t=1 jmp a0
c10:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c11
        ack=0@B dir=D@A shift obs=full t=1 jmp a1
c11:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c12
        ack=0@B dir=D@A shift obs=full t=1 jmp a2
c12:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c13
        ack=0@B dir=D@A shift obs=full t=1 jmp a3
c13:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c14
        ack=0@B dir=D@A shift obs=full t=1 jmp a4
c14:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c15
        ack=0@B dir=D@A shift obs=full t=1 jmp a5
c15:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf c16
        ack=0@B dir=D@A shift obs=full t=1 jmp a6
c16:    pulse=0@A soft sync=pulse:fall obs=half t=P0 jf bad
        ack=0@B dir=D@A shift obs=full t=1 jmp a7
a0:     pulse=D@A shift obs=full t=1 jmp b0
a1:     pulse=D@A shift obs=full t=1 jmp b1
a2:     pulse=D@A shift obs=full t=1 jmp b2
a3:     pulse=D@A shift obs=full t=1 jmp b3
a4:     dir=D@A shift obs=full t=1 jmp b0
a5:     dir=D@A shift obs=full t=1 jmp b1
a6:     dir=D@A shift obs=full t=1 jmp b2
a7:     dir=D@A shift obs=full t=1 jmp b3
b0:     pulse=D@A shift obs=full t=1 jmp e0
b1:     pulse=D@A shift obs=full t=1 jmp e1
b2:     dir=D@A shift obs=full t=1 jmp e0
b3:     dir=D@A shift obs=full t=1 jmp e1
e0:     pulse=D@A shift obs=full t=1 jmp fi
e1:     dir=D@A shift obs=full t=1
fi:     by=B t=P1 jnz c1,rel                 ; ACK low for 4 x 3 + 18 clocks
        ack=1@B st.A ldc c1,2 by=B t=1 
        by=B t=1 jmp c1
eof:    by=B t=1 jnz c1,ok                   ; only right after a whole byte
bad:    dir=1@A pulse=1@A obs=full t=P1      ; error: too many pulses or an end inside a byte
        by=B t=1 jmp idle
ok:     by=B t=1
        by=B t=1
        by=B t=1
        pulse=0@A by=B t=1
        ack=0@B by=B t=P1
        by=B t=1 jf ok2
ok2:    by=B t=1 jf ok3
ok3:    ack=1@B by=B t=1 frame
        by=B t=1 jmp idle
