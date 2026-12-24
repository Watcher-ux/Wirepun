; P05 Chirp, sender. 60 MHz: 200 ns = 12 clocks. Pad h is private.
.lanes r h
.bitorder lsb
; role A. P0=14 P1=11 P2=5
tx:    r=1@A h=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       r=0@A t=P1
       t=P1
       t=P1
       t=P1
       r=1@A ldc c0,8 t=P1
win:   r=0@A h=D@A shift t=1
       h=1@A rb soft t=1 jf zero             ; still sees the bit: flag = it was 0
       t=P0                                  ; 1: 24 low, 24 high, 24 low, 24 high
       r=1@A t=P1
       t=P1
       r=0@A t=P1
       t=P1
       r=1@A t=P1
last:  r=1@A t=P2 jnz c0,more                ; the last 12 clocks of the window
       ld.A ldc c0,8 t=1                     ; stays here, R at 1, when nothing is left: the end
       t=1 jmp win
more:  t=P2 jmp win
zero:  t=1                                   ; 0: 12 low, 12 high, four times
       r=1@A t=P1
       r=0@A t=P1
       r=1@A t=P1
       r=0@A t=P1
       r=1@A t=P1
       r=0@A t=P1 jmp last
