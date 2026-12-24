; LIN 2.x frame, 19200 baud at 1.92 MHz (100 clocks a bit). One file for master and slave. P0 = bit - 1.
; MASTER  tx  0  (role A) break (14 bits low, 1 high) and sync byte by itself, then its host's bytes: PID, or PID, data and checksum. One frame per start.
;         rcv 10 on a second engine (MON) keeps the whole frame, a slave's answer included.
; SLAVE   rcv 10 (MON) a low of 10 bits or more is a break; checks the sync byte's shape; stores PID, data and checksum, back to `break` when h is low
;                after the PID: the frame is published from here.
;         pub 12 (role B) stands still while its host has nothing for it. Else h low, waits for break, sync and one byte (the PID, not compared: its host
;                knows which frame it is for), and sends the host's bytes from 0.5 bits after the PID on. One published frame per start.
;   P1 = 2 bits (rest before the break), P2 = the rest of a bit in the break's count, wdt: a sync bit longer than that is an error.
.lanes line h
.opendrain line h
.bitorder lsb
.errvec rcv
.errvec.B pub
tx:    line=1@A t=P1
       line=1@A ld.A ldc c0,14 t=1
br:    line=0@A t=P0 jnz c0,br
       line=1@A t=P0 ldc c0,5
sy:    line=0@A t=P0                               ; start, 55, stop
       line=1@A t=P0 jnz c0,sy
ty:    line=0@A t=P0 ldc c0,8
tb:    line=D@A shift t=P0 jnz c0,tb
       line=1@A t=P0
       line=1@A ld.A t=1 jmp ty

rcv:   ldc c1,1 t=1
       jmp w t=1
pub:   line=1@B h=1@B ld.B ldc c1,2
       h=0@B

w:     sync=line:fall nowdt ldc c0,10
b:     line=0@A soft t=P0 obs=half
       jf w t=1
       obs=full t=P2 jnz c0,b
ws:    sync=line:rise nowdt
       line=0@A sync=line:fall nowdt t=P0 obs=half ldc c0,4
s:     line=1@A sync=line:rise t=P0 obs=half
       line=0@A sync=line:fall t=P0 obs=half jnz c0,s
       line=1@A sync=line:rise t=P0 obs=half
       line=0@A sync=line:fall nowdt t=P0 obs=full ldc c0,8
pb:    line=D@A shift t=P0 obs=track sync=line:any jnz c0,pb
       line=1@A t=P0 obs=half jnz c1,send
       st.A
       h=1@B soft obs=full t=1 jf rcv              ; published by the other engine
d:     line=0@A sync=line:fall nowdt t=P0 obs=full ldc c0,8
db:    line=D@A shift t=P0 obs=track sync=line:any jnz c0,db
       line=1@A soft t=P0 obs=half jf again
       st.A jmp d
again: line=0@A soft t=P0 obs=full jf rcv          ; low for 10 bits and more: the next frame's break
       ldc c1,1
       jmp ws

send:  line=1@B t=P0 obs=full
sb:    line=0@B h=0@B t=P0 obs=full ldc c0,8
sd:    line=D@B shift t=P0 obs=full jnz c0,sd
       line=1@B t=P0 obs=full
       h=1@B ld.B jmp sb                           ; no more: it stands here
