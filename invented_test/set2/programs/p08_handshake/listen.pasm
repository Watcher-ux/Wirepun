; P08 Handshake-Byte, receiver. 60 MHz: 200 ns = 12 clocks.
.lanes req dat chk ack
.opendrain ack
.bitorder lsb
; role B. P0=35 P1=11
.errvec.B idle
idle:  req=0@A sync=req:fall nowdt           ; the start mark, no answer
byte:  obs=edge t=1 ldc c0,7
bit:   dat=D@A shift sync=req:fall nowdt
       ack=0@B by=B t=P1
       ack=1@B by=B t=1 jnz c0,bit
       dat=D@A shift st.A sync=req:fall nowdt
       ack=0@B chk=1@A soft by=B t=P1 jf more
       ack=1@B by=B t=1                      ; that was the check byte: the next request is the end
       req=0@A sync=req:fall nowdt
       ack=0@B by=B t=P0
       ack=1@B by=B frame t=1 jmp idle
more:  ack=1@B by=B t=1 jmp byte
