; P10 Token-Pass, receiver. 60 MHz: 200 ns = 12 clocks.
.lanes req dat tok
.opendrain tok
.bitorder lsb
; ---- engine 0, role B: bits and TOK. P1=11
main:  req=0@A sync=req:fall nowdt           ; the dummy bit
       tok=0@B by=B t=P1
       tok=1@B by=B t=1
f:     dat=D@A shift sync=req:fall nowdt
       tok=0@B by=B t=P1
       tok=1@B ldc c0,6 by=B t=1
       req=1@A soft by=B t=1 jf main         ; still low: that was the end request
b:     dat=D@A shift sync=req:fall nowdt
       tok=0@B by=B t=P1
       tok=1@B by=B t=1 jnz c0,b
       dat=D@A shift st.A sync=req:fall nowdt
       tok=0@B by=B t=P1
       tok=1@B by=B t=1 jmp f
; ---- engine 2, role B: reads the count (bits 0 to 3 are enough for 1 to 16), counts the bytes and answers the end request with 36 clocks.
; It does not work out the check: see NOTES. P2=35
.errvec.B count
count: req=0@A sync=req:fall nowdt           ; the dummy bit
q:     dat=1@A soft sync=req:fall nowdt jf q0
q1:    dat=1@A soft sync=req:fall nowdt jf q10
q11:   dat=1@A soft sync=req:fall nowdt jf q110
q111:  dat=1@A soft sync=req:fall nowdt jf q1110
q1111: ldc c1,16 by=B t=1
       by=B t=1 jmp skip
q1110: ldc c1,8 by=B t=1
       by=B t=1 jmp skip
q110:  dat=1@A soft sync=req:fall nowdt jf q1100
q1101: ldc c1,12 by=B t=1
       by=B t=1 jmp skip
q1100: ldc c1,4 by=B t=1
       by=B t=1 jmp skip
q10:   dat=1@A soft sync=req:fall nowdt jf q100
q101:  dat=1@A soft sync=req:fall nowdt jf q1010
q1011: ldc c1,14 by=B t=1
       by=B t=1 jmp skip
q1010: ldc c1,6 by=B t=1
       by=B t=1 jmp skip
q100:  dat=1@A soft sync=req:fall nowdt jf q1000
q1001: ldc c1,10 by=B t=1
       by=B t=1 jmp skip
q1000: ldc c1,2 by=B t=1
       by=B t=1 jmp skip
q0:    dat=1@A soft sync=req:fall nowdt jf q00
q01:   dat=1@A soft sync=req:fall nowdt jf q010
q011:  dat=1@A soft sync=req:fall nowdt jf q0110
q0111: ldc c1,15 by=B t=1
       by=B t=1 jmp skip
q0110: ldc c1,7 by=B t=1
       by=B t=1 jmp skip
q010:  dat=1@A soft sync=req:fall nowdt jf q0100
q0101: ldc c1,11 by=B t=1
       by=B t=1 jmp skip
q0100: ldc c1,3 by=B t=1
       by=B t=1 jmp skip
q00:   dat=1@A soft sync=req:fall nowdt jf q000
q001:  dat=1@A soft sync=req:fall nowdt jf q0010
q0011: ldc c1,13 by=B t=1
       by=B t=1 jmp skip
q0010: ldc c1,5 by=B t=1
       by=B t=1 jmp skip
q000:  dat=1@A soft sync=req:fall nowdt jf q0000
q0001: ldc c1,9 by=B t=1
       by=B t=1 jmp skip
q0000: ldc c1,17 by=B t=1
       by=B t=1 jmp skip
skip:  ldc c0,4 by=B t=1
sk:    req=0@A sync=req:fall nowdt
       by=B t=1 jnz c0,sk
byte:  ldc c0,8 by=B t=1
bb:    req=0@A sync=req:fall nowdt
       by=B t=1 jnz c0,bb
       by=B t=1 jnz c1,byte
       req=0@A sync=req:fall nowdt
       tok=0@B by=B t=P2
       tok=1@B by=B frame t=1 jmp count
