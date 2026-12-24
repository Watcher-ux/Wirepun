; SCISSOR-2, sender. 60 MHz: 500 ns = 30 clocks. Pad h is private: 0 = "no byte left".
.lanes req dat h
.bitorder msb
; ---- engine 0, role A: data and REQ. P0=29 P1=17 P2=11
tx:    dat=0@A req=1@A h=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       req=0@A t=P0
       req=1@A t=P0 ldc c0,4
hi:    dat=D@A req=1@B shift t=P0 jnz c0,hi  ; REQ let go
       req=0@A t=P0                          ; even nibble: both sides pull; DAT keeps the last bit
       req=D@B t=1
hw:    req=1@B soft t=1 jf hw                ; back at 1 when both have let go
       t=P1 ldc c0,4
       t=1
       t=1
lo:    dat=D@A req=1@B shift t=P0 jnz c0,lo
       t=1
lf:    req=0@B soft t=1 jf lf                ; odd nibble: the receiver's pulse
       t=P2
lw:    req=1@B soft t=1 jf lw
       h=0@A ld.A ldc c0,4 t=1               ; stays here when nothing is left
       h=1@A t=P1
       t=1
       t=1 jmp hi
; ---- engine 1, role A: the end. P0=29 P1=17 P2=19
fin:   h=1@B ldc c1,200 t=1
finr:  t=P1 jnz c1,finr
fl:    req=1@B sync=req:rise by=B nowdt
       t=P2
       h=1@B soft t=1 jnf fl
       dat=0@A req=0@A t=P0
       req=1@A t=P0
       t=P0 frame
       halt
.errvec.A stop
stop:  dat=0@A req=1@A halt                  ; REQ low where it must be high: stop
