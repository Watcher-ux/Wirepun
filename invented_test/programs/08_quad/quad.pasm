; QUAD-WEAVE-4, both ways. 60 MHz: 500 ns = 30 clocks. L0, L1 on pads 0, 1 (x, y), L2, L3 on pads 4, 5 (x, y).
; h: 0 = "no byte left". j: throw-away pad, so an engine can step over the bits that belong to other wires.
.lanes x y h j
.bitorder msb
; ---- talk, role A, all engines P0=29 P1=17 P2=11. Every engine gets the same bytes. A beat is 4 x 3 + 18 clocks.
l0:    x=0@A ld.A ldc c1,200 t=1             ; engine 0: L0 = bits 7 and 3, and the end on L0, L1
l0r:   t=P1 jnz c1,l0r
       x=1@A t=P0
l0b:   x=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       t=P1
       x=D@A t=P2
       h=1@B soft t=1 jf end                 ; the partner found nothing to load
       ld.A t=P2 jmp l0b
l2:    x=0@A ld.A ldc c1,200 t=1             ; engine 1: L2 = bits 5 and 1, and the end on L2, L3
l2r:   t=P1 jnz c1,l2r
       x=1@A j=D@A shift t=1
       j=D@A shift t=1
       t=P2
       t=P2
l2b:   x=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       t=P1
       x=D@A t=P2
       h=1@B soft t=1 jf end
       ld.A t=1
       j=D@A shift t=1
       j=D@A shift t=1
       t=1 jmp l2b
end:   t=P2                                  ; 18 clocks of the last beat gone, 12 to go
       x=1@A y=0@A t=P0
       x=0@A y=0@A t=P0
       frame t=P0
       halt
l1:    y=0@A h=1@A ld.A ldc c1,200 t=1       ; engine 2: L1 = bits 6 and 2
l1r:   t=P1 jnz c1,l1r
       y=1@A j=D@A shift t=1
       t=1
       t=P2
       t=P2
l1b:   y=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       t=P1
       y=D@A t=1
       h=0@A ld.A t=1                        ; stays here when nothing is left
       h=1@A j=D@A shift t=1
       t=1
       t=P1 jmp l1b
l3:    y=0@A h=1@A ld.A ldc c1,200 t=1       ; engine 3: L3 = bits 4 and 0
l3r:   t=P1 jnz c1,l3r
       y=1@A j=D@A shift t=1
       j=D@A shift t=1
       t=P2
       j=D@A shift t=P2
l3b:   y=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=1
       t=P1
       y=D@A t=1
       h=0@A ld.A t=1
       h=1@A j=D@A shift t=1
       j=D@A shift t=1
       j=D@A shift t=P1 jmp l3b
; ---- listen, role MON, engine 0 on L0, L1 and engine 1 on L2, L3. P0=29 P1=7 P2=5. 40 beats after the start.
wait:  x=0@A y=0@A soft obs=full t=1 jf wait
       x=1@A y=1@A soft sync=x:rise nowdt obs=half t=P0 jf wait
       ldc c1,5 obs=full t=P2
grp:   ldc c0,7 obs=full t=P1                ; start + 16 + 6 + 8 clocks: the first beat begins
bit:   x=D@A y=D@B shift sync=x:any obs=track t=P0 jnz c0,bit
       x=D@A y=D@B shift obs=half t=P0 st.A
       st.B obs=full t=1 jnz c1,grp
       frame obs=full t=1 jmp wait
