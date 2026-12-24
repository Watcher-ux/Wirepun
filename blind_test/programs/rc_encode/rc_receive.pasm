; PT2262 decoder side: a pulse is long (1) or short (0), told apart by the level 8a = 700 us after its rising edge.
; Takes the first code word of a frame, then lets the other 76 rising edges go by. Role B. 1 MHz, P0 = 2 x 700 us.
.lanes data x y z
.bitorder msb
.period P0 1400
idle:  ldc c1,3
byte:  ldc c0,8
bit:   data=D@A shift sync=data:rise nowdt t=P0 obs=half jnz c0,bit
       st.A jnz c1,byte
       ldc c0,76
skip:  sync=data:rise nowdt jnz c0,skip
       frame jmp idle
