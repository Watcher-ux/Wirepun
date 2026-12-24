; P06 Ladder, sender. 60 MHz: 200 ns = 12 clocks. Engines 0 and 2 have D1, STR, ACK and h, engines 1 and 3 on the other pads D0, x, ACK and h.
; h is private: 0 when a cell ends = "no byte left". x is not connected.
.lanes d x ack h
.opendrain ack
.bitorder msb
.errvec.A stop
; ---- engine 0, role A: D1 (bits 7 5 3 1) and STR = x. P0=8 P1=11 P2=5
hi:    d=0@A x=0@A h=1@A ld.A ldc c1,200 t=1
hr:    t=P1 jnz c1,hr
       t=1
       d=1@A x=1@A t=P1
       t=P1
       t=P1 ldc c0,3
hc:    d=D@A x=0@A shift t=1
       h=D@A shift t=1                       ; skips the other engine's bit
       h=1@A t=P2
       x=1@A t=P1
       x=0@A t=1
       ack=1@B sync=ack:rise by=B
       t=P0 jnz c0,hc
       d=D@A t=P1
       x=1@A t=P1
       x=0@A h=0@A ld.A ldc c0,3 t=1         ; stays here when nothing is left
       h=1@A t=1
       ack=1@B sync=ack:rise by=B
       t=P2
       t=1 jmp hc
stop:  d=0@A x=0@A halt
; ---- engine 1, role A: D0 (bits 6 4 2 0), in step with engine 0
lo:    d=0@A x=0@A h=1@A ld.A ldc c1,200 t=1
lr:    t=P1 jnz c1,lr
       x=D@A shift t=1
       d=1@A t=P1
       t=P1
       t=P1 ldc c0,3
lc:    d=D@A shift t=1
       x=D@A shift t=P0
       t=P1
       t=1
       ack=1@B sync=ack:rise by=B
       t=P0 jnz c0,lc
       d=D@A t=P1
       t=P1
       h=0@A ld.A ldc c0,3 t=1
       h=1@A x=D@A shift t=1
       ack=1@B sync=ack:rise by=B
       t=P2
       t=1 jmp lc
; ---- engines 2 and 3, role A: the end. P0=3 P1=35
fin:   ack=1@B sync=ack:rise by=B nowdt
       h=1@B soft t=1 jnf fin
       t=1
       d=0@A t=P1
       frame t=1
       halt
