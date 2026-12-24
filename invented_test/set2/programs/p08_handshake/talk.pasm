; P08 Handshake-Byte, sender. 60 MHz: 200 ns = 12 clocks. All four pads are wires of the protocol.
.lanes req dat chk ack
.opendrain ack
.bitorder lsb
.errvec.A stop
; ---- engine 0, role A: DAT and REQ. P0=8 P1=11
tx:    req=1@A dat=0@A ld.A ldc c1,200 t=1
txr:   t=P1 jnz c1,txr
       req=0@A t=P1
       t=P1
       req=1@A ldc c0,7 t=P1
bit:   dat=D@A shift t=P1
       req=0@A t=1
       ack=1@B sync=ack:rise by=B
       req=1@A t=P1 jnz c0,bit
       dat=D@A t=P1
       req=0@A t=1
       ack=1@B sync=ack:rise by=B
       req=1@A ld.A ldc c0,7 t=P0            ; stays here when nothing is left
       t=1 jmp bit
stop:  req=1@A dat=0@A halt                  ; no answer
; ---- engine 1, role A: runs two bytes ahead. Holds CHK at 0 while there is a byte after the next one; runs dry with CHK let go
ahead: chk=0@A t=1
       req=0@B sync=req:fall by=B nowdt
half:  ldc c0,4 t=1
h1:    req=0@B sync=req:fall by=B nowdt
       t=1 jnz c0,h1
       chk=1@B soft ld.A t=1
       chk=0@A ldc c0,4 t=1
h2:    req=0@B sync=req:fall by=B nowdt
       t=1 jnz c0,h2
       t=1 jmp half
; ---- engine 2, role A: CHK and the end. Holds CHK at 0 too, but not at the start of a byte: if it goes up there, the byte is the last. P0=35 P1=11 P2=6
chk:   chk=0@A t=1
       req=0@B sync=req:fall by=B nowdt
hold:  chk=0@A ldc c0,8 t=1
k1:    req=0@B sync=req:fall by=B nowdt
       t=1 jnz c0,k1
       req=1@B sync=req:rise by=B nowdt
       t=P2
       chk=1@A t=1
       chk=1@A rb soft t=1 jf hold
       ldc c0,8 t=1
k2:    req=0@B sync=req:fall by=B nowdt
       t=1 jnz c0,k2
       req=1@B sync=req:rise by=B nowdt
       t=P2
       req=0@A dat=0@A chk=0@A t=P0
       req=1@A halt
; ---- engine 3, role A: a low of more than 27 clocks is the answer to the end. P2=54
judge: ack=1@B soft sync=ack:any by=B obs=track t=P2 jnf judge
       frame t=1
       halt
