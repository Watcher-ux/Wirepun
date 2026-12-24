; Wiegand, 26 bits. Reader at row tx (role A), panel at row rx (role B). Clock 1 MHz: a clock is 1 us.
; Reader: each bit goes on the spare wire h and is read back there (the next row still sees it), then the program pulls d0 or d1.
; The first byte has only 2 bits, three whole ones follow. The parity bits are the message's checksum and come from the host.
; P0 = pulse, P1 = the rest of the 2 ms.
; Panel: looks at both wires every 12 clocks at most. Either one low = a bit, and d0's level is that bit. No pulse for 4.6 ms = end of the
; message, start again with 2 bits. The first byte's top 6 bits are left over from before, the host drops them.
.lanes d0 d1 h
.opendrain d0 d1
.bitorder msb
.period P0 49
.period P1 1940
tx:    d0=1@A d1=1@A h=1@A ldc c1,4
       ld.A ldc c0,2
bit:   h=D@A shift
       h=1@A rb soft jnf one                      ; no mismatch = the bit was 1
       d0=0@A t=P0 jmp rest
one:   d1=0@A t=P0 jmp rest
rest:  d0=1@A d1=1@A t=P1 jnz c0,bit
       jnz c1,next
       frame jmp tx
next:  ld.A ldc c0,8
       jmp bit

rx:    ldc c0,2
wait:  ldc c1,0                                   ; 256 passes of 18 clocks
poll:  d0=1@A d1=1@A soft obs=full jf got
       d0=1@A d1=1@A soft obs=full jf got
       jnz c1,poll
       jmp rx
got:   d0=D@A shift obs=full
up:    d0=1@A d1=1@A soft obs=full jf up
       jnz c0,wait
       st.A ldc c0,8
       jmp wait
