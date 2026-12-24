; HDMI-CEC initiator. Two engines run this same program and take turns: one sends block 0, 2, 4, the other 1, 3, 5.
; Why two: EOM must say whether another byte follows, and a load from an empty FIFO only stalls. So the engine whose turn it is
; not loads its byte early and pulls `more` low once it has one; the sending engine reads that wire to make EOM.
; `turn` is pulsed low when a block is over. Clock 1 MHz: P0 = 0.6 ms, P1 = 0.9 ms, P2 = 0.1 ms.
; Next message: the engine that sent the last block of this one gets the next header.
.lanes cec more turn x
.opendrain cec more turn x
.bitorder msb
.period P0 599
.period P1 899
.period P2 99
idle:  cec=1@A more=1@A turn=1@A ld.A          ; first engine: wait for a header
       ldc c0,37
st0:   cec=0@A t=P2 jnz c0,st0                 ; start bit: 3.7 ms low
       cec=1@A ldc c0,8
st1:   cec=1@A t=P2 jnz c0,st1                 ; 0.8 ms high
block: more=1@A ldc c0,8                       ; own byte is under way
bit:   cec=0@A t=P0                            ; every bit: 0.6 ms low
       cec=D@A shift t=P1                      ; a 0 stays low for 0.9 ms more
       cec=1@A t=P1 jnz c0,bit
       cec=0@A more=1@B soft t=P0 jf goon      ; EOM: has the other engine got a byte?
       cec=1@A t=P1                            ; no: EOM = 1
       cec=1@A t=P1
       cec=0@A t=P0                            ; ACK bit: the follower's
       cec=1@A t=P1
       cec=1@A t=P1 frame jmp idle
goon:  cec=0@A t=P1                            ; yes: EOM = 0
       cec=1@A t=P1
       cec=0@A t=P0                            ; ACK bit
       cec=1@A t=P1
       cec=1@A t=P1
       turn=0@A
       turn=1@A
wait:  cec=1@A more=1@A turn=1@A ld.A          ; second engine starts here: stalls when there is no further byte
       more=0@A
       sync=turn:fall by=B nowdt jmp block
