; Oregon Scientific 3.0, Manchester 1024 bit/s on-off keying. Clock 1.024 MHz: half a bit is 500 clocks. Role A sends, role B listens.
; The program makes preamble, sync, bit code and end. Sender's bit code as in dsi and em4100 (the bit, then its odd parity = the opposite); its end as in ook.
; Length: the four kinds of sensor with an odd number of half bytes are those whose first bit is 1 (F.., 1..). There the first byte holds only one half
; byte; both sides see that in the first bit and count 4 bits instead of 8.
; Sender: engine 0 at 0; engine 1 at tail pulls data low when engine 0 stands at ld.A with an empty FIFO (h low). x: spare pad to look at the first bit.
;   P0 = a half, P1 = the second half less the rows after it, P2 = rest at the start. Engine 1: P0 = 16.
; Listener: engine 0 at hunt. A real receiver's levels are uneven, but the rises are in place, so only these count: after a 0 bit the
;   rise in its middle sets the time, after a 1 the next bit is a 1 if a rise comes near its start. Each bit's first half is sampled 150 us after its start.
;   P0 = 294 us, P1 = 371 us, P2 = 300 us (sampled at half). Rises may be 65 us off. No rise where one must come: the end, back to hunt. The message's last bit is then stored.
.lanes data h x
.bitorder lsb
.errvec hunt
       data=0@A h=1@A t=P2
       data=0@A ld.A t=1
       ldc c0,24 t=1
pre:   data=1@A t=P0
       data=0@A t=P0 jnz c0,pre
       data=0@A t=P0                                ; sync 0 1 0 1
       data=1@A t=P0
       t=P0
       data=0@A t=P0
       t=P0
       data=1@A t=P0
       t=P0
       data=0@A x=D@A t=P1 ldc c0,8
       x=1@A rb soft obs=full t=1 jf bit            ; first bit 0: whole bytes
       ldc c0,4 t=1
bit:   data=D@A shift t=P0
       data=D@A parodd t=P1
       ldc c1,1 t=1
       jnz c0,bit t=1
       h=0@A ld.A t=1                               ; no more bytes: stands here
       h=1@A ldc c0,8 t=1 
       jmp bit t=1

tail:  h=1@B sync=h:fall by=B nowdt obs=full t=P0 soft jnf tail
       data=0@A frame halt

hunt:  ldc c1,8 t=1
low:   data=0@A sync=data:any obs=track t=P0 soft jf hunt      ; 2.4 ms of silence
       jnz c1,low
       sync=data:rise nowdt                         ; the preamble's first 1
       obs=half t=P2
ones:  obs=full t=P2
       obs=full t=P0
       sync=data:rise obs=track t=P0                ; ends at the rise, or 80 us after its time
       data=1@A soft obs=half t=P2 jnf ones
       sync=data:rise obs=track t=P1                ; the sync's first 0: its middle
       obs=half t=P1
       obs=full t=P0
       data=1@A soft obs=half t=P2 jf hunt          ; 1
       obs=full t=P2
       obs=full t=P0
       sync=data:rise obs=track t=P0
       data=0@A soft obs=half t=P2 jf hunt          ; 0
       sync=data:rise obs=track t=P1
       obs=half t=P1
       obs=full t=P0
       data=1@A soft obs=half t=P2 jf hunt          ; 1
       obs=full t=P2
       obs=full t=P0
       sync=data:rise obs=track t=P0
       data=D@A shift obs=half t=P2                 ; the message's first bit
       data=1@A soft obs=full t=1 jf even
       ldc c0,3
       jmp one
even:  ldc c0,7
       jmp zero
smp:   data=D@A shift obs=half t=P2
       data=1@A soft obs=full t=1 jf z
       jnz c0,one
       st.A ldc c0,8
one:   obs=full t=P2
       obs=full t=P0
       sync=data:rise obs=track t=P0 jmp smp
z:     jnz c0,zero
       st.A ldc c0,8
zero:  sync=data:rise obs=track t=P1
       data=1@A soft obs=full t=1 jf hunt           ; no rise: it was the silence after the message
       obs=half t=P1
       obs=full t=P0 jmp smp
