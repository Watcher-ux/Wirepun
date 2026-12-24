; Two helpers for the general uart.pasm (arm_etmv3), 8N1, P0 = bit - 1.
;   row more (role A, on tx): the command's bytes 17 on, when the first engine's 16 are out. It takes over when tx has been still for P1 / 2 or
;            more (P1 = 21 bits; a byte has at most 9 bits without an edge). Nothing in its FIFO: it does nothing. Lane offset puts `tx` on its pad.
;   row ans  (role A, the module): finds the command's end by itself (the byte 0A: bits 0, 5 and 6 are 0, which no other byte of a command has),
;            waits P2 and sends the host's answer on rx.
.lanes tx rx
.bitorder lsb
.errvec ans
more:  tx=1@A ld.A ldc c0,8
       tx=1@A sync=tx:fall by=B nowdt
       tx=1@A sync=tx:any obs=track by=B t=P1
mbyte: tx=0@A t=P0
mbit:  tx=D@A shift t=P0 jnz c0,mbit
       tx=1@A t=P0
       tx=1@A ld.A ldc c0,8
       jmp mbyte

ans:   rx=1@A sync=tx:fall by=B nowdt obs=full t=P0            ; start bit
       tx=0@B soft obs=full by=B t=P0 jf odd                 ; bit 0
       obs=full by=B t=P0                                    ; bits 1 to 4
       obs=full by=B t=P0
       obs=full by=B t=P0
       obs=full by=B t=P0
       tx=0@B soft obs=full by=B t=P0 jf left2               ; bit 5
       tx=0@B soft obs=full by=B t=P0 jf left1               ; bit 6
       rx=1@A t=P2 ldc c0,8                                  ; bit 7, stop bit and the answer's delay
abyte: ld.A ldc c0,8
       rx=0@A t=P0
abit:  rx=D@A shift t=P0 jnz c0,abit
       rx=1@A t=P0 jmp abyte
odd:   ldc c0,5
skip:  obs=full by=B t=P0 jnz c0,skip
left2: obs=full by=B t=P0
left1: obs=full by=B t=P0
       obs=half by=B t=P0 jmp ans                             ; ends in the middle of the stop bit
