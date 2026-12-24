; Commodore serial bus (IEC). Controller: two engines at rows first and wait (role A) that take turns, one byte each. Drive: row rx (role B).
; Clock 2 MHz: P0 = 70 us, P1 = 20 us, P2 = 100 us.
; Controller: why two engines: the last data byte needs the EOI handshake, and a load from an empty FIFO only stalls. The engine whose turn
;   it is not loads its byte early and pulls the helper h low; the sending one looks at h when the listener is ready: high = this is the
;   last byte. It then does EOI, and makes the second attention and UNLISTEN (0x3F) by itself. The waiting engine counts the 9 rises of
;   clk in a byte, takes clk over at the fall after them, and lets go of its own atn (only the sender of the first byte pulls it).
;   Every handshake is followed for as long as it takes; with no drive on the bus the controller waits for ever.
;   Next message: the engine that sent the last data byte gets the next LISTEN byte.
; Drive: LISTEN and secondary address, data bytes until one came with EOI (clk still high about 230 us after "ready"), then one more
;   command, UNLISTEN, and off the bus. It answers every device number. Not handled: atn in the middle of the data without an EOI before it.
.lanes data clk atn h
.opendrain data clk atn h
.bitorder lsb
.period P0 139
.period P1 39
.period P2 199
.errvec.B rx
first: data=1@A clk=1@A atn=1@A h=1@A ld.A
       t=P2
       atn=0@A t=P1                               ; attention
       clk=0@A ldc c0,10
w1:    t=P2 jnz c0,w1
byte:  clk=1@A t=1 ldc c0,8                       ; ready to send
rdy:   data=1@B soft t=1 jf rdy                   ; ready for data?
       h=0@B soft t=P1 jf eoi                     ; has the other engine got a byte?
       t=P1
bit:   clk=0@A data=D@A t=P0
       clk=1@A data=D@A shift t=P1 jnz c0,bit
       clk=0@A data=1@A t=P1
acc:   data=0@B soft t=1 jf acc                   ; accepted?
wait:  clk=1@A t=1 ld.A                           ; the other engine holds clk low now; second engine starts here
       h=0@A t=1 ldc c0,9
cnt:   sync=clk:rise by=B nowdt jnz c0,cnt
       clk=0@A h=1@A sync=clk:fall by=B nowdt
       t=P1
acc2:  data=0@B soft t=1 jf acc2
       t=P1
       t=P1
       atn=1@A t=P2 jmp byte

eoi:   data=0@B soft t=1 jf eoi                   ; the listener's answer to the long wait
eoi2:  data=1@B soft t=1 jf eoi2
       t=P1
ebit:  clk=0@A data=D@A t=P0
       clk=1@A data=D@A shift t=P1 jnz c0,ebit
       clk=0@A data=1@A t=P1
eacc:  data=0@B soft t=1 jf eacc
       t=P2
       t=P1
       atn=0@A ldc c0,10                          ; attention again
w2:    t=P2 jnz c0,w2
       clk=1@A t=1 ldc c0,6
urdy:  data=1@B soft t=1 jf urdy
       t=P1
       t=P1
u1:    clk=0@A data=1@A t=P0                      ; UNLISTEN: six 1s, two 0s
       clk=1@A t=P1 jnz c0,u1
       clk=0@A data=0@A t=P0
       clk=1@A t=P1
       clk=0@A t=P0
       clk=1@A t=P1
       clk=0@A data=1@A t=P1
uacc:  data=0@B soft t=1 jf uacc
       t=P1
       atn=1@A t=P1
       clk=1@A t=P2 frame jmp first

rx:    data=1@B sync=atn:fall nowdt ldc c1,2
       data=0@B t=P2 obs=full
cmd:   sync=clk:rise nowdt t=P1 obs=full          ; two command bytes; ready 20 us after the talker
       data=1@B ldc c0,8
cbit:  data=D@A shift sync=clk:rise nowdt jnz c0,cbit
       sync=clk:fall nowdt t=P1 obs=full
       data=0@B st.A jnz c1,cmd
dat:   sync=clk:rise nowdt t=P1 obs=full          ; data
       data=1@B ldc c1,38
eq:    clk=0@A soft t=1 obs=full jnf ord          ; clk low again: an ordinary byte
       jnz c1,eq
       data=0@B t=P2 obs=full                     ; 230 us: EOI, answer 100 us
       data=1@B ldc c0,8
lbit:  data=D@A shift sync=clk:rise nowdt jnz c0,lbit
       sync=clk:fall nowdt t=P1 obs=full
       data=0@B st.A
       sync=clk:rise nowdt t=P1 obs=full          ; UNLISTEN
       data=1@B ldc c0,8
ubit:  data=D@A shift sync=clk:rise nowdt jnz c0,ubit
       sync=clk:fall nowdt t=P1 obs=full
       data=0@B st.A
       sync=atn:rise nowdt t=P1 obs=full
       data=1@B frame jmp rx
ord:   ldc c0,8
dbit:  data=D@A shift sync=clk:rise nowdt jnz c0,dbit
       sync=clk:fall nowdt t=P1 obs=full
       data=0@B st.A jmp dat
