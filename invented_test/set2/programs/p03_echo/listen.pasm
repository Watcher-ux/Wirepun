; P03 Echo, receiver. 60 MHz: 200 ns = 12 clocks. Pad u is private: the running XOR of all bytes, a bit at a time.
.lanes req dat ack u
.opendrain ack
.bitorder lsb
; ---- engine 1, role B: bits, ACK, and the new XOR on u. Its old XOR comes back from engine 0 through the chip's bridge. P1=11
main:  req=0@A sync=req:fall nowdt           ; the start mark
       ldc c0,6 by=B t=1
       by=B t=1 jmp f
b:     dat=D@A u=D@B shift sync=req:fall nowdt      ; u = bit of the sum so far
       u=D@A soft pareven obs=full t=1       ; flag = that bit XOR the new one
       ack=0@B by=B t=1 jf bn1
       u=0@B dat=1@A soft by=B t=1 jf bz      ; 6 + 6 clocks for a 0
       by=B t=P1 jmp bz                       ; 12 more for a 1
bn1:   u=1@B dat=1@A soft by=B t=1 jf bz
       by=B t=P1
bz:    ack=1@B by=B ldc c1,1 t=1             ; clears the parity
       by=B t=1 jnz c0,b
g:     dat=D@A u=D@B shift sync=req:fall nowdt      ; u = bit of the sum so far
       u=D@A soft pareven obs=full t=1 st.A  ; flag = that bit XOR the new one
       ack=0@B by=B t=1 jf gn1
       u=0@B dat=1@A soft by=B t=1 jf gz      ; 6 + 6 clocks for a 0
       by=B t=P1 jmp gz                       ; 12 more for a 1
gn1:   u=1@B dat=1@A soft by=B t=1 jf gz
       by=B t=P1
gz:    ack=1@B by=B ldc c0,6 t=1             ; the byte is over: the end may be 12 clocks away
       ld.B by=B t=1
f:     dat=D@A u=D@B shift sync=req:fall nowdt      ; u = bit of the sum so far
       u=D@A soft pareven obs=full t=1       ; flag = that bit XOR the new one
       ack=0@B by=B t=1 jf fn1
       u=0@B dat=1@A soft by=B t=1 jf fz      ; 6 + 6 clocks for a 0
       by=B t=P1 jmp fz                       ; 12 more for a 1
fn1:   u=1@B dat=1@A soft by=B t=1 jf fz
       by=B t=P1
fz:    ack=1@B by=B ldc c1,1 t=1             ; clears the parity
       req=1@A soft by=B t=1 jnf b           ; still low: that was the end request
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=D@B shift by=B t=1
       u=1@B by=B t=1 jmp main
; ---- engine 0, role B: collects the new XOR and hands it to engine 1. P0=32
keep:  req=0@A sync=req:fall nowdt
k1:    u=D@A shift sync=req:fall nowdt obs=half t=P0
       req=1@A soft obs=full t=1 jf keep     ; the end request
       obs=edge t=1 ldc c0,6
kb:    u=D@A shift sync=req:fall nowdt obs=half t=P0 jnz c0,kb
       u=D@A shift sync=req:fall nowdt obs=half t=P0 st.A jmp k1
; ---- engine 2, role B: reads the count (bits 0 to 3 are enough for 1 to 16), counts the bytes, sees whether the last byte leaves only 0s on u,
; and answers the end request: 36 clocks if so, else 24. P0=32 P1=23 P2=35
.errvec.B count
count: req=0@A sync=req:fall nowdt           ; the start mark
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
byte:  ldc c0,7 by=B t=1
good:  u=0@A soft sync=req:fall nowdt obs=half t=P0 jf bad1
       by=B t=1 jnz c0,good
       u=0@A soft sync=req:fall nowdt obs=half t=P0 jf bad8
       by=B t=1 jnz c1,byte
       req=0@A sync=req:fall nowdt
       by=B t=1
       ack=0@B by=B t=P2
       ack=1@B by=B frame t=1 jmp count
bad:   req=0@A sync=req:fall nowdt
bad1:  by=B t=1 jnz c0,bad
       req=0@A sync=req:fall nowdt
bad8:  by=B t=1 jnz c1,byte
       req=0@A sync=req:fall nowdt
       by=B t=1
       ack=0@B by=B t=P1
       ack=1@B by=B t=1 jmp count
