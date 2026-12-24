; TOGGLE-GATE, both ways. 60 MHz: 500 ns = 30 clocks. Pad h is private: 0 = "no byte left".
.lanes sig gate h
.bitorder lsb
; ---- talk, engine 0, role A: the data. P0=29 P1=17 P2=11
data:  sig=0@A h=1@A ld.A ldc c1,200 t=1
drest: t=P1 jnz c1,drest
       sig=1@A ldc c0,7 t=P0
dbit:  sig=D@A shift t=P0 jnz c0,dbit
       sig=D@A h=0@A ld.A ldc c0,7 t=P1      ; last bit; stays here when nothing is left
       h=1@A t=P2 jmp dbit
; ---- talk, engine 1, role A: the gate and the end. P0=29 P1=17 P2=23
gate:  gate=1@A ldc c1,200 t=1
grest: t=P1 jnz c1,grest
       gate=0@A t=P0
g0:    gate=0@A t=P0
       gate=1@A t=P0
       gate=1@A t=P0
       gate=0@A t=P0
       gate=0@A t=P0
       gate=1@A t=P0
       gate=1@A t=P0
       gate=0@A t=P2
       h=1@B soft t=1 jnf g0
       sig=0@A gate=1@A frame t=P0
       halt
; ---- listen, role B, P0=30 P1=56 P2=160
.errvec.B quiet
quiet: sync=gate:any obs=track t=P2          ; no gate edge for 80 clocks
rest0: gate=1@A sig=0@A soft obs=full t=1 jf rest0
       gate=0@A sig=1@A sync=gate:fall nowdt obs=half t=P0
b0:    sig=D@A gate=0@A shift soft obs=half t=P1 jf end    ; 1.5 bits after the last gate edge; gate 1 = the end
       sig=D@A gate=1@A shift sync=gate:rise obs=half t=P0
       sig=D@A gate=1@A shift obs=half t=P1
       sig=D@A gate=0@A shift sync=gate:fall obs=half t=P0
       sig=D@A gate=0@A shift obs=half t=P1
       sig=D@A gate=1@A shift sync=gate:rise obs=half t=P0
       sig=D@A gate=1@A shift obs=half t=P1
       sig=D@A gate=0@A shift sync=gate:fall obs=half t=P0 st.A
       jmp b0
end:   sig=0@A gate=1@A obs=half t=P0 frame jmp rest0
