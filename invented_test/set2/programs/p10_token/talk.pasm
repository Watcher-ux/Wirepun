; P10 Token-Pass, sender. 60 MHz: 200 ns = 12 clocks. Pad h is private: it falls when a bit starts, and stays 0 in the last bit.
.lanes req dat tok h
.opendrain tok
.bitorder lsb
.errvec.A stop
; ---- engine 0, role A: DAT. P0=8 P1=11
tx:    req=1@A dat=0@A h=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       dat=0@A h=0@A t=1                     ; the dummy bit
       h=1@A t=1
       tok=1@B sync=tok:rise by=B
       ldc c0,7 t=P0
bit:   dat=D@A h=0@A shift t=1
       h=1@A t=1
       tok=1@B sync=tok:rise by=B
       t=P0 jnz c0,bit
       dat=D@A h=0@A ld.A ldc c0,7 t=1       ; stays here when nothing is left
       h=1@A t=1
       tok=1@B sync=tok:rise by=B
       t=P0 jmp bit
stop:  req=1@A dat=0@A halt                  ; no answer
; ---- engine 1, role A: REQ, 12 clocks after each fall of h. P0=6 P1=11
pulse: h=0@B sync=h:fall by=B nowdt
       t=P0
       req=0@A t=P1
       req=1@A t=1 jmp pulse
; ---- engine 2, role A: the end. P0=35 P2=2
fin:   tok=1@B sync=tok:rise by=B nowdt
       h=1@B soft t=1 jnf fin
       t=P2
       req=0@A dat=0@A t=P0
       req=1@A halt
; ---- engine 3, role A: a low of more than 27 clocks is the answer to the end, and says "right". P2=54
judge: tok=1@B soft sync=tok:any by=B obs=track t=P2 jnf judge
       frame t=1
       halt
