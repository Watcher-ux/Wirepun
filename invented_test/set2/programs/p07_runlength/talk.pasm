; P07 Run-Length, sender. 60 MHz: 200 ns = 12 clocks.
; Pads h, k are private.
.lanes r h k
.opendrain r
.bitorder lsb
; ---- talk, engine 0, role A. P0: rest of a 1 after 9 clocks, P1=11, P2=8
tx:    r=1@A h=1@A k=1@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       r=0@A t=P1
       t=P1
       t=P1
       t=P1
       r=1@A ldc c0,7 t=P1
bit:   r=0@A h=D@A shift t=1
       h=1@A rb soft t=1 jf zero             ; still sees the bit: flag = it was 0
       t=P0
gap:   r=1@A t=P1 jnz c0,bit
       r=0@A h=D@A shift t=1                 ; the byte's last bit
       h=1@A rb soft t=1 jf zero8
       t=P0
gap8:  r=1@A k=0@A ld.A ldc c0,7 t=1         ; stays here when nothing is left
       k=1@A t=P2 jmp bit
zero:  t=1 jmp gap
zero8: t=1 jmp gap8
; ---- talk, engine 1, role A: the end pulse
fin:   r=1@B sync=r:rise by=B nowdt
       t=1
       k=1@B soft t=1 jnf fin                ; k at 1 again: more to come
       r=0@A t=P0
       r=1@A frame t=P1
       halt
