; P01 Glyph, both ways. 60 MHz: 200 ns = 12 clocks. Pad h is private: 0 = "no byte left".
.lanes clk dat h
.bitorder lsb
; ---- talk, engine 0, role A: DAT. P0=8 P1=11 P2=5. Each bit, then its opposite (parity of one bit, after a clear).
data:  dat=0@A h=1@A ld.A ldc c1,200 t=1
dr:    t=P1 jnz c1,dr
       dat=1@A t=P1
       t=P1
       t=P1
       t=P1
       t=P1
       t=P1 ldc c0,7
bit:   dat=D@A shift t=P1
       t=P1
       dat=D@A parodd t=P1
       ldc c1,1 t=P2                         ; clears the parity
       t=P2 jnz c0,bit
       dat=D@A shift t=P1                    ; the byte's last bit
       t=P1
       dat=D@A parodd t=P1
       h=0@A ld.A ldc c0,7 t=1               ; stays here when nothing is left
       h=1@A t=P0 jmp bit
; ---- talk, engine 1, role A: CLK and the end. In step with engine 0 from the start command on. P1=11 P2=5
clock: clk=0@A ldc c1,200 t=1
cr:    t=P1 jnz c1,cr
c:     clk=1@A t=P1
       clk=0@A t=P2
       h=1@B soft t=P2 jnf c
       dat=0@A clk=1@A t=P1
       clk=0@A t=P1
       clk=1@A t=P1
       clk=0@A t=P1
       clk=1@A t=P1
       clk=0@A t=P1 frame
       halt
; ---- listen, role B: DAT is read at every fall of CLK
.errvec.B idle
idle:  dat=1@A soft sync=clk:fall nowdt jf idle
       dat=1@A soft sync=clk:fall jf idle
       dat=1@A soft sync=clk:fall jf idle
       obs=edge t=1 ldc c0,7
b:     dat=D@A shift sync=clk:fall
       dat=D@A soft sync=clk:fall parodd     ; must be the opposite
       obs=edge t=1 jf end
       obs=edge t=1 ldc c1,1
       obs=edge t=1 jnz c0,b
       dat=D@A shift sync=clk:fall
       dat=D@A soft sync=clk:fall parodd
       obs=edge t=1 jf idle
       obs=edge st.A ldc c0,7 t=1
       obs=edge t=1 jmp b
end:   frame obs=edge t=1 jmp idle           ; two 0s in one bit: the end
