; Microwire READ / WRITE of 16 bits. A = controller (cs, sk, si), B = memory device (so). One program for both.
; The host's first byte is opcode << 6 | address; the start bit, the clock, cs, the READ's empty si bits, the dummy bit and the
; choice between the two directions are the program's. The first opcode bit is 1 for READ: a soft compare of si puts it in the flag.
; so is an open-drain lane: a 1 is left to the pull-up. P0 = half an sk period - 1 (2 us at 60 MHz).
.lanes cs sk si so
.opendrain so
.bitorder msb
.period P0 119
.errvec idle
idle:  cs=0@A sk=0@A si=0@A so=1@B ld.A ldc c0,7
       cs=0@A sk=0@A si=0@A t=P0                           ; cs stays low for at least 2 us
       cs=1@A sync=cs:rise nowdt
       si=1@A t=P0
       sk=1@A si=1@A sync=sk:rise nowdt t=P0               ; clock 1: start bit
       sk=0@A si=D@A sync=sk:fall nowdt t=P0
       sk=1@A si=D@A shift sync=sk:rise nowdt t=P0         ; clock 2: opcode, first bit
       si=1@A rb soft obs=full t=1                         ; flag = it was 0 = WRITE (A reads back what the row before drove)
cmd:   sk=0@A si=D@A sync=sk:fall nowdt t=P0 jnz c0,more
       jf wr                                               ; clock 9 is next, sk is low and A0 is out
       sk=1@A si=D@A so=0@B shift sync=sk:rise nowdt soft t=P0  ; READ, clock 9: A0 in, dummy bit out
       st.A ldc c1,2
rbyte: ld.B ldc c0,8                                       ; the device loads its answer
rbit:  sk=0@A si=0@A sync=sk:fall nowdt soft t=P0           ; soft: the controller may clear si later
       sk=1@A so=D@B shift sync=sk:rise nowdt t=P0 jnz c0,rbit
       st.B jnz c1,rbyte
       jmp end
more:  sk=1@A si=D@A shift sync=sk:rise nowdt t=P0 jmp cmd ; clocks 3 to 8
wr:    sk=1@A si=D@A shift sync=sk:rise nowdt t=P0         ; WRITE, clock 9: A0 in
       st.A ldc c1,2
wbyte: ld.A ldc c0,8
wbit:  sk=0@A si=D@A sync=sk:fall nowdt t=P0
       sk=1@A si=D@A shift sync=sk:rise nowdt t=P0 jnz c0,wbit
       st.A jnz c1,wbyte
end:   sk=0@A sync=sk:fall nowdt t=P0
       cs=0@A so=1@B sync=cs:fall nowdt t=P0
       frame jmp idle
