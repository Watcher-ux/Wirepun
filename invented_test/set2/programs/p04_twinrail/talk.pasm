; P04 Twin-Rail, sender. 60 MHz: 400 ns = 24 clocks. Pads h, k are private: h = the next bit, k = 0: no byte left.
.lanes a b h k
.bitorder lsb
; ---- engine 0, role A: the four states. P0=8 P1=11 P2=5
st:    a=0@A b=0@A ldc c1,200 t=1
sr:    t=P1 jnz c1,sr
       a=1@A b=1@A t=P0
       t=1 jmp s2
s3:    a=1@A b=0@A t=P0
       k=1@B soft t=P2 jf end
       h=1@B soft t=P2 jf z3                 ; 1: one state back, 0: one on
       t=1 jmp s2
z3:    t=1 jmp s0
s2:    a=1@A b=1@A t=P0
       k=1@B soft t=P2 jf end
       h=1@B soft t=P2 jf z2                 ; 1: one state back, 0: one on
       t=1 jmp s1
z2:    t=1 jmp s3
s1:    a=0@A b=1@A t=P0
       k=1@B soft t=P2 jf end
       h=1@B soft t=P2 jf z1                 ; 1: one state back, 0: one on
       t=1 jmp s0
z1:    t=1 jmp s2
s0:    a=0@A b=0@A t=P0
       k=1@B soft t=P2 jf end
       h=1@B soft t=P2 jf z0                 ; 1: one state back, 0: one on
       t=1 jmp s3
z0:    t=1 jmp s1
end:   t=P0
       a=0@A b=0@A t=P1
       t=P1
       t=P1 frame
       halt
; ---- engine 1, role A: the bits, one cell ahead, in step with engine 0. P0=23 P1=11 P2=17
feed:  h=1@A k=1@A ld.A ldc c1,200 t=1
fr:    t=P1 jnz c1,fr
       t=P1
       ldc c0,7 t=1
       h=D@A shift t=P2
g:     t=1 jmp f
f:     h=D@A shift t=P0 jnz c0,f
       k=0@A ld.A ldc c0,7 t=1               ; stays here when nothing is left
       h=D@A k=1@A shift t=P2 jmp g
