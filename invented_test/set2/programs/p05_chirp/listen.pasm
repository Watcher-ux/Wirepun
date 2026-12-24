; P05 Chirp, receiver. 60 MHz: 200 ns = 12 clocks. Pad h is private: 1 from the start mark to the end.
.lanes r h
.bitorder lsb
; engine 0, role B. R is inverted here. 17 clocks after a window's first fall a 0 is high again and a 1 still low. P0=34 P1=62
.errvec.B b1
b1:    r=D@A h=1@A soft shift sync=r:rise nowdt obs=half t=P0 jf b1    ; h = 0: this fall is the start mark
       obs=full t=P1 ldc c0,6                ; on to 80 clocks, past the window's other falls
b:     r=D@A shift sync=r:rise nowdt obs=half t=P0
       obs=full t=P1 jnz c0,b
       r=D@A shift sync=r:rise nowdt obs=half t=P0 st.A
       obs=full t=P1 jmp b1
; engine 1, role B. P0=34 P2=120
off:   h=0@B by=B t=1
       r=0@A sync=r:fall nowdt obs=half t=P0
       h=1@B by=B t=1
       r=1@A sync=r:rise nowdt
       sync=r:any obs=track t=P2             ; ends only in a silence of 60 clocks
       h=0@B by=B t=1 frame jmp off
