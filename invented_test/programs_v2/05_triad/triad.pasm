; TRIAD-3, both ways. 60 MHz: 500 ns = 30 clocks. Pad h is private: 0 = "no byte left".
.lanes d p0 p1 h
.bitorder msb
; ---- talk, engine 0, role A: the data. P0=29 P1=17 P2=11
data:  d=0@A h=1@A ld.A ldc c1,200 t=1
drest: t=P1 jnz c1,drest
       d=1@A ldc c0,7 t=P0
dbit:  d=D@A shift t=P0 jnz c0,dbit
       d=D@A h=0@A ld.A ldc c0,7 t=P1
       h=1@A t=P2 jmp dbit
; ---- talk, engine 1, role A: the two phases and the end. P0=29 P1=17 P2=23
ph:    p0=0@A p1=1@A ldc c1,200 t=1
prest: t=P1 jnz c1,prest
       p0=1@A p1=0@A t=P0
p:     p0=1@A p1=1@A t=P0
       p0=0@A p1=0@A t=P0
       p0=1@A p1=0@A t=P0
       p0=0@A p1=1@A t=P0
       p0=1@A p1=1@A t=P0
       p0=0@A p1=0@A t=P0
       p0=1@A p1=0@A t=P0
       p0=0@A p1=1@A t=P2
       h=1@B soft t=1 jnf p
       d=0@A p0=0@A p1=1@A frame t=P0
       halt
; ---- listen, role B, P0=30 P1=22 P2=160
.errvec.B quiet
quiet: sync=p0:any obs=track t=P2
rest0: d=0@A p0=0@A p1=1@A soft obs=full t=1 jf rest0
       d=1@A p0=1@A p1=0@A sync=p0:rise nowdt obs=half t=P0
       d=D@A p0=1@A p1=1@A shift sync=p1:rise obs=half t=P0
rest:  d=D@A p0=0@A p1=0@A shift sync=p0:fall obs=half t=P0
       d=D@A p0=1@A p1=0@A shift sync=p0:rise obs=half t=P0
       d=D@A p0=0@A p1=1@A shift sync=p0:fall obs=half t=P0
       d=D@A p0=1@A p1=1@A shift sync=p0:rise obs=half t=P0
       d=D@A p0=0@A p1=0@A shift sync=p0:fall obs=half t=P0
       d=D@A p0=1@A p1=0@A shift sync=p0:rise obs=half t=P0
       d=D@A p0=0@A p1=1@A shift sync=p0:fall obs=half t=P0 st.A
       sync=p0:rise obs=track t=P1           ; the next byte's first edge, or none
       d=D@A p0=1@A p1=1@A shift soft obs=half t=P0 jnf rest
       d=0@A p0=0@A p1=1@A obs=full t=1 frame jmp rest0
