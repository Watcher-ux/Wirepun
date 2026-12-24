; The Amulet display's answer: finds the end of the command by itself and sends F0 on tx. Role B; the general uart.pasm on another
; engine takes in the bytes. P0 = bit - 1, P1 = 17 bits, P2 = the answer's delay from the middle of the last stop bit.
; Opcode D5, D6 or D7 (low bit first: 1 0, 0 1, 1 1): D5 has 5 bytes, D6 has 7; D7 ends with the byte 00, the only one that keeps
; the line low for 8.5 bits. F0 with its start and stop bit is 5 bits low, 5 bits high. Other opcodes are taken for one of these three.
.lanes rx tx
.bitorder lsb
.errvec ack
ack:   tx=1@B
       rx=0@A sync=rx:fall nowdt obs=full t=P0
       rx=1@A soft obs=full t=P0 jf word            ; bit 0
       rx=0@A soft obs=full t=P0 jf text            ; bit 1
       ldc c1,5
       ldc c0,6
       jmp skip
word:  ldc c1,7
       ldc c0,7
skip:  obs=full t=P0 jnz c0,skip
       obs=half t=P0 jnz c1,more                    ; ends in the middle of the stop bit
       jmp send
more:  rx=0@A sync=rx:fall nowdt obs=full t=P0 ldc c0,8
       jmp skip
text:  rx=0@A soft sync=rx:any obs=track t=P1 jf text
send:  tx=1@B by=B t=P2
       ldc c0,5
low:   tx=0@B by=B t=P0 jnz c0,low
       tx=1@B by=B t=P0 frame jmp ack
