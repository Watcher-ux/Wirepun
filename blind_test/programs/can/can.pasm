; CAN 2.0B, 500 kbit/s, one data frame, standard or extended. Clock 60 MHz, 120 clocks a bit. One file, two engines a side, all on pads 0-3.
; can is never driven to 1 here: 1 is "x@B" or "x@A", the other party's, that is let go.
;
; SENDER. Engine 0 at row f (role A) has the bytes: the bits from the identifier to the end of the CRC, the first byte filled up in front with
; 0..01. It shows one bit on d and goes on at every rise of k; e = 1 while d is good. No more bytes = e stays 0,
; the end of the frame; so the host hands over the next frame only when this one is out.
; Engine 1 at row m (role A) makes the wire: start bit, bit clock, stuffing, CRC delimiter, ACK slot, end of frame, pause. It has the same rows
; twice, for "the wire is at 0" and "at 1", so it knows the run, counted in c1. A stuff bit is simply the first bit of a new run.
; Every way through takes P0 + 28 = 120 clocks a bit. No ACK = an error (counted), no repeat. No arbitration: a bus busy at the start is not looked for.
;
; RECEIVER. Engine 0 at row r (role B, NRZI on can: a D sample says "changed" or not) finds the bits: it lines up on every edge, samples at
; about 72 %, counts runs and gives a pulse on k for each bit that is not a stuff bit; i = 1 when the bus rests. Six 1s end a frame, six 0s stop k, an error.
; Engine 1 at row p (role B) takes can at each k, finds the length from IDE and DLC, stores all fields and pulls the ACK slot low.
; The CRC-15 is NOT checked before the ACK: the chip can't work it out, the host software does and throws a wrong frame away.
.lanes can k d i
.bitorder msb
.errvec.A rest
.errvec.B perr
f:     i=0@A d=1@A ld.A ldc c0,8                  ; (i is the wire e here)
       t=P0
       k=0@B soft                                 ; k = 1 for so long: engine 1 rests, a frame begins
       jf first
fb:    i=1@A d=D@A
       d=D@A shift sync=k:rise by=B nowdt jnz c0,fb
       jmp f
first: d=D@A shift                                ; drop bits up to the first 1
       d=1@A rb soft jnz c0,fj                    ; still sees the bit: flag = it was 0
fj:    jf first
       jmp fb

m:     can=1@B k=1@A soft t=P2
idle:  i=1@B soft
       jf idle
z:     can=0@A k=0@A ldc c1,5                     ; first 0 of a run (also the start bit)
zr:    can=0@A k=0@A t=P0
       jnz c1,zf
       t=P1 jmp o                                 ; five: stuff bit
zf:    i=1@B soft
       jf end
       d=0@B k=1@A soft                           ; next bit
       jf o
       jmp zr
o:     can=1@B k=0@A soft ldc c1,5
or:    can=1@B k=0@A soft t=P0
       jnz c1,of
       t=P1 jmp z
of:    i=1@B soft
       jf end
       d=1@B k=1@A soft
       jf z
       jmp or
end:   k=0@A
       t=1
       t=1
       can=1@B t=P2 ldc c0,11                     ; CRC delimiter
       can=0@B t=P2                               ; ACK
rest:  can=1@B t=P2 jnz c0,rest                   ; ACK delimiter, 7 of end of frame, 3 of pause
       jmp m

r:     can=1@A i=1@B k=0@B soft obs=full
       sync=can:fall nowdt jmp s
err:   ldc c1,4
n:     k=0@B sync=can:any obs=track t=P1          ; to the end of the bit
s:     i=0@B sync=can:any obs=track t=P2          ; to the sample point
       can=D@A pareven soft obs=full              ; flag = same as the bit before
       jf same
       ldc c1,4
       k=1@B jmp n
same:  k=1@B jnz c1,n
       k=0@B sync=can:any obs=track t=P1          ; five equal bits: the next is a stuff bit, no k
       sync=can:any obs=track t=P2
       can=D@A pareven soft obs=full
       jf six
       ldc c1,4
       jmp n
six:   can=1@A soft obs=full                      ; six 0s: no k any more, so engine 1's watchdog counts the error
       jf err
       jmp r

p:     can=0@A sync=k:rise nowdt                  ; start bit
       ldc c0,8
h1:    can=D@A shift sync=k:rise jnz c0,h1        ; identifier
       st.A ldc c0,4
h2:    can=D@A shift sync=k:rise jnz c0,h2
       can=D@A shift sync=k:rise st.A             ; IDE
       can=1@A soft obs=full                      ; flag = standard
       jf std
       ldc c0,8
x1:    can=D@A shift sync=k:rise jnz c0,x1        ; 18 bits of identifier, RTR, r1
       st.A ldc c0,8
x2:    can=D@A shift sync=k:rise jnz c0,x2
       st.A ldc c0,4
x3:    can=D@A shift sync=k:rise jnz c0,x3
       st.A
std:   can=D@A shift sync=k:rise ldc c1,16        ; r0. Now c1 = 1 + number of bytes, from the four DLC bits
       can=D@A shift sync=k:rise
       can=1@A soft obs=full
       jnf t2
       ldc c1,8
t2:    can=D@A shift sync=k:rise
       can=1@A soft obs=full
       jnf t1
       jnz c1,u1
u1:    jnz c1,u2
u2:    jnz c1,u3
u3:    jnz c1,t1
t1:    can=D@A shift sync=k:rise
       can=1@A soft obs=full
       jnf t0
       jnz c1,u4
u4:    jnz c1,t0
t0:    can=D@A shift sync=k:rise st.A
       can=1@A soft obs=full
       jnf by
       jnz c1,by
by:    jnz c1,data
       ldc c0,8
c1l:   can=D@A shift sync=k:rise jnz c0,c1l       ; CRC
       st.A ldc c0,7
c2l:   can=D@A shift sync=k:rise jnz c0,c2l
       st.A
       can=1@A sync=k:rise                        ; delimiter
       t=P0 obs=full
       can=0@B t=P1 obs=full                      ; ACK
       can=D@A ldc c0,5
tail:  can=1@A sync=k:rise jnz c0,tail            ; ACK delimiter, end of frame (engine 0 gives no more k after five 1s)
       frame jmp p
data:  ldc c0,8
dl:    can=D@A shift sync=k:rise jnz c0,dl
       st.A jmp by
perr:  can=D@A                                    ; after an error: wait until the bus rests
       i=1@A soft obs=full
       jf perr
       jmp p
