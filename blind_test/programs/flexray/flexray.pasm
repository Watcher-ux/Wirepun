; FlexRay static frame, 10 Mbit/s, 60 MHz: 6 clocks a bit. One file, both ways.
;
; SENDER: engines 0 and 1 (role A) send the frame's bytes in turn on one pad; the one that isn't sending drives 1 (low wins). While one sends,
; the other loads its next byte, with helper h low until it has it. If h is still low in the last bit of a byte, there are no more bytes,
; and the frame end sequence follows instead of the next byte start. Header and frame CRC come from the host as bytes of the frame.
; RECEIVER: engine 0 (role B). Every byte is timed from the falling edge in its byte start sequence. After a byte the wire must be 1; if it is 0,
; that was the frame end sequence, and the next falling edge is the start of a new frame. Hands over all bytes, frame CRC included.
; Neither CRC is worked out by the chip.
.lanes ch h
.bitorder msb
.period P0 5
first:  ch=1@A ld.A t=P1
        ch=0@A t=P2                               ; TSS, 9 bits
        ch=1@A t=P0                               ; FSS
byte:   ch=1@A t=P0                               ; BSS
        ch=0@A t=P0 ldc c0,7
bit:    ch=D@A shift t=P0 jnz c0,bit
        ch=D@A shift h=1@B soft t=P0 jf fes
idle:   ch=1@A h=0@A ld.A t=P0
        ch=1@A h=1@A t=P2 jmp byte                ; 60 clocks in all
fes:    ch=0@A t=P0
        ch=1@A frame halt
second: ch=1@A h=1@A t=P1                         ; engine 1: in step with engine 0
        t=P2
        t=P0 jmp idle

rx:     ch=1@A
        sync=ch:fall nowdt
tss:    ldc c0,7
        ch=0@A soft t=P0 obs=half jmp fall        ; flag 0
next:   ch=1@A soft t=P0 obs=half ldc c0,7        ; BSS or end? The flag is used at the fall
fall:   sync=ch:fall nowdt t=P1 obs=full jf tss
rb:     ch=D@A shift t=P0 obs=full jnz c0,rb
        ch=D@A shift t=P0 obs=full st.A jmp next
