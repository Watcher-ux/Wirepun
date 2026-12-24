; P09 Phase-Slip, both ways. 60 MHz: 200 ns = 12 clocks. Pad h is private: 0 = "the byte after this one is the last".
; A is inverted in both roles: the pin A shows NOT a.
.lanes a b chk h
.bitorder lsb
; ---- talk, engine 0, role A. P0=23 P1=11 P2=5
tx:    a=1@A b=0@A chk=0@A h=1@B ld.A ldc c1,200 soft t=1
txr:   t=P1 jnz c1,txr
       a=0@A b=1@A t=P1
       t=P1
       t=P1
       a=1@A b=0@A t=P1 ldc c0,7
bit:   a=D@A b=D@A shift t=P1                ; 0: A first. 1: B first
       a=0@A b=1@A t=P1
       a=1@A b=0@A t=P0 jnz c0,bit
       a=D@A b=D@A t=P1                      ; the byte's last bit
       a=0@A b=1@A t=P1
       a=1@A b=0@A ld.A ldc c0,7 t=P1        ; never empty here
       t=P2
       h=1@B soft t=P2 jnf bit
lbit:  a=D@A b=D@A chk=1@A shift t=P1        ; the check byte
       a=0@A b=1@A t=P1
       a=1@A b=0@A t=P0 jnz c0,lbit
       a=D@A b=D@A t=P1
       a=0@A b=1@A t=P1
       a=1@A b=0@A chk=0@A frame t=P0
       halt
; ---- talk, engine 1, role A: loads two bytes ahead and runs dry in the byte before the last. In step with engine 0. P0=23 P1=11 P2=17
ahead: h=1@A ldc c1,200 t=1
ar:    t=P1 jnz c1,ar
       t=P1
       t=P1
       t=P1
       t=P1
aload: h=0@A ld.A ldc c0,15 t=1              ; 384 clocks a pass, as long as a byte
       h=1@A t=P2
aw:    t=P0 jnz c0,aw
       t=1 jmp aload
; ---- listen, role B: B rises once in every bit; A is up already in a 0
.errvec.B idle
idle:  b=1@A sync=b:rise nowdt               ; the start mark
byte:  obs=edge t=1 ldc c0,7
bits:  a=D@A shift sync=b:rise nowdt
       obs=edge t=1 jnz c0,bits
       a=D@A shift sync=b:rise nowdt st.A
       chk=1@A soft obs=full t=1 jnf idle    ; the check byte was the last
       obs=edge t=1 jmp byte
